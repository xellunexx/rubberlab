"""Rule-based material compatibility, GHS hazard, moisture/CO2, and process-route guardrails.

Enforces:
- Spec 0.1: Epistemic integrity (never fabricates supplier TDS/SDS/CoA approvals).
- Spec 2.1 / 3.7: Strict separation between TPU thermoplastic route and reactive PU routes.
- Spec 6.8 / 12.2: Catalyst & reactive optimization guardrail (FORBIDDEN_CATALYST_RECOMMENDATION).
- Spec 12.3: Moisture / CO2 foaming and blister hazard screening.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from rubberlab.domain.errors import RubberlabError
from rubberlab.science.seed_pack import PUBCHEM_COMPOUNDS, OPENALEX_CITATIONS

VALID_BINDER_SYSTEM_TYPES: frozenset[str] = frozenset(
    {"PU_1K_MOISTURE", "PU_2K_NCO_OH", "TPU_THERMOPLASTIC", "UNKNOWN"}
)

_ISOCYANATE_KEYS: frozenset[str] = frozenset({"4_4_MDI", "2_4_MDI", "2_4_TDI", "HDI", "IPDI"})
_SENSITIZER_H_CODES: frozenset[str] = frozenset({"H334", "H317", "H330", "H351"})


def _parse_optional_decimal(value: Any, field_name: str) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise RubberlabError("INVALID_ARGUMENTS", f"{field_name} must be a decimal number")
    try:
        dec = Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise RubberlabError("INVALID_ARGUMENTS", f"{field_name} is not a valid decimal: {value!r}") from exc
    if not dec.is_finite() or dec < Decimal("0"):
        raise RubberlabError("INVALID_ARGUMENTS", f"{field_name} must be a finite non-negative number")
    return dec


def evaluate_compatibility(
    families: list[str],
    binder_system_type: str = "UNKNOWN",
    process_route: str | None = None,
    moisture_pct: Decimal | str | None = None,
    has_sds: bool = False,
    recommend_catalyst: bool = False,
    optimize_catalyst: bool = False,
    recycled_inspected: bool = False,
) -> dict[str, Any]:
    """Evaluate formulation compatibility, process-route safety, and GHS/moisture hazards."""
    # Spec 6.8 / 12.2: Hard catalyst recommendation guardrail
    if recommend_catalyst or optimize_catalyst:
        raise RubberlabError(
            "FORBIDDEN_CATALYST_RECOMMENDATION",
            "RUBBERLAB never recommends catalyst species, substitutions, loadings, or reactive optimization (Spec 6.8, 12.2).",
        )

    if not isinstance(families, list) or not all(isinstance(f, str) for f in families):
        raise RubberlabError("INVALID_ARGUMENTS", "families must be a list of material family strings")

    norm_families = [f.strip().upper() for f in families if f.strip()]
    binder_type = (binder_system_type or "UNKNOWN").strip().upper()
    if binder_type not in VALID_BINDER_SYSTEM_TYPES:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"binder_system_type must be one of {sorted(VALID_BINDER_SYSTEM_TYPES)}, got {binder_system_type!r}",
        )

    route = (process_route or "").strip().upper()
    if not route:
        if binder_type in ("PU_1K_MOISTURE", "PU_2K_NCO_OH"):
            route = "PU_REACTIVE"
        elif binder_type == "TPU_THERMOPLASTIC":
            route = "TPU_THERMOPLASTIC"
        else:
            route = "UNKNOWN"

    # Spec 2.1 / 3.7: Strict TPU vs reactive PU route separation
    has_tpu = "TPU" in norm_families
    has_pu = "PU_BINDER" in norm_families
    if route == "PU_REACTIVE" and (has_tpu or binder_type == "TPU_THERMOPLASTIC"):
        raise RubberlabError(
            "WRONG_PROCESS_ROUTE",
            "TPU requires a thermoplastic thermal route and cannot be evaluated on the reactive PU cure path (Spec 2.1, 3.7).",
        )
    if has_tpu and has_pu:
        raise RubberlabError(
            "WRONG_PROCESS_ROUTE",
            "Mixed TPU thermoplastic and reactive PU_BINDER families cannot share a single reactive PU cure route (Spec 2.1, 3.7).",
        )

    moisture = _parse_optional_decimal(moisture_pct, "moisture_pct")

    hazards: list[dict[str, Any]] = []
    missing_inputs: list[str] = []

    if binder_type == "UNKNOWN":
        missing_inputs.append("binder_system_type (1K_MOISTURE vs 2K_NCO_OH vs TPU_THERMOPLASTIC)")

    if moisture is None:
        missing_inputs.append("lot_moisture_pct (Karl Fischer / moisture analyzer)")

    # GHS sensitization/toxicity warnings for reactive PU binders & catalysts
    if has_pu or binder_type in ("PU_1K_MOISTURE", "PU_2K_NCO_OH"):
        hazards.append(
            {
                "code": "GHS_ISOCYANATE_SENSITIZER",
                "severity": "HIGH",
                "message_en": "Reactive PU binder contains diisocyanates (e.g. 4,4'-MDI / HDI / IPDI): respiratory and skin sensitization hazard (GHS H334, H317, H330). Verify supplier SDS.",
                "message_bg": "Реактивното PU свързващо вещество съдържа диизоцианати (напр. 4,4'-MDI / HDI / IPDI): опасност от респираторна и кожна сенсибилизация (GHS H334, H317, H330). Проверете актуален SDS.",
                "h_codes": ["H334", "H317", "H330"],
            }
        )
        if not has_sds:
            hazards.append(
                {
                    "code": "MISSING_SDS_WARNING",
                    "severity": "HIGH",
                    "message_en": "No linked supplier Safety Data Sheet (SDS) found for reactive PU binder grade.",
                    "message_bg": "Липсва прикачен информационен лист за безопасност (SDS) от доставчика за реактивната PU смола.",
                }
            )

    if "CATALYST" in norm_families:
        hazards.append(
            {
                "code": "GHS_CATALYST_HANDLING",
                "severity": "HIGH",
                "message_en": "Catalyst present (e.g. amine DABCO / organotin DBTDL): acute toxicity / corrosive / mutagenic hazard check required via supplier SDS. RUBBERLAB does not recommend catalyst dosages.",
                "message_bg": "Присъства катализатор (напр. амин DABCO / органокалаен DBTDL): изисква се проверка по SDS на доставчика. RUBBERLAB не препоръчва дозировки на катализатори.",
                "h_codes": ["H301", "H314", "H330", "H341"],
            }
        )

    # Moisture & CO2 blister risk (Spec 12.3)
    co2_risk = "UNKNOWN"
    if moisture is not None and (has_pu or binder_type in ("PU_1K_MOISTURE", "PU_2K_NCO_OH")):
        if binder_type == "PU_2K_NCO_OH":
            if moisture >= Decimal("1.0"):
                co2_risk = "CRITICAL_BLISTER_RISK"
                hazards.append(
                    {
                        "code": "CRITICAL_BLISTER_RISK",
                        "severity": "CRITICAL",
                        "message_en": f"Granule moisture {moisture}% H2O in 2K PU system triggers severe NCO + H2O -> CO2 gas generation and blistering.",
                        "message_bg": f"Влагата в гранулата ({moisture}% H2O) при 2K PU система води до бурна реакция NCO + H2O -> CO2 и критичен риск от мехури и разслояване.",
                    }
                )
            elif moisture > Decimal("0.5"):
                co2_risk = "ELEVATED"
                hazards.append(
                    {
                        "code": "ELEVATED_MOISTURE_CO2_RISK",
                        "severity": "MEDIUM",
                        "message_en": f"Elevated moisture {moisture}% H2O in 2K PU system: verify granule drying before dosing.",
                        "message_bg": f"Повишена влага ({moisture}% H2O) при 2K PU система: проверете изсушаването на гранулата преди дозиране.",
                    }
                )
            else:
                co2_risk = "LOW"
        elif binder_type == "PU_1K_MOISTURE":
            if moisture >= Decimal("1.0"):
                co2_risk = "CRITICAL_BLISTER_RISK"
                hazards.append(
                    {
                        "code": "CRITICAL_BLISTER_RISK",
                        "severity": "CRITICAL",
                        "message_en": f"Excessive granule moisture {moisture}% H2O in 1K moisture-cure PU causes rapid skin-over, CO2 foaming, and core blistering.",
                        "message_bg": f"Прекомерна влага ({moisture}% H2O) при 1K влаговтвърдяващ PU причинява бързо образуване на кора, CO2 разпенване и мехури.",
                    }
                )
            elif moisture > Decimal("0.5"):
                co2_risk = "ELEVATED"
                hazards.append(
                    {
                        "code": "ELEVATED_MOISTURE_CO2_RISK",
                        "severity": "MEDIUM",
                        "message_en": f"Moisture {moisture}% H2O accelerates 1K PU cure and increases CO2 foaming risk in thick tiles.",
                        "message_bg": f"Влагата ({moisture}% H2O) ускорява 1K PU реакцията и повишава риска от CO2 порьозност при дебели плочи.",
                    }
                )
            else:
                co2_risk = "LOW"

    if "RECYCLED_RUBBER" in norm_families and not recycled_inspected:
        missing_inputs.append("recycled_rubber_contamination_and_oil_inspection")
        hazards.append(
            {
                "code": "RECYCLED_SURFACE_ABSORPTION_UNCHARACTERIZED",
                "severity": "MEDIUM",
                "message_en": "Recycled rubber textile fiber / residual oil content is uncharacterized; binder absorption may increase.",
                "message_bg": "Рециклираният каучук няма измерен контрол за текстил/масла; възможна е повишена абсорбция на смола.",
            }
        )

    # Determine verdict
    has_critical = any(h["severity"] == "CRITICAL" for h in hazards)
    if has_critical:
        verdict = "HAZARD_BLOCKED"
    elif binder_type == "UNKNOWN" or not norm_families:
        verdict = "NOT_ESTABLISHED"
    elif missing_inputs or hazards:
        verdict = "COMPATIBLE_WITH_CONDITIONS"
    else:
        verdict = "COMPATIBLE_WITH_CONDITIONS"

    # Match relevant PubChem & OpenAlex references
    pubchem_refs = [
        {
            "key": c["key"],
            "name": c["query_name"],
            "material_family": c["material_family"],
            "cid": c["cid"],
            "molecular_formula": c["molecular_formula"],
            "pubchem_url": c["pubchem_url"],
            "ghs_signal_word": c["ghs_summary"]["signal_word"],
            "h_codes": c["ghs_summary"]["h_codes"],
        }
        for c in PUBCHEM_COMPOUNDS
        if c["material_family"] in norm_families or c["key"] in ("WATER", "CO2")
    ]

    relevant_topics = {"RUBBER_PU_COMPOSITE"}
    if binder_type == "PU_1K_MOISTURE":
        relevant_topics.add("PU_MOISTURE_CURE")
    elif binder_type == "PU_2K_NCO_OH":
        relevant_topics.add("PU_CURE_KINETICS")
    else:
        relevant_topics.update({"PU_CURE_KINETICS", "PU_MOISTURE_CURE"})

    citation_refs = [
        {
            "topic": cit["topic"],
            "doi": cit["doi"],
            "title": cit["title"],
            "publication_year": cit["publication_year"],
            "venue": cit["venue"],
            "spec_tier": 4,
        }
        for cit in OPENALEX_CITATIONS
        if cit["topic"] in relevant_topics
    ]

    return {
        "binder_system_type": binder_type,
        "process_route": route,
        "verdict": verdict,
        "co2_blister_risk": co2_risk,
        "hazards": hazards,
        "missing_inputs": missing_inputs,
        "pubchem_references": pubchem_refs,
        "citation_references": citation_refs,
        "epistemic_tag": "CALCULATED",
        "caveat": "Rule-based Tier-4 scientific screening only; commercial supplier grade/lot TDS, SDS, and CoA govern production approval.",
    }
