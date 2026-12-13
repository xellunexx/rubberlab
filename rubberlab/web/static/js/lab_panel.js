/**
 * RUBBERLAB — Slice 5: Bulgarian Laboratory Test Ingestion & Engine 6 Calibration Panel
 * Pure SVG parity & residual plots (100% offline, zero external CDN).
 */

const SVG_NS = "http://www.w3.org/2000/svg";

function escHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtNum(v, digits = 4) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  const n = Number(v);
  if (Math.abs(n) > 0 && (Math.abs(n) < 1e-3 || Math.abs(n) >= 1e5)) {
    return n.toExponential(3);
  }
  return n.toFixed(digits);
}

function statusBadgeClass(status) {
  switch (status) {
    case "VALIDATED_WITHIN_DOMAIN":
      return "ep-badge ep-measured";
    case "CALIBRATED":
      return "ep-badge ep-calculated";
    case "OUT_OF_DOMAIN":
    case "VERIFICATION_FAILED":
    case "REJECTED":
      return "ep-badge ep-danger";
    default:
      return "ep-badge ep-illustrative";
  }
}

function renderParitySvg(svgEl, residuals) {
  if (!svgEl) return;
  const W = 440;
  const H = 205;
  const pad = { l: 64, r: 16, t: 18, b: 32 };
  const pw = W - pad.l - pad.r;
  const ph = H - pad.t - pad.b;

  if (!residuals || !residuals.length) {
    svgEl.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svgEl.innerHTML = `<rect x="0" y="0" width="${W}" height="${H}" fill="#0b111b" rx="6" />
      <text x="${W / 2}" y="${H / 2}" text-anchor="middle" fill="#64748b" font-size="12">Няма калибрационни данни</text>`;
    return;
  }

  const allVals = residuals.flatMap((r) => [Number(r.observed), Number(r.predicted)]).filter(Number.isFinite);
  let vmin = Math.min(...allVals);
  let vmax = Math.max(...allVals);
  if (vmax <= vmin) {
    vmax = vmin + 1e-4;
  }
  const margin = (vmax - vmin) * 0.08;
  vmin -= margin;
  vmax += margin;

  const sx = (v) => pad.l + ((v - vmin) / (vmax - vmin)) * pw;
  const sy = (v) => pad.t + ph - ((v - vmin) / (vmax - vmin)) * ph;

  const splitColor = { train: "#38bdf8", validation: "#10b981", test: "#a855f7" };

  let grid = "";
  for (let i = 0; i <= 4; i++) {
    const frac = i / 4;
    const gx = pad.l + frac * pw;
    const gy = pad.t + frac * ph;
    const valY = vmax - frac * (vmax - vmin);
    const valX = vmin + frac * (vmax - vmin);
    grid += `<line x1="${pad.l}" y1="${gy.toFixed(1)}" x2="${W - pad.r}" y2="${gy.toFixed(1)}" stroke="#1e293b" stroke-width="1" />`;
    grid += `<line x1="${gx.toFixed(1)}" y1="${pad.t}" x2="${gx.toFixed(1)}" y2="${H - pad.b}" stroke="#1e293b" stroke-width="1" />`;
    grid += `<text x="${pad.l - 5}" y="${(gy + 3).toFixed(1)}" text-anchor="end" fill="#94a3b8" font-size="9.5" font-family="monospace">${fmtNum(valY, 3)}</text>`;
    if (i % 2 === 0) {
      grid += `<text x="${gx.toFixed(1)}" y="${H - pad.b + 13}" text-anchor="middle" fill="#94a3b8" font-size="9.5" font-family="monospace">${fmtNum(valX, 3)}</text>`;
    }
  }

  const diag = `<line x1="${sx(vmin).toFixed(1)}" y1="${sy(vmin).toFixed(1)}" x2="${sx(vmax).toFixed(1)}" y2="${sy(vmax).toFixed(1)}" stroke="#f59e0b" stroke-width="1.4" stroke-dasharray="4 3" />`;

  const pts = residuals
    .map((r) => {
      const cx = sx(Number(r.observed)).toFixed(1);
      const cy = sy(Number(r.predicted)).toFixed(1);
      const col = splitColor[r.split] || "#38bdf8";
      return `<circle cx="${cx}" cy="${cy}" r="4.2" fill="${col}" fill-opacity="0.88" stroke="#090d14" stroke-width="1"><title>${escHtml(r.batch_ref)} (${r.split}): obs=${fmtNum(r.observed, 4)}, pred=${fmtNum(r.predicted, 4)}</title></circle>`;
    })
    .join("");

  svgEl.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svgEl.innerHTML = `
    <rect x="0" y="0" width="${W}" height="${H}" fill="#0b111b" rx="6" />
    ${grid}
    ${diag}
    ${pts}
    <text x="${pad.l + pw / 2}" y="${H - 4}" text-anchor="middle" fill="#cbd5e1" font-size="10">Измерено (Observed)</text>
    <text x="12" y="${pad.t + ph / 2}" text-anchor="middle" fill="#cbd5e1" font-size="10" transform="rotate(-90 12 ${pad.t + ph / 2})">Прогнозирано (Predicted)</text>
    <g font-size="9.5" fill="#cbd5e1">
      <circle cx="${pad.l + 8}" cy="${pad.t + 8}" r="3.2" fill="#38bdf8" /><text x="${pad.l + 15}" y="${pad.t + 11}">Train</text>
      <circle cx="${pad.l + 55}" cy="${pad.t + 8}" r="3.2" fill="#10b981" /><text x="${pad.l + 62}" y="${pad.t + 11}">Val</text>
      <circle cx="${pad.l + 92}" cy="${pad.t + 8}" r="3.2" fill="#a855f7" /><text x="${pad.l + 99}" y="${pad.t + 11}">Test</text>
    </g>
  `;
}

