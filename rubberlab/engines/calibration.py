"""Engine 6 — Calibration Residuals, Uncertainty & Out-of-Domain Gate (Spec 7.9, 13.5, 17.5).

Scientific Grounding:
- Vyazovkin et al. / ICTAC Kinetics Committee (2022, Thermochim. Acta, 10.1016/j.tca.2022.179243)
- Lewis et al. (1993, J. Trauma, 10.1097/00005373-199312000-00020)
- Mack et al. (2000, Injury Prevention, 10.1136/ip.6.2.141)
- Makoundou et al. (2021, Sustainability, 10.3390/su132011283)
- Sombatsompop (1999, J. Appl. Polym. Sci., 10.1002/(sici)1097-4628(19991031)74:5<1129::aid-app9>3.0.co;2-q)

Guarantees:
1. Strict batch-grouped train/validation/test split by `batch_ref` (zero replicate leakage).
2. Nonlinear least-squares parameter fitting via `scipy.optimize.least_squares` with Jacobian
   covariance uncertainty & 95% confidence bands.
3. Applicability Domain Gate combining feature-box bounds, categorical chemistry/family allow-lists,
   and regularized Mahalanobis distance cutoff -> `VALIDATED_WITHIN_DOMAIN` vs `OUT_OF_DOMAIN`.
4. Zero silent epistemic promotion (Spec 0.1) and zero catalyst recommendations (Spec 6.8).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.optimize import least_squares
from scipy.stats import chi2, t as student_t

from rubberlab.domain.errors import RubberlabError
from rubberlab.engines.base import (
    canonical_snapshot_hash,
    check_catalyst_guardrail,
)

R_GAS = 8.314462618  # J / (mol K)

CALIBRATION_MODEL_ID = "calibration-engine-v1.0.0"
CALIBRATION_CITATIONS: tuple[str, ...] = (
    "10.1016/j.tca.2022.179243",
    "10.1097/00005373-199312000-00020",
    "10.1136/ip.6.2.141",
    "10.3390/su132011283",
    "10.1002/(sici)1097-4628(19991031)74:5<1129::aid-app9>3.0.co;2-q",
)


def _as_finite_float(value: Any, name: str) -> float:
    if value is None or isinstance(value, bool):
        raise RubberlabError("INPUT_INCOMPLETE", f"Missing numeric value for {name}")
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise RubberlabError("INVALID_ARGUMENTS", f"Invalid numeric value for {name}: {value!r}") from exc
    if not math.isfinite(num):
        raise RubberlabError("INVALID_ARGUMENTS", f"Non-finite value for {name}: {value!r}")
    return num


def split_by_batch_ref(
    observations: list[dict[str, Any]],
    *,
    seed: int = 42,
    val_fraction: float = 0.2,
    test_fraction: float = 0.2,
) -> dict[str, Any]:
    """Deterministically partition observations into train/validation/test grouped strictly by batch_ref.

    All replicates sharing a `batch_ref` are assigned to the exact same split so zero replicate
    leakage can occur between training and holdout sets.
    """
    if not isinstance(observations, list) or len(observations) == 0:
        raise RubberlabError("INPUT_INCOMPLETE", "Calibration requires at least one observation")
    if val_fraction < 0.0 or test_fraction < 0.0 or (val_fraction + test_fraction) >= 1.0:
        raise RubberlabError("INVALID_ARGUMENTS", "val_fraction + test_fraction must be in [0, 1)")

    grouped: dict[str, list[dict[str, Any]]] = {}
    for idx, obs in enumerate(observations):
        if not isinstance(obs, dict):
            raise RubberlabError("INVALID_ARGUMENTS", f"Observation #{idx} must be an object")
        batch_ref = str(obs.get("batch_ref") or "").strip()
        if not batch_ref:
            raise RubberlabError("INPUT_INCOMPLETE", f"Observation #{idx} is missing batch_ref")
        grouped.setdefault(batch_ref, []).append(obs)

    unique_batches = sorted(grouped.keys())
    rng = np.random.default_rng(int(seed))
    shuffled = list(unique_batches)
    rng.shuffle(shuffled)

    n_batches = len(shuffled)
    if n_batches == 1:
        train_batches = shuffled
        val_batches: list[str] = []
        test_batches: list[str] = []
    elif n_batches == 2:
        train_batches = shuffled[:1]
        val_batches = shuffled[1:] if val_fraction > 0.0 else []
        test_batches = [] if val_fraction > 0.0 else (shuffled[1:] if test_fraction > 0.0 else [])
        if not val_batches and not test_batches:
            train_batches = shuffled
    else:
        n_val = int(round(n_batches * val_fraction)) if val_fraction > 0.0 else 0
        n_test = int(round(n_batches * test_fraction)) if test_fraction > 0.0 else 0
        if val_fraction > 0.0 and n_val == 0:
            n_val = 1
        if test_fraction > 0.0 and n_test == 0 and (n_batches - n_val) >= 2:
            n_test = 1
        while (n_val + n_test) >= n_batches:
            if n_test > 0:
                n_test -= 1
            elif n_val > 0:
                n_val -= 1
        n_train = n_batches - n_val - n_test
        train_batches = shuffled[:n_train]
        val_batches = shuffled[n_train : n_train + n_val]
        test_batches = shuffled[n_train + n_val :]

    # Strict disjointness invariant
    s_train, s_val, s_test = set(train_batches), set(val_batches), set(test_batches)
    assert not (s_train & s_val) and not (s_train & s_test) and not (s_val & s_test)

    train_obs = [o for b in train_batches for o in grouped[b]]
    val_obs = [o for b in val_batches for o in grouped[b]]
    test_obs = [o for b in test_batches for o in grouped[b]]

    return {
        "seed": int(seed),
        "train": train_obs,
        "validation": val_obs,
        "test": test_obs,
        "train_batches": sorted(train_batches),
        "validation_batches": sorted(val_batches),
        "test_batches": sorted(test_batches),
        "zero_replicate_leakage": True,
    }


def _compute_regression_metrics(y_obs: np.ndarray, y_pred: np.ndarray, n_batches: int) -> dict[str, Any]:
    n = int(len(y_obs))
    if n == 0:
        return {"n_points": 0, "n_batches": 0, "mae": None, "rmse": None, "r2": None}
    resid = y_obs - y_pred
    mae = float(np.mean(np.abs(resid)))
    rmse = float(np.sqrt(np.mean(resid**2)))
    ss_res = float(np.sum(resid**2))
    y_mean = float(np.mean(y_obs))
    ss_tot = float(np.sum((y_obs - y_mean) ** 2))
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 1e-18 else (1.0 if ss_res <= 1e-18 else 0.0)
    return {
        "n_points": n,
        "n_batches": int(n_batches),
        "mae": mae,
        "rmse": rmse,
        "r2": float(r2),
    }


def _extract_numeric_features(obs: dict[str, Any]) -> dict[str, float]:
    out: dict[str, float] = {}
    feats = obs.get("features")
    if isinstance(feats, dict):
        for k, v in feats.items():
            if v is not None and not isinstance(v, bool):
                try:
                    fv = float(v)
                    if math.isfinite(fv):
                        out[str(k)] = fv
                except (TypeError, ValueError):
                    pass
    for k in ("temperature_C", "binder_phr", "moisture_pct", "conversion"):
        if k not in out and k in obs and obs[k] is not None and not isinstance(obs[k], bool):
            try:
                fv = float(obs[k])
                if math.isfinite(fv):
                    out[k] = fv
            except (TypeError, ValueError):
                pass
    return out


def _extract_categorical_features(obs: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    cats = obs.get("categorical")
    if isinstance(cats, dict):
        for k, v in cats.items():
            if v is not None and str(v).strip():
                out[str(k)] = str(v).strip()
    for k in ("binder_chemistry", "rubber_family", "binder_type"):
        if k not in out and k in obs and obs[k] is not None and str(obs[k]).strip():
            out[k] = str(obs[k]).strip()
    return out


def build_applicability_domain(
    train_observations: list[dict[str, Any]],
    *,
    mahalanobis_confidence: float = 0.99,
) -> dict[str, Any]:
    """Build feature-box bounds, categorical allow-lists, and regularized Mahalanobis domain from train split."""
    if not train_observations:
        raise RubberlabError("INPUT_INCOMPLETE", "Cannot build applicability domain from empty training set")

    num_rows = [_extract_numeric_features(o) for o in train_observations]
    cat_rows = [_extract_categorical_features(o) for o in train_observations]

    all_num_keys = sorted({k for row in num_rows for k in row.keys()})
    numeric_bounds: dict[str, dict[str, float]] = {}
    for k in all_num_keys:
        vals = np.array([row[k] for row in num_rows if k in row], dtype=float)
        if len(vals) > 0:
            numeric_bounds[k] = {
                "min": float(np.min(vals)),
                "max": float(np.max(vals)),
                "mean": float(np.mean(vals)),
                "std": float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0,
            }

    all_cat_keys = sorted({k for row in cat_rows for k in row.keys()})
    categorical_allowed: dict[str, list[str]] = {}
    for k in all_cat_keys:
        vals = sorted({row[k] for row in cat_rows if k in row})
        if vals:
            categorical_allowed[k] = vals

    # Build regularized Mahalanobis distance matrix over numeric features present in all train rows
    common_num_keys = [k for k in all_num_keys if all(k in row for row in num_rows)]
    mahalanobis_info: dict[str, Any] = {
        "features": common_num_keys,
        "mean": [],
        "cov_inv": [],
        "threshold": None,
        "confidence": float(mahalanobis_confidence),
    }
    if common_num_keys and len(train_observations) >= 2:
        x_mat = np.array([[row[k] for k in common_num_keys] for row in num_rows], dtype=float)
        mean_vec = np.mean(x_mat, axis=0)
        centered = x_mat - mean_vec
        if len(train_observations) > 1:
            cov = (centered.T @ centered) / max(1, len(train_observations) - 1)
        else:
            cov = np.eye(len(common_num_keys))
        # Regularize diagonal for numerical stability (e.g. near-constant features)
        diag_scale = np.maximum(np.diag(cov), 1e-6)
        cov_reg = cov + np.diag(1e-4 * diag_scale)
        cov_inv = np.linalg.pinv(cov_reg)

        train_d2 = np.einsum("ij,jk,ik->i", centered, cov_inv, centered)
        max_train_d = float(np.sqrt(max(0.0, float(np.max(train_d2)))))
        chi2_cut = float(np.sqrt(chi2.ppf(mahalanobis_confidence, df=len(common_num_keys))))
        threshold = max(chi2_cut, max_train_d * 1.05)

        mahalanobis_info = {
            "features": common_num_keys,
            "mean": [float(v) for v in mean_vec],
            "cov_inv": [[float(c) for c in row] for row in cov_inv],
            "threshold": float(threshold),
            "max_train_distance": max_train_d,
            "confidence": float(mahalanobis_confidence),
        }

    return {
        "numeric_bounds": numeric_bounds,
        "categorical_allowed": categorical_allowed,
        "mahalanobis": mahalanobis_info,
        "n_train_points": len(train_observations),
    }


def evaluate_applicability_domain(
    applicability_domain: dict[str, Any],
    query: dict[str, Any],
    *,
    base_status: str = "VALIDATED_WITHIN_DOMAIN",
) -> dict[str, Any]:
    """Evaluate a query formulation/condition against a calibrated applicability domain.

    Returns `calibration_status = 'OUT_OF_DOMAIN'` whenever any categorical family is unseen,
    any numeric feature leaves the calibrated feature-box envelope, or the Mahalanobis distance
    exceeds the calibrated cutoff.
    """
    if not isinstance(applicability_domain, dict):
        raise RubberlabError("INVALID_ARGUMENTS", "applicability_domain must be an object")
    if not isinstance(query, dict):
        raise RubberlabError("INVALID_ARGUMENTS", "query must be an object")

    q_num = _extract_numeric_features(query)
    q_cat = _extract_categorical_features(query)

    reasons: list[str] = []
    reasons_bg: list[str] = []

    # 1. Categorical allow-list check
    cat_allowed = applicability_domain.get("categorical_allowed") or {}
    for k, allowed_list in cat_allowed.items():
        if k in q_cat:
            val = q_cat[k]
            if val not in allowed_list:
                reasons.append(f"Unseen {k}={val!r}; calibrated domain allows {allowed_list}")
                reasons_bg.append(f"Непозната стойност за {k} ({val}); калибриран обхват: {', '.join(allowed_list)}")

    # 2. Numeric feature-box bounds check
    num_bounds = applicability_domain.get("numeric_bounds") or {}
    for k, bounds in num_bounds.items():
        if k in q_num:
            val = q_num[k]
            lo = float(bounds["min"])
            hi = float(bounds["max"])
            tol = max(1e-9, 1e-6 * max(abs(lo), abs(hi), 1.0))
            if val < (lo - tol) or val > (hi + tol):
                reasons.append(f"Feature {k}={val:.4g} outside calibrated bounds [{lo:.4g}, {hi:.4g}]")
                reasons_bg.append(f"Параметърът {k}={val:.4g} е извън калибрирания диапазон [{lo:.4g}, {hi:.4g}]")

    # 3. Regularized Mahalanobis distance check
    mahal = applicability_domain.get("mahalanobis") or {}
    m_feats = mahal.get("features") or []
    m_thr = mahal.get("threshold")
    mahalanobis_distance: float | None = None
    if m_feats and m_thr is not None and all(f in q_num for f in m_feats):
        x_q = np.array([q_num[f] for f in m_feats], dtype=float)
        mean_v = np.array(mahal["mean"], dtype=float)
        cov_inv = np.array(mahal["cov_inv"], dtype=float)
        diff = x_q - mean_v
        d2 = float(diff @ cov_inv @ diff)
        mahalanobis_distance = float(math.sqrt(max(0.0, d2)))
        if mahalanobis_distance > float(m_thr):
            reasons.append(
                f"Mahalanobis distance {mahalanobis_distance:.3f} exceeds cutoff {float(m_thr):.3f}"
            )
            reasons_bg.append(
                f"Разстоянието на Махаланобис ({mahalanobis_distance:.3f}) надвишава прага ({float(m_thr):.3f})"
            )

    in_domain = len(reasons) == 0
    final_status = base_status if in_domain else "OUT_OF_DOMAIN"
    return {
        "in_domain": in_domain,
        "calibration_status": final_status,
        "mahalanobis_distance": mahalanobis_distance,
        "mahalanobis_threshold": float(m_thr) if m_thr is not None else None,
        "reasons": reasons,
        "reasons_bg": reasons_bg,
        "checked_numeric": q_num,
        "checked_categorical": q_cat,
    }


def _dsc_rate_model(
    temp_c: np.ndarray,
    alpha: np.ndarray,
    ln_a: float,
    ea_kj_mol: float,
    m: float,
    n: float,
) -> np.ndarray:
    t_k = temp_c + 273.15
    a_val = np.exp(np.clip(ln_a, -50.0, 60.0))
    ea_j_mol = ea_kj_mol * 1000.0
    alpha_safe = np.clip(alpha, 1e-9, 1.0 - 1e-9)
    return a_val * np.exp(-ea_j_mol / (R_GAS * t_k)) * (alpha_safe**m) * ((1.0 - alpha_safe) ** n)


def _jacobian_covariance(jac: np.ndarray, residuals: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    n_obs = int(len(residuals))
    n_params = int(jac.shape[1]) if jac.ndim == 2 else 1
    dof = max(1, n_obs - n_params)
    s2 = float(np.sum(residuals**2)) / dof
    jtj = jac.T @ jac
    reg = np.eye(n_params) * max(1e-12, 1e-10 * float(np.trace(jtj)) / max(1, n_params))
    cov = s2 * np.linalg.pinv(jtj + reg)
    se = np.sqrt(np.maximum(np.diag(cov), 0.0))
    t_crit = float(student_t.ppf(0.975, dof)) if dof >= 1 else 1.96
    return cov, se, t_crit


def fit_calibration(
    *,
    observations: list[dict[str, Any]],
    model_id: str = "pu-cure-kinetics-v1.0.0",
    model_type: str = "dsc_arrhenius",
    seed: int = 42,
    val_fraction: float = 0.2,
    test_fraction: float = 0.2,
    fixed_m: float = 0.0,
    fixed_n: float = 1.0,
    fit_order: bool = False,
    recommend_catalyst: bool = False,
    optimize_catalyst: bool = False,
) -> dict[str, Any]:
    """Run Engine 6 batch-grouped calibration with Jacobian uncertainty & applicability domain."""
    check_catalyst_guardrail(
        {"recommend_catalyst": recommend_catalyst, "optimize_catalyst": optimize_catalyst}
    )

    split = split_by_batch_ref(
        observations,
        seed=seed,
        val_fraction=val_fraction,
        test_fraction=test_fraction,
    )
    train_obs = split["train"]
    val_obs = split["validation"]
    test_obs = split["test"]

    m_type = (model_type or "dsc_arrhenius").strip().lower()
    if m_type not in ("dsc_arrhenius", "linear_response"):
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"Unsupported model_type {model_type!r}; expected 'dsc_arrhenius' or 'linear_response'",
        )

    dataset_hash, _ = canonical_snapshot_hash(
        {"model_id": model_id, "model_type": m_type, "observations": observations}
    )

    if m_type == "dsc_arrhenius":
        if len(train_obs) < (4 if fit_order else 2):
            raise RubberlabError(
                "INPUT_INCOMPLETE",
                f"Need at least {4 if fit_order else 2} training observations for dsc_arrhenius calibration",
            )

        def _extract_dsc(rows: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
            t_arr = np.array([_as_finite_float(r.get("temperature_C"), "temperature_C") for r in rows], dtype=float)
            a_arr = np.array([_as_finite_float(r.get("conversion", 0.5), "conversion") for r in rows], dtype=float)
            y_arr = np.array(
                [
                    _as_finite_float(
                        r.get("observed_rate_s", r.get("observed", r.get("value"))),
                        "observed_rate_s",
                    )
                    for r in rows
                ],
                dtype=float,
            )
            return t_arr, a_arr, y_arr

        t_tr, a_tr, y_tr = _extract_dsc(train_obs)

        # Good initial guess from log-linear Arrhenius estimate
        valid_pos = y_tr > 0.0
        if np.sum(valid_pos) >= 2:
            denom = np.maximum((np.clip(a_tr[valid_pos], 1e-9, 1.0 - 1e-9) ** fixed_m) * ((1.0 - np.clip(a_tr[valid_pos], 1e-9, 1.0 - 1e-9)) ** fixed_n), 1e-12)
            ln_k = np.log(y_tr[valid_pos] / denom)
            inv_rt = -1000.0 / (R_GAS * (t_tr[valid_pos] + 273.15))
            if np.std(inv_rt) > 1e-12:
                slope, intercept = np.polyfit(inv_rt, ln_k, 1)
                ea0_kj = float(np.clip(slope, 10.0, 200.0))
                ln_a0 = float(np.clip(intercept, -5.0, 40.0))
            else:
                ea0_kj, ln_a0 = 55.0, 12.0
        else:
            ea0_kj, ln_a0 = 55.0, 12.0

        # Scale residuals by typical y scale so least_squares converges accurately across magnitudes
        y_scale = max(float(np.median(np.abs(y_tr))), 1e-9)

        if fit_order:
            x0 = np.array([ln_a0, ea0_kj, max(0.0, fixed_m), max(0.2, fixed_n)], dtype=float)
            bounds = ([-10.0, 5.0, 0.0, 0.1], [45.0, 250.0, 3.0, 4.0])

            def _res_fn(p: np.ndarray) -> np.ndarray:
                pred = _dsc_rate_model(t_tr, a_tr, p[0], p[1], p[2], p[3])
                return (pred - y_tr) / y_scale
        else:
            x0 = np.array([ln_a0, ea0_kj], dtype=float)
            bounds = ([-10.0, 5.0], [45.0, 250.0])

            def _res_fn(p: np.ndarray) -> np.ndarray:
                pred = _dsc_rate_model(t_tr, a_tr, p[0], p[1], fixed_m, fixed_n)
                return (pred - y_tr) / y_scale

        lsq = least_squares(_res_fn, x0, bounds=bounds, method="trf", ftol=1e-12, xtol=1e-12, gtol=1e-12)
        if not lsq.success:
            raise RubberlabError("CALIBRATION_FAILED", f"Nonlinear least squares failed: {lsq.message}")

        p_opt = lsq.x
        ln_a_fit = float(p_opt[0])
        ea_kj_fit = float(p_opt[1])
        m_fit = float(p_opt[2]) if fit_order else float(fixed_m)
        n_fit = float(p_opt[3]) if fit_order else float(fixed_n)
        a_fit = float(math.exp(ln_a_fit))
        ea_j_fit = ea_kj_fit * 1000.0

        # Unscale Jacobian & residuals for physical covariance
        jac_phys = lsq.jac * y_scale
        resid_phys = lsq.fun * y_scale
        cov, se, t_crit = _jacobian_covariance(jac_phys, resid_phys)

        se_ln_a = float(se[0])
        se_ea_kj = float(se[1])
        se_a = a_fit * se_ln_a  # delta method: d(exp(ln_a))/d(ln_a) = exp(ln_a)
        se_ea_j = se_ea_kj * 1000.0

        fitted_params: dict[str, float] = {
            "A_s": a_fit,
            "ln_A": ln_a_fit,
            "Ea_J_mol": ea_j_fit,
            "Ea_kJ_mol": ea_kj_fit,
            "m": m_fit,
            "n": n_fit,
        }
        ci95: dict[str, list[float]] = {
            "A_s": [max(0.0, a_fit - t_crit * se_a), a_fit + t_crit * se_a],
            "Ea_J_mol": [max(0.0, ea_j_fit - t_crit * se_ea_j), ea_j_fit + t_crit * se_ea_j],
            "Ea_kJ_mol": [max(0.0, ea_kj_fit - t_crit * se_ea_kj), ea_kj_fit + t_crit * se_ea_kj],
        }
        std_err: dict[str, float] = {
            "A_s": se_a,
            "ln_A": se_ln_a,
            "Ea_J_mol": se_ea_j,
            "Ea_kJ_mol": se_ea_kj,
        }
        if fit_order:
            se_m = float(se[2])
            se_n = float(se[3])
            std_err["m"] = se_m
            std_err["n"] = se_n
            ci95["m"] = [max(0.0, m_fit - t_crit * se_m), m_fit + t_crit * se_m]
            ci95["n"] = [max(0.0, n_fit - t_crit * se_n), n_fit + t_crit * se_n]

        def _predict_rows(rows: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray]:
            if not rows:
                return np.array([], dtype=float), np.array([], dtype=float)
            t_r, a_r, y_r = _extract_dsc(rows)
            return y_r, _dsc_rate_model(t_r, a_r, ln_a_fit, ea_kj_fit, m_fit, n_fit)

    else:
        # General linear_response model: y = b0 + sum(bi * xi)
        tr_feats = [_extract_numeric_features(o) for o in train_obs]
        feat_names = sorted({k for f in tr_feats for k in f.keys()})
        if not feat_names:
            raise RubberlabError("INPUT_INCOMPLETE", "linear_response requires numeric features")
        x_tr = np.array([[f.get(k, 0.0) for k in feat_names] for f in tr_feats], dtype=float)
        y_tr = np.array([_as_finite_float(o.get("observed", o.get("value")), "observed") for o in train_obs], dtype=float)
        x_design = np.column_stack([np.ones(len(train_obs)), x_tr])

        def _lin_res(p: np.ndarray) -> np.ndarray:
            return x_design @ p - y_tr

        lsq = least_squares(_lin_res, np.zeros(x_design.shape[1]), method="trf")
        p_opt = lsq.x
        cov, se, t_crit = _jacobian_covariance(lsq.jac, lsq.fun)
        param_names = ["intercept"] + feat_names
        fitted_params = {name: float(val) for name, val in zip(param_names, p_opt)}
        std_err = {name: float(val) for name, val in zip(param_names, se)}
        ci95 = {
            name: [float(val - t_crit * s), float(val + t_crit * s)]
            for name, val, s in zip(param_names, p_opt, se)
        }

        def _predict_rows(rows: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray]:
            if not rows:
                return np.array([], dtype=float), np.array([], dtype=float)
            rf = [_extract_numeric_features(o) for o in rows]
            xm = np.column_stack([np.ones(len(rows)), np.array([[f.get(k, 0.0) for k in feat_names] for f in rf], dtype=float)])
            yr = np.array([_as_finite_float(o.get("observed", o.get("value")), "observed") for o in rows], dtype=float)
            return yr, xm @ p_opt

    y_tr_obs, y_tr_pred = _predict_rows(train_obs)
    y_val_obs, y_val_pred = _predict_rows(val_obs)
    y_te_obs, y_te_pred = _predict_rows(test_obs)

    all_obs_arr = np.concatenate([arr for arr in (y_tr_obs, y_val_obs, y_te_obs) if len(arr) > 0])
    all_pred_arr = np.concatenate([arr for arr in (y_tr_pred, y_val_pred, y_te_pred) if len(arr) > 0])

    metrics = {
        "train": _compute_regression_metrics(y_tr_obs, y_tr_pred, len(split["train_batches"])),
        "validation": _compute_regression_metrics(y_val_obs, y_val_pred, len(split["validation_batches"])),
        "test": _compute_regression_metrics(y_te_obs, y_te_pred, len(split["test_batches"])),
        "all": _compute_regression_metrics(
            all_obs_arr,
            all_pred_arr,
            len(split["train_batches"]) + len(split["validation_batches"]) + len(split["test_batches"]),
        ),
    }

    residuals_list: list[dict[str, Any]] = []
    idx_counter = 0
    for split_name, rows, y_o, y_p in (
        ("train", train_obs, y_tr_obs, y_tr_pred),
        ("validation", val_obs, y_val_obs, y_val_pred),
        ("test", test_obs, y_te_obs, y_te_pred),
    ):
        for r, obs_v, pred_v in zip(rows, y_o, y_p):
            residuals_list.append(
                {
                    "index": idx_counter,
                    "batch_ref": str(r["batch_ref"]),
                    "replicate_no": int(r.get("replicate_no", 1)),
                    "split": split_name,
                    "observed": float(obs_v),
                    "predicted": float(pred_v),
                    "residual": float(obs_v - pred_v),
                    "temperature_C": r.get("temperature_C"),
                    "conversion": r.get("conversion"),
                }
            )
            idx_counter += 1

    applicability_domain = build_applicability_domain(train_obs)

    has_holdout = len(val_obs) > 0 or len(test_obs) > 0
    holdout_r2 = metrics["validation"]["r2"] if len(val_obs) > 0 else metrics["test"]["r2"]
    if has_holdout and holdout_r2 is not None and holdout_r2 >= 0.70:
        status = "VALIDATED_WITHIN_DOMAIN"
    elif has_holdout and holdout_r2 is not None and holdout_r2 < 0.70:
        status = "VERIFICATION_FAILED"
    else:
        status = "CALIBRATED"

    return {
        "model_id": model_id,
        "model_type": m_type,
        "dataset_hash": dataset_hash,
        "epistemic_tag": "CALCULATED",
        "status": status,
        "batch_split": {
            "seed": int(seed),
            "train_batches": split["train_batches"],
            "validation_batches": split["validation_batches"],
            "test_batches": split["test_batches"],
            "zero_replicate_leakage": True,
        },
        "fitted_params": fitted_params,
        "fitted_params_uncertainty": {
            "std_err": std_err,
            "ci95": ci95,
            "covariance_matrix": [[float(c) for c in row] for row in cov],
        },
        "metrics": metrics,
        "residuals": residuals_list,
        "applicability_domain": applicability_domain,
        "citation_dois": list(CALIBRATION_CITATIONS),
    }


def generate_demo_dsc_dataset(seed: int = 42) -> list[dict[str, Any]]:
    """Generate a deterministic, realistic 6-batch (18-point) PU 2K DSC calibration dataset."""
    rng = np.random.default_rng(int(seed))
    true_ea = 54500.0  # J/mol
    true_a = 2.4e5     # 1/s
    batches = [
        ("DSC-B01", 9.0, "PU_2K", "EPDM"),
        ("DSC-B02", 10.5, "PU_2K", "EPDM"),
        ("DSC-B03", 12.0, "PU_2K", "EPDM"),
        ("DSC-B04", 13.0, "PU_2K", "EPDM"),
        ("DSC-B05", 14.5, "PU_2K", "EPDM"),
        ("DSC-B06", 15.5, "PU_2K", "EPDM"),
    ]
    temps_c = [85.0, 105.0, 125.0, 140.0]
    conversions = [0.15, 0.45, 0.75]
    obs: list[dict[str, Any]] = []
    for b_idx, (batch_ref, phr, chem, fam) in enumerate(batches):
        for rep in range(1, 4):
            temp_c = temps_c[(b_idx + rep) % len(temps_c)]
            alpha = conversions[(rep - 1) % len(conversions)]
            t_k = temp_c + 273.15
            rate_true = true_a * math.exp(-true_ea / (R_GAS * t_k)) * (1.0 - alpha)
            noisy = rate_true * float(1.0 + rng.normal(0.0, 0.015))
            obs.append(
                {
                    "batch_ref": batch_ref,
                    "replicate_no": rep,
                    "temperature_C": temp_c,
                    "conversion": alpha,
                    "observed_rate_s": round(max(1e-7, noisy), 8),
                    "features": {
                        "temperature_C": temp_c,
                        "binder_phr": phr,
                        "moisture_pct": round(0.22 + 0.03 * rep, 3),
                    },
                    "categorical": {
                        "binder_chemistry": chem,
                        "rubber_family": fam,
                    },
                }
            )
    return obs