function renderResidualSvg(svgEl, residuals) {
  if (!svgEl) return;
  const W = 440;
  const H = 205;
  const pad = { l: 68, r: 16, t: 18, b: 32 };
  const pw = W - pad.l - pad.r;
  const ph = H - pad.t - pad.b;

  if (!residuals || !residuals.length) {
    svgEl.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svgEl.innerHTML = `<rect x="0" y="0" width="${W}" height="${H}" fill="#0b111b" rx="6" />
      <text x="${W / 2}" y="${H / 2}" text-anchor="middle" fill="#64748b" font-size="12">Няма остатъци</text>`;
    return;
  }

  const resVals = residuals.map((r) => Number(r.residual)).filter(Number.isFinite);
  const maxAbs = Math.max(1e-6, ...resVals.map((v) => Math.abs(v))) * 1.18;
  const sx = (i) => pad.l + ((i + 0.5) / residuals.length) * pw;
  const sy = (v) => pad.t + ph / 2 - (v / maxAbs) * (ph / 2);
  const yZero = sy(0);

  const splitColor = { train: "#38bdf8", validation: "#10b981", test: "#a855f7" };

  let grid = "";
  for (const frac of [-1, -0.5, 0, 0.5, 1]) {
    const val = frac * maxAbs;
    const gy = sy(val);
    grid += `<line x1="${pad.l}" y1="${gy.toFixed(1)}" x2="${W - pad.r}" y2="${gy.toFixed(1)}" stroke="${frac === 0 ? "#f59e0b" : "#1e293b"}" stroke-width="${frac === 0 ? "1.3" : "1"}" ${frac === 0 ? 'stroke-dasharray="4 3"' : ""} />`;
    grid += `<text x="${pad.l - 5}" y="${(gy + 3).toFixed(1)}" text-anchor="end" fill="#94a3b8" font-size="9.5" font-family="monospace">${fmtNum(val, 3)}</text>`;
  }

  const stems = residuals
    .map((r, idx) => {
      const x = sx(idx).toFixed(1);
      const y = sy(Number(r.residual)).toFixed(1);
      const col = splitColor[r.split] || "#38bdf8";
      return `
        <line x1="${x}" y1="${yZero.toFixed(1)}" x2="${x}" y2="${y}" stroke="${col}" stroke-width="1.5" stroke-opacity="0.7" />
        <circle cx="${x}" cy="${y}" r="3.8" fill="${col}" stroke="#090d14" stroke-width="1">
          <title>${escHtml(r.batch_ref)} (${r.split}): resid=${fmtNum(r.residual, 5)}</title>
        </circle>
      `;
    })
    .join("");

  svgEl.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svgEl.innerHTML = `
    <rect x="0" y="0" width="${W}" height="${H}" fill="#0b111b" rx="6" />
    ${grid}
    ${stems}
    <text x="${pad.l + pw / 2}" y="${H - 4}" text-anchor="middle" fill="#cbd5e1" font-size="10">Проба № (групирано по batch_ref)</text>
    <text x="12" y="${pad.t + ph / 2}" text-anchor="middle" fill="#cbd5e1" font-size="10" transform="rotate(-90 12 ${pad.t + ph / 2})">Остатък (Obs − Pred)</text>
  `;
}

export class LabCalibrationPanel {
  constructor({ api, showToast }) {
    this.api = api;
    this.showToast = showToast || (() => {});
    this.latestRun = null;
    this.latestUncertainty = null;
    this._bound = false;
  }

  bind() {
    if (this._bound) return;
    this._bound = true;

    const form = document.getElementById("lab-test-form");
    if (form) {
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        await this.submitLabTest();
      });
    }

    const btnDemo = document.getElementById("btn-cal-demo");
    if (btnDemo) {
      btnDemo.addEventListener("click", () => this.runCalibration({ use_demo_dataset: true }));
    }

    const btnFromLab = document.getElementById("btn-cal-from-lab");
    if (btnFromLab) {
      btnFromLab.addEventListener("click", () => this.runCalibration({ from_lab_tests: true }));
    }

    const oodForm = document.getElementById("ood-probe-form");
    if (oodForm) {
      oodForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        await this.evaluateOodProbe();
      });
    }

    const btnIn = document.getElementById("btn-ood-preset-in");
    if (btnIn) {
      btnIn.addEventListener("click", async () => {
        this._setProbeInputs("PU_2K", "EPDM", "12.0", "110");
        await this.evaluateOodProbe();
      });
    }

    const btnOut = document.getElementById("btn-ood-preset-out");
    if (btnOut) {
      btnOut.addEventListener("click", async () => {
        this._setProbeInputs("PU_1K_MOISTURE", "EPDM", "24.0", "110");
        await this.evaluateOodProbe();
      });
    }
  }

  _setProbeInputs(chem, fam, phr, temp) {
    const cEl = document.getElementById("ood-binder-chem");
    const fEl = document.getElementById("ood-rubber-fam");
    const pEl = document.getElementById("ood-phr");
    const tEl = document.getElementById("ood-temp");
    if (cEl) cEl.value = chem;
    if (fEl) fEl.value = fam;
    if (pEl) pEl.value = phr;
    if (tEl) tEl.value = temp;
  }

  async load() {
    this.bind();
    await Promise.all([this.loadLabTests(), this.loadCalibrationRuns()]);
  }

  async submitLabTest() {
    const standard = document.getElementById("lab-standard")?.value || "DSC_CURE";
    const batchRef = document.getElementById("lab-batch-ref")?.value.trim() || "";
    const operator = document.getElementById("lab-operator")?.value.trim() || "";
    const metric = document.getElementById("lab-metric")?.value.trim() || "cure_rate_s";
    const unit = document.getElementById("lab-unit")?.value.trim() || "1/s";
    const val1 = document.getElementById("lab-val1")?.value.trim() || "";
    const val2 = document.getElementById("lab-val2")?.value.trim() || "";

    const results = [];
    if (val1) {
      results.push({
        replicate_no: 1,
        specimen_location: "core",
        metric_name: metric,
        value_text: val1,
        unit,
        epistemic_tag: "MEASURED",
      });
    }
    if (val2) {
      results.push({
        replicate_no: 2,
        specimen_location: "surface",
        metric_name: metric,
        value_text: val2,
        unit,
        epistemic_tag: "MEASURED",
      });
    }

    try {
      const resp = await this.api("/api/v1/laboratory-tests", {
        method: "POST",
        body: JSON.stringify({
          batch_ref: batchRef,
          standard_code: standard,
          operator: operator || null,
          conditioning_history: "23°C / 50% RH / 24h",
          results,
        }),
      });
      this.showToast(`Записан е лабораторен тест ${resp.laboratory_test.test_id} (${resp.results.length} реплики MEASURED).`);
      await this.loadLabTests();
    } catch (err) {
      this.showToast(`Грешка при запис: ${err.message}`);
    }
  }

  async loadLabTests() {
    const tbody = document.getElementById("lab-tests-tbody");
    const countEl = document.getElementById("lab-tests-count");
    if (!tbody) return;
    try {
      const resp = await this.api("/api/v1/laboratory-tests");
      const tests = resp.laboratory_tests || [];
      if (countEl) countEl.textContent = String(tests.length);
      if (!tests.length) {
        tbody.innerHTML = `<tr><td colspan="5" class="muted">Няма записани лабораторни тестове. Добавете проба от формата по-горе.</td></tr>`;
        return;
      }
      tbody.innerHTML = tests
        .map((t) => {
          const vals = (t.results || [])
            .map((r) => `R${r.replicate_no}: ${escHtml(r.value_text)} ${escHtml(r.unit)}`)
            .join(" · ");
          return `
            <tr>
              <td class="mono">${escHtml(t.test_id)}</td>
              <td class="mono">${escHtml(t.batch_ref)}</td>
              <td class="mono">${escHtml(t.standard_code)}</td>
              <td class="mono">${vals || "—"}</td>
              <td><span class="ep-badge ep-measured">ИЗМЕРЕНО (MEASURED)</span></td>
            </tr>
          `;
        })
        .join("");
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="5" class="muted">${escHtml(err.message)}</td></tr>`;
    }
  }

  async loadCalibrationRuns() {
    try {
      const resp = await this.api("/api/v1/calibration/runs");
      const runs = resp.calibration_runs || [];
      if (runs.length > 0 && !this.latestRun) {
        this.latestRun = runs[0];
        this.renderCalibrationRun(runs[0], null);
      }
    } catch (_) {
      // Ignore if DB not initialized
    }
  }

  async runCalibration(opts) {
    try {
      const resp = await this.api("/api/v1/calibration/fit", {
        method: "POST",
        body: JSON.stringify({
          model_id: "pu-cure-kinetics-v1.0.0",
          model_type: "dsc_arrhenius",
          seed: 42,
          val_fraction: 0.2,
          test_fraction: 0.2,
          ...opts,
        }),
      });
      this.latestRun = resp.calibration_run;
      this.latestUncertainty = resp.fitted_params_uncertainty || null;
      this.renderCalibrationRun(this.latestRun, this.latestUncertainty);
      window.__RUBBERLAB_CAL_ID = this.latestRun.cal_id;
      this.showToast(`Калибрацията ${this.latestRun.cal_id} завърши: ${this.latestRun.status}`);
      await this.evaluateOodProbe();
    } catch (err) {
      this.showToast(`Калибрацията неуспешна: ${err.message}`);
    }
  }

  renderCalibrationRun(run, uncertainty) {
    if (!run) return;
    const statusBadge = document.getElementById("cal-status-badge");
    if (statusBadge) {
      statusBadge.textContent = run.status;
      statusBadge.className = statusBadgeClass(run.status);
    }

    const calIdEl = document.getElementById("cal-run-id");
    if (calIdEl) calIdEl.textContent = `${run.cal_id} · ${run.model_id}`;

    const fp = run.fitted_params || {};
    const ci = uncertainty?.ci95 || {};
    const paramsEl = document.getElementById("cal-fitted-params");
    if (paramsEl) {
      const eaCi = ci.Ea_kJ_mol ? ` [95% CI: ${fmtNum(ci.Ea_kJ_mol[0], 2)}–${fmtNum(ci.Ea_kJ_mol[1], 2)}]` : "";
      const aCi = ci.A_s ? ` [95% CI: ${fmtNum(ci.A_s[0], 2)}–${fmtNum(ci.A_s[1], 2)}]` : "";
      paramsEl.innerHTML = `
        <div class="cal-param-row"><span>Активираща енергия E<sub>a</sub>:</span><strong class="mono">${fmtNum(fp.Ea_kJ_mol, 2)} kJ/mol${eaCi}</strong></div>
        <div class="cal-param-row"><span>Предекспоненциален фактор A:</span><strong class="mono">${fmtNum(fp.A_s, 2)} 1/s${aCi}</strong></div>
        <div class="cal-param-row"><span>Ред на реакцията (m, n):</span><strong class="mono">m=${fmtNum(fp.m, 2)}, n=${fmtNum(fp.n, 2)}</strong></div>
      `;
    }

    const mTr = run.metrics?.train || {};
    const mVal = run.metrics?.validation || {};
    const setTxt = (id, txt) => {
      const el = document.getElementById(id);
      if (el) el.textContent = txt;
    };
    setTxt("cal-mae-val", `${fmtNum(mTr.mae, 5)} / ${fmtNum(mVal.mae, 5)}`);
    setTxt("cal-rmse-val", `${fmtNum(mTr.rmse, 5)} / ${fmtNum(mVal.rmse, 5)}`);
    setTxt("cal-r2-val", `${fmtNum(mTr.r2, 4)} / ${fmtNum(mVal.r2, 4)}`);

    const split = run.batch_split || {};
    const splitEl = document.getElementById("cal-batch-split");
    if (splitEl) {
      splitEl.innerHTML = `
        <div class="batch-split-row">
          <span class="ep-badge ep-measured">0% изтичане на реплики (batch_ref групирано)</span>
          <span class="mono muted">seed=${split.seed ?? 42}</span>
        </div>
        <div class="batch-split-lists mono">
          <span><strong>Train:</strong> ${(split.train_batches || []).join(", ") || "—"}</span>
          <span><strong>Val:</strong> ${(split.validation_batches || []).join(", ") || "—"}</span>
          <span><strong>Test:</strong> ${(split.test_batches || []).join(", ") || "—"}</span>
        </div>
      `;
    }

    renderParitySvg(document.getElementById("chart-cal-parity-svg"), run.residuals || []);
    renderResidualSvg(document.getElementById("chart-cal-residual-svg"), run.residuals || []);
  }

  async evaluateOodProbe() {
    const verdictBox = document.getElementById("ood-verdict-box");
    if (!verdictBox) return;
    if (!this.latestRun) {
      verdictBox.innerHTML = `<div class="muted">Първо стартирайте калибрация, за да се изчисли областта на приложимост.</div>`;
      return;
    }

    const chem = document.getElementById("ood-binder-chem")?.value || "PU_2K";
    const fam = document.getElementById("ood-rubber-fam")?.value || "EPDM";
    const phr = Number(document.getElementById("ood-phr")?.value || 12.0);
    const temp = Number(document.getElementById("ood-temp")?.value || 110.0);

    try {
      const resp = await this.api("/api/v1/calibration/evaluate-domain", {
        method: "POST",
        body: JSON.stringify({
          cal_id: this.latestRun.cal_id,
          query: {
            features: {
              temperature_C: temp,
              binder_phr: phr,
              moisture_pct: 0.28,
            },
            categorical: {
              binder_chemistry: chem,
              rubber_family: fam,
            },
          },
        }),
      });
      const ev = resp.evaluation;
      const badgeCls = statusBadgeClass(ev.calibration_status);
      const mahalTxt =
        ev.mahalanobis_distance !== null && ev.mahalanobis_distance !== undefined
          ? `Махаланобис D_M = ${fmtNum(ev.mahalanobis_distance, 3)} (праг ${fmtNum(ev.mahalanobis_threshold, 3)})`
          : "Махаланобис: —";
      const reasonsHtml =
        ev.reasons_bg && ev.reasons_bg.length
          ? `<ul class="ood-reasons">${ev.reasons_bg.map((r) => `<li>${escHtml(r)}</li>`).join("")}</ul>`
          : `<div class="muted">Всички числови граници, категориални фамилии и разстоянието на Махаланобис са в калибрирания обхват.</div>`;

      verdictBox.innerHTML = `
        <div class="ood-verdict-head">
          <span id="ood-status-badge" class="${badgeCls}">${escHtml(ev.calibration_status)}</span>
          <span class="mono muted">${mahalTxt}</span>
        </div>
        ${reasonsHtml}
      `;
    } catch (err) {
      verdictBox.innerHTML = `<div class="alert-item alert-critical">${escHtml(err.message)}</div>`;
    }
  }
}
