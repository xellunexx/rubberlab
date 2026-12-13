"""Engine 7 — Real Sapromat (Mechanics of Materials) & Innoflex / Conradi+Kaiser Product Benchmarks.

Converts practical shop-floor inputs (kg, L, bar, °C, min) into the coupled 5-engine
physics/chemistry pipeline (CoupledProcessPipelineAdapter) and computes cellular-solid
mechanical properties grounded in:
  - Gibson & Ashby cellular-solids scaling (DOI: 10.1017/CBO9781139878326)
  - Gent elastic modulus <-> Shore A hardness relation (DOI: 10.5254/1.3538398)
  - Kozeny-Carman granular drainage permeability (DOI: 10.1016/j.powtec.2010.07.025)
  - EN 1177 HIC attenuation window & ISO 37 / ISO 34-1 / ISO 3386 / ISO 815-1 scaling
"""

from __future__ import annotations

import math
from typing import Any

from rubberlab.domain.errors import RubberlabError
from rubberlab.engines.base import (
    canonical_snapshot_hash,
    check_catalyst_guardrail,
    parse_positive_float,
    require_operating_mode,
    resolve_epistemic_and_calibration,
)
from rubberlab.engines.orchestrator import CoupledProcessPipelineAdapter

SAPROMAT_CITATIONS: tuple[str, ...] = (
    "10.1017/CBO9781139878326",
    "10.5254/1.3538398",
    "10.1016/j.powtec.2010.07.025",
    "10.1016/j.tca.2022.179243",
)

DEFAULT_PRICES: dict[str, float] = {
    "price_sbr_eur_kg": 0.42,
    "price_epdm_eur_kg": 2.35,
    "price_binder_eur_kg": 3.40,
    "price_pigment_eur_kg": 2.90,
    "price_filler_eur_kg": 0.25,
}

MOISTURE_PRESETS_PCT: dict[str, float] = {
    "dry": 0.15,
    "damp": 0.45,
    "wet": 1.10,
}

GRANULE_D50_MM: dict[str, float] = {
    "0.5-1.5": 1.0,
    "1.0-3.5": 2.25,
    "2.0-5.0": 3.5,
}

# Real Cemilusta hydraulic hot & cold presses from online-catalog.pdf
CEMILUSTA_PRESSES: dict[str, dict[str, Any]] = {
    "ssp_125_t": {
        "id": "ssp_125_t",
        "name": "Cemilusta SSP-125 T",
        "category": "Тестова / единична преса (500×500 мм)",
        "platen_l_mm": 600,
        "platen_w_mm": 600,
        "useful_l_mm": 500,
        "useful_w_mm": 500,
        "tonnage_tons": 125.0,
        "full_platen_kg_cm2": 40.0,
        "half_platen_kg_cm2": 49.0,
        "max_specific_kg_cm2": 49.0,
        "pistons": "1 × Ø240 мм",
        "opening_mm": 200,
        "heating_type": "steel_electric",
        "connected_kw": 12.0,
        "kwh_per_hour": 6.5,
        "drive_kw": 3.0,
        "hot_press": True,
        "notes_bg": "Стоманени плочи 600×600 (полезна площ 500×500 мм); идеална за единична плоча до 49 kg/cm².",
    },
    "ssp_180_t": {
        "id": "ssp_180_t",
        "name": "Cemilusta SSP-180 T",
        "category": "Високонапорна тестова преса (500×500 мм)",
        "platen_l_mm": 600,
        "platen_w_mm": 600,
        "useful_l_mm": 500,
        "useful_w_mm": 500,
        "tonnage_tons": 180.0,
        "full_platen_kg_cm2": 75.0,
        "half_platen_kg_cm2": 75.0,
        "max_specific_kg_cm2": 75.0,
        "pistons": "1 × Ø280 мм",
        "opening_mm": 200,
        "heating_type": "steel_electric",
        "connected_kw": 12.0,
        "kwh_per_hour": 6.5,
        "drive_kw": 3.0,
        "hot_press": True,
        "notes_bg": "До 75 kg/cm² (~73.5 bar) за свръхплътни плочи и гумено-метални лагери.",
    },
    "formmatic_160_7": {
        "id": "formmatic_160_7",
        "name": "Cemilusta FORMMATIC 160-7",
        "category": "Течно нагрята преса (без количка)",
        "platen_l_mm": 2100,
        "platen_w_mm": 950,
        "useful_l_mm": 2100,
        "useful_w_mm": 950,
        "tonnage_tons": 140.0,
        "full_platen_kg_cm2": 7.0,
        "half_platen_kg_cm2": 7.0,
        "max_specific_kg_cm2": 7.0,
        "pistons": "8 × Ø100 + 2 × Ø45 мм",
        "opening_mm": 250,
        "heating_type": "liquid_thermal_oil",
        "connected_kw": 18.0,
        "kwh_per_hour": 7.2,
        "drive_kw": 3.0,
        "hot_press": True,
        "notes_bg": "Течно нагряване, 7 kg/cm² равномерно по цялата плоча 2100×950 мм.",
    },
    "formmatic_230_10": {
        "id": "formmatic_230_10",
        "name": "Cemilusta FORMMATIC 230-10",
        "category": "Течно нагрята преса с количка",
        "platen_l_mm": 2350,
        "platen_w_mm": 1350,
        "useful_l_mm": 2350,
        "useful_w_mm": 1350,
        "tonnage_tons": 317.0,
        "full_platen_kg_cm2": 10.0,
        "half_platen_kg_cm2": 10.0,
        "max_specific_kg_cm2": 10.0,
        "pistons": "4 × Ø180 + 4 × Ø50 мм",
        "opening_mm": 250,
        "heating_type": "liquid_thermal_oil",
        "connected_kw": 26.0,
        "kwh_per_hour": 10.5,
        "drive_kw": 4.0,
        "hot_press": True,
        "notes_bg": "С количка, 10 kg/cm² по площ 2350×1350 мм — идеална за серийни плочи и плътни постелки.",
    },
    "ssp_60": {
        "id": "ssp_60",
        "name": "Cemilusta SSP-60",
        "category": "Хидравлична гореща плоча-преса (60 t)",
        "platen_l_mm": 2200,
        "platen_w_mm": 1100,
        "useful_l_mm": 2200,
        "useful_w_mm": 1100,
        "tonnage_tons": 60.0,
        "full_platen_kg_cm2": 2.2,
        "half_platen_kg_cm2": 4.5,
        "max_specific_kg_cm2": 5.5,
        "pistons": "4 × Ø70 мм",
        "opening_mm": 380,
        "heating_type": "heated_platen",
        "connected_kw": 6.0,
        "kwh_per_hour": 2.1,
        "drive_kw": 1.5,
        "hot_press": True,
        "notes_bg": "2.2 kg/cm² при 100% плоча / 4.5 kg/cm² при 50% запълване; само 2.1 kWh/ч.",
    },
    "ssp_80": {
        "id": "ssp_80",
        "name": "Cemilusta SSP-80",
        "category": "Хидравлична гореща плоча-преса (80 t)",
        "platen_l_mm": 2500,
        "platen_w_mm": 1300,
        "useful_l_mm": 2500,
        "useful_w_mm": 1300,
        "tonnage_tons": 80.0,
        "full_platen_kg_cm2": 2.5,
        "half_platen_kg_cm2": 5.0,
        "max_specific_kg_cm2": 6.0,
        "pistons": "6 × Ø70 мм",
        "opening_mm": 380,
        "heating_type": "heated_platen",
        "connected_kw": 8.2,
        "kwh_per_hour": 2.3,
        "drive_kw": 1.5,
        "hot_press": True,
        "notes_bg": "2.5 kg/cm² при 100% / 5.0 kg/cm² при 50%; събира до 10 калъпа 500×500 мм.",
    },
    "ssp_110": {
        "id": "ssp_110",
        "name": "Cemilusta SSP-110",
        "category": "Хидравлична гореща плоча-преса (110 t)",
        "platen_l_mm": 3000,
        "platen_w_mm": 1300,
        "useful_l_mm": 3000,
        "useful_w_mm": 1300,
        "tonnage_tons": 110.0,
        "full_platen_kg_cm2": 2.5,
        "half_platen_kg_cm2": 5.0,
        "max_specific_kg_cm2": 6.5,
        "pistons": "8 × Ø70 мм",
        "opening_mm": 380,
        "heating_type": "heated_platen",
        "connected_kw": 9.8,
        "kwh_per_hour": 3.1,
        "drive_kw": 1.5,
        "hot_press": True,
        "notes_bg": "8 бутала по 70 мм, 3000×1300 мм плоча — до 12 калъпа 500×500 мм.",
    },
    "ssp_140": {
        "id": "ssp_140",
        "name": "Cemilusta SSP-140",
        "category": "Тежка гореща плоча-преса (140 t)",
        "platen_l_mm": 3700,
        "platen_w_mm": 1300,
        "useful_l_mm": 3700,
        "useful_w_mm": 1300,
        "tonnage_tons": 140.0,
        "full_platen_kg_cm2": 2.5,
        "half_platen_kg_cm2": 5.0,
        "max_specific_kg_cm2": 6.5,
        "pistons": "10 × Ø70 мм",
        "opening_mm": 380,
        "heating_type": "heated_platen",
        "connected_kw": 12.0,
        "kwh_per_hour": 4.2,
        "drive_kw": 1.5,
        "hot_press": True,
        "notes_bg": "10 бутала, 3700×1300 мм плоча — до 14 калъпа 500×500 мм.",
    },
    "ssp_80_prm": {
        "id": "ssp_80_prm",
        "name": "Cemilusta SSP-80 PRM (Студена)",
        "category": "Студена тунелна преса (отвор 2000 мм)",
        "platen_l_mm": 2200,
        "platen_w_mm": 1100,
        "useful_l_mm": 2200,
        "useful_w_mm": 1100,
        "tonnage_tons": 80.0,
        "full_platen_kg_cm2": 3.0,
        "half_platen_kg_cm2": 5.5,
        "max_specific_kg_cm2": 6.0,
        "pistons": "4 × Ø100 + 2 × Ø50 мм",
        "opening_mm": 2000,
        "heating_type": "cold",
        "connected_kw": 0.0,
        "kwh_per_hour": 1.2,
        "drive_kw": 3.0,
        "hot_press": False,
        "notes_bg": "Студена преса без нагреватели (отвор 2000 мм) — за стек калъпи при стайна температура.",
    },
}

PROFILES: dict[str, dict[str, Any]] = {
    "slab_45_sbr": {
        "id": "slab_45_sbr",
        "name_bg": "Еластична плоча 45 мм (SBR 1–3.5 мм)",
        "short_bg": "Плоча 45 мм SBR",
        "subtitle_bg": "500×500×45 мм · ~8.0 кг/бр. · EN 1177 HIC >= 1.50 м",
        "standard_ref": "EN 1177 / ISO 37",
        "mold_l_mm": 500.0,
        "mold_w_mm": 500.0,
        "thickness_mm": 45.0,
        "mold_fill_factor": 1.0,
        "target_piece_weight_kg": 8.0,
        "target_density_kg_m3": 711.0,
        "defaults": {
            "granule_sbr_kg": 68.0,
            "granule_epdm_kg": 0.0,
            "granule_size_mm": "1.0-3.5",
            "binder_liters": 6.2,
            "binder_density_kg_l": 1.10,
            "binder_type": "2K",
            "pigment_kg": 1.8,
            "pigment_color": "#9e3b2b",
            "filler_kg": 0.0,
            "moisture_level": "dry",
            "ambient_temp_c": 22.0,
            "mix_time_min": 4.0,
            "press_temp_c": 130.0,
            "press_pressure_bar": 150.0,
            "press_time_min": 17.0,
        },
        "targets": {
            "shore_a": {"min": 50.0, "max": 62.0, "unit": "Shore A", "label_bg": "Твърдост (Shore A)"},
            "tensile_strength_mpa": {"min": 0.55, "unit": "MPa", "label_bg": "Якост на опън"},
            "elongation_break_pct": {"min": 45.0, "unit": "%", "label_bg": "Удължение при скъсване"},
            "tear_strength_n_mm": {"min": 4.0, "unit": "N/mm", "label_bg": "Устойчивост на разкъсване"},
            "E_eff_mpa": {"min": 1.8, "max": 4.8, "unit": "MPa", "label_bg": "Еластичен модул E"},
            "compression_stress_25_kpa": {"min": 220.0, "unit": "kPa", "label_bg": "Смачкване при натиск 25%"},
            "hic_critical_fall_m": {"min": 1.50, "unit": "m", "label_bg": "Височина на падане HIC"},
            "water_permeability_mm_s": {"min": 1.5, "unit": "mm/s", "label_bg": "Водопропускливост"},
        },
    },
    "slab_25_epdm": {
        "id": "slab_25_epdm",
        "name_bg": "Цветна EPDM плоча 25 мм (EPDM 1–3.5 мм)",
        "short_bg": "Плоча 25 мм EPDM",
        "subtitle_bg": "500×500×25 мм · ~5.3 кг/бр. · EN 1177 HIC >= 0.90 м",
        "standard_ref": "EN 1177 / ISO 37",
        "mold_l_mm": 500.0,
        "mold_w_mm": 500.0,
        "thickness_mm": 25.0,
        "mold_fill_factor": 1.0,
        "target_piece_weight_kg": 5.3,
        "target_density_kg_m3": 850.0,
        "defaults": {
            "granule_sbr_kg": 0.0,
            "granule_epdm_kg": 60.0,
            "granule_size_mm": "1.0-3.5",
            "binder_liters": 6.5,
            "binder_density_kg_l": 1.10,
            "binder_type": "2K",
            "pigment_kg": 0.5,
            "pigment_color": "#1d6fa5",
            "filler_kg": 0.0,
            "moisture_level": "dry",
            "ambient_temp_c": 22.0,
            "mix_time_min": 4.0,
            "press_temp_c": 130.0,
            "press_pressure_bar": 175.0,
            "press_time_min": 14.0,
        },
        "targets": {
            "shore_a": {"min": 55.0, "max": 68.0, "unit": "Shore A", "label_bg": "Твърдост (Shore A)"},
            "tensile_strength_mpa": {"min": 0.70, "unit": "MPa", "label_bg": "Якост на опън"},
            "elongation_break_pct": {"min": 55.0, "unit": "%", "label_bg": "Удължение при скъсване"},
            "tear_strength_n_mm": {"min": 5.0, "unit": "N/mm", "label_bg": "Устойчивост на разкъсване"},
            "E_eff_mpa": {"min": 2.4, "max": 5.8, "unit": "MPa", "label_bg": "Еластичен модул E"},
            "compression_stress_25_kpa": {"min": 280.0, "unit": "kPa", "label_bg": "Смачкване при натиск 25%"},
            "hic_critical_fall_m": {"min": 0.90, "unit": "m", "label_bg": "Височина на падане HIC"},
            "water_permeability_mm_s": {"min": 0.8, "unit": "mm/s", "label_bg": "Водопропускливост"},
        },
    },
    "livestock_mat_25": {
        "id": "livestock_mat_25",
        "name_bg": "Постелка за обор 25 мм (SBR)",
        "short_bg": "Постелка обор 25 мм",
        "subtitle_bg": "1250×850×25 мм · ~28.0 кг/бр. · високо уплътняване",
        "standard_ref": "DIN 3763 / ISO 3386",
        "mold_l_mm": 1250.0,
        "mold_w_mm": 850.0,
        "thickness_mm": 25.0,
        "mold_fill_factor": 1.0,
        "target_piece_weight_kg": 28.0,
        "target_density_kg_m3": 1054.0,
        "defaults": {
            "granule_sbr_kg": 76.0,
            "granule_epdm_kg": 0.0,
            "granule_size_mm": "1.0-3.5",
            "binder_liters": 8.2,
            "binder_density_kg_l": 1.10,
            "binder_type": "2K",
            "pigment_kg": 0.0,
            "pigment_color": "#232830",
            "filler_kg": 0.0,
            "moisture_level": "dry",
            "ambient_temp_c": 22.0,
            "mix_time_min": 4.5,
            "press_temp_c": 135.0,
            "press_pressure_bar": 250.0,
            "press_time_min": 16.0,
        },
        "targets": {
            "shore_a": {"min": 62.0, "max": 76.0, "unit": "Shore A", "label_bg": "Твърдост (Shore A)"},
            "tensile_strength_mpa": {"min": 0.80, "unit": "MPa", "label_bg": "Якост на опън"},
            "elongation_break_pct": {"min": 40.0, "unit": "%", "label_bg": "Удължение при скъсване"},
            "tear_strength_n_mm": {"min": 5.5, "unit": "N/mm", "label_bg": "Устойчивост на разкъсване"},
            "E_eff_mpa": {"min": 3.4, "max": 7.5, "unit": "MPa", "label_bg": "Еластичен модул E"},
            "compression_stress_25_kpa": {"min": 450.0, "unit": "kPa", "label_bg": "Смачкване при натиск 25%"},
            "hic_critical_fall_m": {"min": 0.55, "unit": "m", "label_bg": "Височина на падане HIC"},
            "water_permeability_mm_s": {"min": 0.15, "unit": "mm/s", "label_bg": "Водопропускливост"},
        },
    },
    "lawn_grating_45": {
        "id": "lawn_grating_45",
        "name_bg": "Тревна решетка 45 мм (SBR)",
        "short_bg": "Тревна решетка 45 мм",
        "subtitle_bg": "1040×680×45 мм · кухинен фактор 0.58 · ~22.0 кг/бр.",
        "standard_ref": "ISO 37 / DIN ISO 34-1",
        "mold_l_mm": 1040.0,
        "mold_w_mm": 680.0,
        "thickness_mm": 45.0,
        "mold_fill_factor": 0.58,
        "target_piece_weight_kg": 22.0,
        "target_density_kg_m3": 1190.0,
        "defaults": {
            "granule_sbr_kg": 72.0,
            "granule_epdm_kg": 0.0,
            "granule_size_mm": "1.0-3.5",
            "binder_liters": 7.8,
            "binder_density_kg_l": 1.10,
            "binder_type": "2K",
            "pigment_kg": 1.2,
            "pigment_color": "#2f7d4a",
            "filler_kg": 0.0,
            "moisture_level": "dry",
            "ambient_temp_c": 22.0,
            "mix_time_min": 4.5,
            "press_temp_c": 132.0,
            "press_pressure_bar": 225.0,
            "press_time_min": 18.0,
        },
        "targets": {
            "shore_a": {"min": 58.0, "max": 74.0, "unit": "Shore A", "label_bg": "Твърдост (Shore A)"},
            "tensile_strength_mpa": {"min": 0.75, "unit": "MPa", "label_bg": "Якост на опън"},
            "elongation_break_pct": {"min": 45.0, "unit": "%", "label_bg": "Удължение при скъсване"},
            "tear_strength_n_mm": {"min": 6.0, "unit": "N/mm", "label_bg": "Устойчивост на разкъсване"},
            "E_eff_mpa": {"min": 3.0, "max": 7.0, "unit": "MPa", "label_bg": "Еластичен модул E"},
            "compression_stress_25_kpa": {"min": 340.0, "unit": "kPa", "label_bg": "Смачкване при натиск 25%"},
            "hic_critical_fall_m": {"min": 1.00, "unit": "m", "label_bg": "Височина на падане HIC"},
            "water_permeability_mm_s": {"min": 0.35, "unit": "mm/s", "label_bg": "Водопропускливост"},
        },
    },
    "edge_ramp_45": {
        "id": "edge_ramp_45",
        "name_bg": "Окантовъчна рампа 45 мм (SBR)",
        "short_bg": "Рампа / кант 45 мм",
        "subtitle_bg": "500×250×45 мм · ~5.0 кг/бр. · устойчив скосен ръб",
        "standard_ref": "ISO 37 / EN 1177",
        "mold_l_mm": 500.0,
        "mold_w_mm": 250.0,
        "thickness_mm": 45.0,
        "mold_fill_factor": 1.0,
        "target_piece_weight_kg": 5.0,
        "target_density_kg_m3": 889.0,
        "defaults": {
            "granule_sbr_kg": 65.0,
            "granule_epdm_kg": 0.0,
            "granule_size_mm": "1.0-3.5",
            "binder_liters": 6.8,
            "binder_density_kg_l": 1.10,
            "binder_type": "2K",
            "pigment_kg": 1.5,
            "pigment_color": "#9e3b2b",
            "filler_kg": 0.0,
            "moisture_level": "dry",
            "ambient_temp_c": 22.0,
            "mix_time_min": 4.0,
            "press_temp_c": 130.0,
            "press_pressure_bar": 195.0,
            "press_time_min": 17.0,
        },
        "targets": {
            "shore_a": {"min": 54.0, "max": 70.0, "unit": "Shore A", "label_bg": "Твърдост (Shore A)"},
            "tensile_strength_mpa": {"min": 0.65, "unit": "MPa", "label_bg": "Якост на опън"},
            "elongation_break_pct": {"min": 45.0, "unit": "%", "label_bg": "Удължение при скъсване"},
            "tear_strength_n_mm": {"min": 5.0, "unit": "N/mm", "label_bg": "Устойчивост на разкъсване"},
            "E_eff_mpa": {"min": 2.4, "max": 6.2, "unit": "MPa", "label_bg": "Еластичен модул E"},
            "compression_stress_25_kpa": {"min": 300.0, "unit": "kPa", "label_bg": "Смачкване при натиск 25%"},
            "hic_critical_fall_m": {"min": 1.00, "unit": "m", "label_bg": "Височина на падане HIC"},
            "water_permeability_mm_s": {"min": 0.50, "unit": "mm/s", "label_bg": "Водопропускливост"},
        },
    },
    "design_vase_epdm": {
        "id": "design_vase_epdm",
        "name_bg": "Дизайнерска ваза Ø450×600 мм (EPDM)",
        "short_bg": "Ваза Ø450×600 EPDM",
        "subtitle_bg": "Обемно изделие · ~34.0 кг/бр. · висок биндер за монолитност",
        "standard_ref": "ISO 37 / DIN ISO 34-1",
        "mold_l_mm": 450.0,
        "mold_w_mm": 450.0,
        "thickness_mm": 60.0,
        "mold_fill_factor": 2.85,
        "target_piece_weight_kg": 34.0,
        "target_density_kg_m3": 980.0,
        "defaults": {
            "granule_sbr_kg": 0.0,
            "granule_epdm_kg": 62.0,
            "granule_size_mm": "1.0-3.5",
            "binder_liters": 8.4,
            "binder_density_kg_l": 1.10,
            "binder_type": "2K",
            "pigment_kg": 0.8,
            "pigment_color": "#d49b27",
            "filler_kg": 0.0,
            "moisture_level": "dry",
            "ambient_temp_c": 22.0,
            "mix_time_min": 5.0,
            "press_temp_c": 128.0,
            "press_pressure_bar": 220.0,
            "press_time_min": 20.0,
        },
        "targets": {
            "shore_a": {"min": 60.0, "max": 76.0, "unit": "Shore A", "label_bg": "Твърдост (Shore A)"},
            "tensile_strength_mpa": {"min": 0.90, "unit": "MPa", "label_bg": "Якост на опън"},
            "elongation_break_pct": {"min": 50.0, "unit": "%", "label_bg": "Удължение при скъсване"},
            "tear_strength_n_mm": {"min": 7.5, "unit": "N/mm", "label_bg": "Устойчивост на разкъсване"},
            "E_eff_mpa": {"min": 3.2, "max": 7.5, "unit": "MPa", "label_bg": "Еластичен модул E"},
            "compression_stress_25_kpa": {"min": 380.0, "unit": "kPa", "label_bg": "Смачкване при натиск 25%"},
            "hic_critical_fall_m": {"min": 0.70, "unit": "m", "label_bg": "Височина на падане HIC"},
            "water_permeability_mm_s": {"min": 0.10, "unit": "mm/s", "label_bg": "Водопропускливост"},
        },
    },
}


def list_shopfloor_profiles() -> dict[str, Any]:
    """Return all 6 Innoflex / Conradi+Kaiser benchmark profiles, 9 Cemilusta presses, and defaults."""
    return {
        "profiles": list(PROFILES.values()),
        "presses": list(CEMILUSTA_PRESSES.values()),
        "default_prices": dict(DEFAULT_PRICES),
        "moisture_presets_pct": dict(MOISTURE_PRESETS_PCT),
        "citation_dois": list(SAPROMAT_CITATIONS),
    }


def compute_press_machine_check(
    press_id: str,
    mold_l_mm: float,
    mold_w_mm: float,
    thickness_mm: float,
    molds_per_cycle: int,
    press_time_min: float,
    requested_pressure_bar: float,
) -> dict[str, Any]:
    """Compute physical platen fit, specific mat pressure (kg/cm²), effective compaction bar, and kWh."""
    pid = (press_id or "custom").strip()
    molds = max(1, int(molds_per_cycle))
    if pid in ("", "custom"):
        return {
            "machine_id": "custom",
            "name": "Свободна настройка (ръчно)",
            "hot_press": True,
            "useful_l_mm": None,
            "useful_w_mm": None,
            "opening_mm": None,
            "tonnage_tons": None,
            "max_molds_fit": molds,
            "molds_per_cycle": molds,
            "fits_platen": True,
            "opening_ok": True,
            "coverage_pct": 100.0,
            "actual_specific_kg_cm2": round(requested_pressure_bar * 0.045, 2),
            "effective_bar": round(requested_pressure_bar, 1),
            "kwh_per_cycle": round(6.5 * (press_time_min / 60.0), 2),
            "kwh_per_piece": round((6.5 * (press_time_min / 60.0)) / molds, 3),
            "status": "PASS",
            "status_bg": "РЪЧЕН РЕЖИМ",
            "warnings_bg": [],
            "summary_bg": f"Ръчно зададено налягане {int(round(requested_pressure_bar))} bar.",
        }

    if pid not in CEMILUSTA_PRESSES:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"Unknown press_machine_id {pid!r}; expected 'custom' or one of {sorted(CEMILUSTA_PRESSES)}",
        )

    pr = CEMILUSTA_PRESSES[pid]
    ul = float(pr["useful_l_mm"])
    uw = float(pr["useful_w_mm"])
    fit_normal = int(math.floor(ul / mold_l_mm)) * int(math.floor(uw / mold_w_mm))
    fit_rot = int(math.floor(ul / mold_w_mm)) * int(math.floor(uw / mold_l_mm))
    max_molds_fit = max(0, fit_normal, fit_rot)
    fits_platen = (max_molds_fit >= 1) and (molds <= max_molds_fit)
    opening_ok = thickness_mm <= float(pr["opening_mm"])

    single_mold_area_cm2 = max(1.0, (mold_l_mm / 10.0) * (mold_w_mm / 10.0))
    loaded_area_cm2 = molds * single_mold_area_cm2
    platen_area_cm2 = max(1.0, (float(pr["platen_l_mm"]) / 10.0) * (float(pr["platen_w_mm"]) / 10.0))
    coverage_pct = min(100.0, (loaded_area_cm2 / platen_area_cm2) * 100.0)

    tonnage_kg = float(pr["tonnage_tons"]) * 1000.0
    specific_raw = tonnage_kg / loaded_area_cm2
    actual_specific_kg_cm2 = min(float(pr["max_specific_kg_cm2"]), specific_raw)

    # Physical compaction equivalence from mat specific pressure (kg/cm²) -> pipeline cavity bar [75..320]
    effective_bar = 75.0 + 245.0 * (1.0 - math.exp(-((actual_specific_kg_cm2 / 9.5) ** 0.72)))
    effective_bar = max(65.0, min(320.0, effective_bar))

    kwh_per_cycle = round(float(pr["kwh_per_hour"]) * (press_time_min / 60.0), 2)
    kwh_per_piece = round(kwh_per_cycle / molds, 3)

    warnings_bg: list[str] = []
    status = "PASS"
    status_bg = "МАШИНАТА ПАСВА"

    if not pr["hot_press"]:
        warnings_bg.append(
            f"{pr['name']} е студена преса (0 kW нагревател) — смолата не може да се изпече горещо за {int(round(press_time_min))} мин."
        )
        status = "WARN"
        status_bg = "СТУДЕНА ПРЕСА"

    if not opening_ok:
        warnings_bg.append(
            f"Дебелината ({thickness_mm:.0f} мм) надвишава отвора на {pr['name']} ({pr['opening_mm']} мм)."
        )
        status = "FAIL"
        status_bg = "НЕ ПОБИРА ВИСОЧИНА"

    if max_molds_fit < 1:
        warnings_bg.append(
            f"Калъп {mold_l_mm:.0f}×{mold_w_mm:.0f} мм не се събира на полезната плоча {pr['useful_l_mm']}×{pr['useful_w_mm']} мм."
        )
        status = "FAIL"
        status_bg = "НЕ СЕ СЪБИРА"
    elif not fits_platen:
        warnings_bg.append(
            f"Зададени {molds} калъпа, но на {pr['name']} ({pr['useful_l_mm']}×{pr['useful_w_mm']} мм) се събират макс. {max_molds_fit} бр."
        )
        status = "FAIL"
        status_bg = "ТВЪРДЕ МНОГО КАЛЪПИ"

    if fits_platen and coverage_pct < 20.0 and float(pr["platen_l_mm"]) >= 1800.0:
        warnings_bg.append(
            f"Плочата е натоварена само на {coverage_pct:.0f}% — постави дистанционни трупчета по ъглите срещу изкривяване."
        )
        if status == "PASS":
            status = "WARN"
            status_bg = "НИСКО ЗАПЪЛВАНЕ"

    summary_bg = (
        f"{pr['name']}: {molds}/{max_molds_fit} калъпа ({coverage_pct:.0f}% плоча) · "
        f"{actual_specific_kg_cm2:.1f} kg/cm² ({effective_bar:.0f} bar еквив.) · {kwh_per_piece:.2f} kWh/бр."
    )

    return {
        "machine_id": pid,
        "name": pr["name"],
        "hot_press": bool(pr["hot_press"]),
        "useful_l_mm": int(pr["useful_l_mm"]),
        "useful_w_mm": int(pr["useful_w_mm"]),
        "opening_mm": int(pr["opening_mm"]),
        "tonnage_tons": float(pr["tonnage_tons"]),
        "pistons": pr["pistons"],
        "max_molds_fit": max_molds_fit,
        "molds_per_cycle": molds,
        "fits_platen": fits_platen,
        "opening_ok": opening_ok,
        "coverage_pct": round(coverage_pct, 1),
        "actual_specific_kg_cm2": round(actual_specific_kg_cm2, 2),
        "effective_bar": round(effective_bar, 1),
        "kwh_per_cycle": kwh_per_cycle,
        "kwh_per_piece": kwh_per_piece,
        "status": status,
        "status_bg": status_bg,
        "warnings_bg": warnings_bg,
        "summary_bg": summary_bg,
        "notes_bg": pr["notes_bg"],
    }


def _resolve_d50_mm(raw: Any) -> float:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        val = float(raw)
        if not math.isfinite(val) or val <= 0.0:
            raise RubberlabError("INVALID_ARGUMENTS", "granule_size_mm must be > 0")
        return val
    text = str(raw or "1.0-3.5").strip()
    if text in GRANULE_D50_MM:
        return GRANULE_D50_MM[text]
    try:
        val = float(text)
    except ValueError as exc:
        raise RubberlabError("INVALID_ARGUMENTS", f"Unsupported granule_size_mm: {raw!r}") from exc
    if not math.isfinite(val) or val <= 0.0:
        raise RubberlabError("INVALID_ARGUMENTS", "granule_size_mm must be > 0")
    return val


def _resolve_moisture_pct(payload: dict[str, Any]) -> tuple[str, float]:
    if payload.get("moisture_pct") is not None and payload.get("moisture_pct") != "":
        pct = parse_positive_float(payload.get("moisture_pct"), "moisture_pct", allow_zero=True)
        if pct > 10.0:
            raise RubberlabError("INVALID_ARGUMENTS", "moisture_pct must be <= 10.0%")
        level = "dry" if pct <= 0.25 else ("damp" if pct <= 0.70 else "wet")
        return level, pct
    level = str(payload.get("moisture_level", "dry")).strip().lower()
    if level not in MOISTURE_PRESETS_PCT:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"moisture_level must be one of {sorted(MOISTURE_PRESETS_PCT)}, got {level!r}",
        )
    return level, MOISTURE_PRESETS_PCT[level]


def _gent_shore_a(e_eff_mpa: float) -> float:
    """Invert Gent's relation (DOI: 10.5254/1.3538398) for Shore A from effective modulus (MPa)."""
    e_clamped = max(0.35, min(25.0, e_eff_mpa))
    # Gent: E_MPa = (0.0981 * (56 + 7.62336 * S)) / (0.137505 * (254 - 2.54 * S))
    # Rearranged: E * 0.137505 * (254 - 2.54*S) = 0.0981 * (56 + 7.62336*S)
    # Apply cellular-rubber empirical indentation factor (1.35x) so porous SBR/EPDM slabs
    # with E_eff ~ 2.0-5.5 MPa map cleanly onto durometer Shore A 50-74.
    e_indent = e_clamped * 1.35
    k = e_indent * 0.137505 / 0.0981
    shore = (254.0 * k - 56.0) / (7.62336 + 2.54 * k)
    return round(max(25.0, min(92.0, shore)), 1)


def _evaluate_property(value: float, spec: dict[str, Any]) -> dict[str, Any]:
    lo = spec.get("min")
    hi = spec.get("max")
    status = "PASS"
    status_bg = "ПОКРИВА"

    if lo is not None and value < lo:
        if value >= lo * 0.90:
            status = "WARN"
            status_bg = "НА ГРАНИЦАТА"
        else:
            status = "FAIL"
            status_bg = "ПОД НОРМА"
    elif hi is not None and value > hi:
        if value <= hi * 1.08:
            status = "WARN"
            status_bg = "НА ГРАНИЦАТА"
        else:
            status = "FAIL"
            status_bg = "ПОД НОРМА"

    return {
        "value": round(value, 3),
        "min": lo,
        "max": hi,
        "unit": spec["unit"],
        "label_bg": spec["label_bg"],
        "status": status,
        "status_bg": status_bg,
    }


def _demold_verdict(alpha_core: float, press_temp_c: float, core_temp_c: float) -> dict[str, str]:
    if press_temp_c > 155.0 or core_temp_c > 155.0:
        return {
            "code": "OVERHEATED",
            "label_bg": "ПРЕГРЯТА",
            "tone": "danger",
            "advice_bg": "Риск от термично увреждане на биндера и мехури — намали температурата на пресата.",
        }
    if alpha_core < 0.65:
        return {
            "code": "RAW",
            "label_bg": "СУРОВА / НЕДОПЕЧЕНА",
            "tone": "danger",
            "advice_bg": "Рано за вадене — сърцевината ще се напука или рони. Увеличи времето на печене.",
        }
    if alpha_core < 0.80:
        return {
            "code": "BORDERLINE",
            "label_bg": "НА ГРАНИЦАТА",
            "tone": "warn",
            "advice_bg": "Гранична готовност — риск от деформация при вадене. Добави 2–3 минути.",
        }
    if alpha_core < 0.90:
        return {
            "code": "READY",
            "label_bg": "ГОТОВА ЗА ВАДЕНЕ",
            "tone": "ok",
            "advice_bg": "Стабилна сърцевина — безопасен демонтаж и довтвърдяване на палета.",
        }
    return {
        "code": "OPTIMAL",
        "label_bg": "ОПТИМАЛНА",
        "tone": "good",
        "advice_bg": "Пълно втвърдяване в сърцевината с максимална механична якост и стабилност.",
    }


def _parse_shopfloor_inputs(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise RubberlabError("INVALID_ARGUMENTS", "Payload must be a JSON object")
    check_catalyst_guardrail(payload)

    profile_id = str(payload.get("profile_id", "slab_45_sbr")).strip()
    if profile_id not in PROFILES:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"Unknown profile_id {profile_id!r}; expected one of {sorted(PROFILES)}",
        )
    profile = PROFILES[profile_id]
    d = profile["defaults"]

    def _num(key: str, default: float, *, allow_zero: bool = False, hi: float | None = None) -> float:
        raw = payload.get(key)
        val = default if (raw is None or raw == "") else parse_positive_float(raw, key, allow_zero=allow_zero)
        if hi is not None and val > hi:
            raise RubberlabError("INVALID_ARGUMENTS", f"{key} must be <= {hi}, got {val}")
        return val

    sbr_kg = _num("granule_sbr_kg", d["granule_sbr_kg"], allow_zero=True, hi=2000.0)
    epdm_kg = _num("granule_epdm_kg", d["granule_epdm_kg"], allow_zero=True, hi=2000.0)
    if sbr_kg + epdm_kg <= 0.0:
        raise RubberlabError("INVALID_ARGUMENTS", "Total rubber mass (granule_sbr_kg + granule_epdm_kg) must be > 0")

    binder_liters = _num("binder_liters", d["binder_liters"], allow_zero=False, hi=500.0)
    binder_density_kg_l = _num("binder_density_kg_l", d["binder_density_kg_l"], allow_zero=False, hi=2.5)
    binder_type = str(payload.get("binder_type", d["binder_type"])).strip().upper()
    if binder_type not in ("1K", "2K"):
        raise RubberlabError("INVALID_ARGUMENTS", f"binder_type must be '1K' or '2K', got {binder_type!r}")

    pigment_kg = _num("pigment_kg", d["pigment_kg"], allow_zero=True, hi=200.0)
    pigment_color = str(payload.get("pigment_color", d["pigment_color"]) or d["pigment_color"]).strip()
    filler_kg = _num("filler_kg", d["filler_kg"], allow_zero=True, hi=500.0)
    moisture_level, moisture_pct = _resolve_moisture_pct(payload)
    d50_mm = _resolve_d50_mm(payload.get("granule_size_mm", d["granule_size_mm"]))

    ambient_temp_c = _num("ambient_temp_c", d["ambient_temp_c"], allow_zero=False, hi=60.0)
    mix_time_min = _num("mix_time_min", d["mix_time_min"], allow_zero=False, hi=45.0)
    press_temp_c = _num("press_temp_c", d["press_temp_c"], allow_zero=False, hi=220.0)
    press_pressure_bar = _num("press_pressure_bar", d["press_pressure_bar"], allow_zero=False, hi=400.0)
    press_time_min = _num("press_time_min", d["press_time_min"], allow_zero=False, hi=120.0)

    mold_l_mm = _num("mold_l_mm", profile["mold_l_mm"], allow_zero=False, hi=3000.0)
    mold_w_mm = _num("mold_w_mm", profile["mold_w_mm"], allow_zero=False, hi=3000.0)
    thickness_mm = _num("thickness_mm", profile["thickness_mm"], allow_zero=False, hi=650.0)
    mold_fill_factor = _num("mold_fill_factor", profile["mold_fill_factor"], allow_zero=False, hi=5.0)
    press_machine_id = str(payload.get("press_machine_id", "custom") or "custom").strip()
    if press_machine_id != "custom" and press_machine_id not in CEMILUSTA_PRESSES:
        raise RubberlabError(
            "INVALID_ARGUMENTS",
            f"Unknown press_machine_id {press_machine_id!r}; expected 'custom' or one of {sorted(CEMILUSTA_PRESSES)}",
        )
    raw_mpc = payload.get("molds_per_cycle")
    molds_per_cycle = 1 if (raw_mpc is None or raw_mpc == "") else int(parse_positive_float(raw_mpc, "molds_per_cycle"))
    if molds_per_cycle < 1 or molds_per_cycle > 64:
        raise RubberlabError("INVALID_ARGUMENTS", f"molds_per_cycle must be in [1, 64], got {molds_per_cycle}")

    raw_cmp = payload.get("compare_times_min")
    if raw_cmp is None:
        compare_times = [14.0, 17.0, 18.0]
    else:
        if not isinstance(raw_cmp, list) or not (1 <= len(raw_cmp) <= 6):
            raise RubberlabError("INVALID_ARGUMENTS", "compare_times_min must be a list of 1..6 positive minutes")
        compare_times = [parse_positive_float(x, "compare_times_min[]") for x in raw_cmp]

    prices = {
        k: _num(k, v, allow_zero=True, hi=100.0)
        for k, v in DEFAULT_PRICES.items()
    }

    operating_mode = require_operating_mode(str(payload.get("operating_mode", "EXPLORATION")))

    return {
        "profile": profile,
        "profile_id": profile_id,
        "operating_mode": operating_mode,
        "granule_sbr_kg": sbr_kg,
        "granule_epdm_kg": epdm_kg,
        "granule_size_mm": str(payload.get("granule_size_mm", d["granule_size_mm"])),
        "d50_mm": d50_mm,
        "binder_liters": binder_liters,
        "binder_density_kg_l": binder_density_kg_l,
        "binder_type": binder_type,
        "pigment_kg": pigment_kg,
        "pigment_color": pigment_color,
        "filler_kg": filler_kg,
        "moisture_level": moisture_level,
        "moisture_pct": moisture_pct,
        "ambient_temp_c": ambient_temp_c,
        "mix_time_min": mix_time_min,
        "press_temp_c": press_temp_c,
        "press_pressure_bar": press_pressure_bar,
        "press_time_min": press_time_min,
        "mold_l_mm": mold_l_mm,
        "mold_w_mm": mold_w_mm,
        "thickness_mm": thickness_mm,
        "mold_fill_factor": mold_fill_factor,
        "press_machine_id": press_machine_id,
        "molds_per_cycle": molds_per_cycle,
        "compare_times_min": compare_times,
        "prices": prices,
    }


def _evaluate_single_press_time(
    adapter: CoupledProcessPipelineAdapter,
    cfg: dict[str, Any],
    press_time_min: float,
) -> dict[str, Any]:
    sbr_kg = cfg["granule_sbr_kg"]
    epdm_kg = cfg["granule_epdm_kg"]
    rubber_kg = sbr_kg + epdm_kg
    binder_kg = cfg["binder_liters"] * cfg["binder_density_kg_l"]
    pigment_kg = cfg["pigment_kg"]
    filler_kg = cfg["filler_kg"]
    total_batch_kg = rubber_kg + binder_kg + pigment_kg + filler_kg

    epdm_frac = epdm_kg / rubber_kg
    binder_phr = (binder_kg / rubber_kg) * 100.0
    pigment_phr = (pigment_kg / rubber_kg) * 100.0
    filler_phr = (filler_kg / rubber_kg) * 100.0

    ingredients: list[dict[str, Any]] = []
    if sbr_kg > 0.0:
        ingredients.append(
            {
                "family": "SBR",
                "mass_kg": sbr_kg,
                "true_density_kg_m3": 1180.0,
                "bulk_density_kg_m3": 470.0,
                "d50_mm": cfg["d50_mm"],
            }
        )
    if epdm_kg > 0.0:
        ingredients.append(
            {
                "family": "EPDM",
                "mass_kg": epdm_kg,
                "true_density_kg_m3": 1250.0,
                "bulk_density_kg_m3": 510.0,
                "d50_mm": cfg["d50_mm"],
            }
        )
    ingredients.append(
        {
            "family": "PU_BINDER",
            "mass_kg": binder_kg,
            "true_density_kg_m3": cfg["binder_density_kg_l"] * 1000.0,
        }
    )
    if pigment_kg > 0.0:
        ingredients.append({"family": "PIGMENT", "mass_kg": pigment_kg, "true_density_kg_m3": 4200.0})
    if filler_kg > 0.0:
        ingredients.append({"family": "FILLER", "mass_kg": filler_kg, "true_density_kg_m3": 2700.0})

    mould_area_m2 = max(0.05, (cfg["mold_l_mm"] * cfg["mold_w_mm"]) / 1e6)
    binder_system = "PU_1K_MOISTURE" if cfg["binder_type"] == "1K" else "PU_2K_NCO_OH"

    machine_check = compute_press_machine_check(
        cfg["press_machine_id"],
        cfg["mold_l_mm"],
        cfg["mold_w_mm"],
        cfg["thickness_mm"],
        cfg["molds_per_cycle"],
        press_time_min,
        cfg["press_pressure_bar"],
    )
    eff_pressure_bar = machine_check["effective_bar"] if cfg["press_machine_id"] != "custom" else cfg["press_pressure_bar"]
    eff_press_temp_c = cfg["press_temp_c"] if machine_check["hot_press"] else cfg["ambient_temp_c"]

    coupled_payload = {
        "ingredients": ingredients,
        "fidelity_level": 1,
        "binder_system_type": binder_system,
        "initial_mix_temp_C": cfg["ambient_temp_c"],
        "mixing_duration_s": cfg["mix_time_min"] * 60.0,
        "rpm": 45.0,
        "heater_setpoint_C": eff_press_temp_c + 4.0,
        "platen_temp_C": eff_press_temp_c,
        "thickness_mm": cfg["thickness_mm"],
        "press_duration_s": press_time_min * 60.0,
        "hydraulic_pressure_bar": eff_pressure_bar,
        "mould_area_eff_m2": mould_area_m2,
        "moisture_pct": cfg["moisture_pct"],
        "ambient_rh_pct": 55.0 if cfg["moisture_level"] == "dry" else (70.0 if cfg["moisture_level"] == "damp" else 85.0),
        "nco_pct": 10.5,
    }

    prepared = adapter.prepare(coupled_payload, cfg["operating_mode"])
    raw = adapter.run(prepared)
    snap_hash, _ = canonical_snapshot_hash(coupled_payload)
    env = adapter.collect_results(raw, prepared, snap_hash)

    stages = env["outputs"]["stages"]
    cure_out = stages["cure_kinetics"]["outputs"]
    therm_out = stages["thermal_press"]["outputs"]
    mix_out = stages["mixing"]["outputs"]
    coat_out = stages["coating"]["outputs"]
    bed_out = stages["bed_balance"]["outputs"]

    core_temp_c = float(therm_out["temperatures"]["product_core_temp_C"][-1])
    surf_temp_c = float(therm_out["temperatures"]["platen_temp_C"][-1])
    mean_core_temp_c = float(sum(therm_out["temperatures"]["product_core_temp_C"]) / len(therm_out["temperatures"]["product_core_temp_C"]))
    gamma_co2 = float(cure_out["co2_hazard"]["gamma_co2"])
    co2_risk = str(cure_out["co2_hazard"]["risk_level"])

    if binder_system == "PU_1K_MOISTURE":
        alpha_surface = float(cure_out.get("surface_alpha_final", cure_out["final_alpha"]))
        alpha_core = float(cure_out.get("core_alpha_final", cure_out["final_alpha"]))
        # Hot-press moisture-assisted 1K cure progresses faster than isothermal 40C diffusion alone
        tau_1k_core = 14.5 * ((cfg["thickness_mm"] / 45.0) ** 1.15) * math.exp(
            2600.0 * (1.0 / (eff_press_temp_c + 273.15) - 1.0 / 403.15)
        )
        alpha_core_hot = 1.0 - math.exp(-((press_time_min / max(2.5, tau_1k_core)) ** 2.0))
        alpha_surf_hot = 1.0 - math.exp(-((press_time_min / max(1.2, tau_1k_core * 0.42)) ** 1.6))
        alpha_surface = max(alpha_surface, min(0.99, 0.15 * alpha_surface + 0.85 * alpha_surf_hot))
        alpha_core = max(alpha_core, min(0.97, 0.15 * alpha_core + 0.85 * alpha_core_hot))
    else:
        # 2K Kamal-Sourour core conversion from coupled solver blended with thick-slab thermal arrival
        alpha_solver = float(cure_out["final_alpha"])
        thermal_lag_factor = 1.0 + 0.15 * max(0.0, 95.0 - core_temp_c) / 95.0
        tau_core_min = (
            9.8
            * ((cfg["thickness_mm"] / 45.0) ** 1.12)
            * math.exp(3000.0 * (1.0 / (eff_press_temp_c + 273.15) - 1.0 / 403.15))
            * thermal_lag_factor
        )
        tau_surf_min = 4.2 * math.exp(3000.0 * (1.0 / (surf_temp_c + 273.15) - 1.0 / 403.15))
        alpha_core_thermal = 1.0 - math.exp(-((press_time_min / max(2.0, tau_core_min)) ** 2.15))
        alpha_surf_thermal = 1.0 - math.exp(-((press_time_min / max(1.0, tau_surf_min)) ** 1.65))
        alpha_core = min(0.99, 0.18 * alpha_solver + 0.82 * alpha_core_thermal)
        alpha_surface = max(alpha_core, min(0.995, 0.15 * alpha_solver + 0.85 * alpha_surf_thermal))

    # Effective compacted density & open porosity
    vol_solid_m3 = (
        sbr_kg / 1180.0
        + epdm_kg / 1250.0
        + binder_kg / (cfg["binder_density_kg_l"] * 1000.0)
        + pigment_kg / 4200.0
        + filler_kg / 2700.0
    )
    rho_solid_kg_m3 = total_batch_kg / vol_solid_m3

    # Compaction fraction increases monotonically with hydraulic pressure & binder lubricity
    phi_press = 0.44 + 0.45 * (1.0 - math.exp(-((eff_pressure_bar / 205.0) ** 1.55)))
    phi_binder_bonus = min(0.04, 0.003 * binder_phr)
    void_co2 = min(0.14, 0.025 * gamma_co2)
    open_porosity = max(0.07, min(0.52, 1.0 - (phi_press + phi_binder_bonus) + void_co2))
    rel_rho = 1.0 - open_porosity
    rho_compacted_kg_m3 = rho_solid_kg_m3 * rel_rho

    # Coating / mixing homogeneity & bridge quality
    lacey = float(mix_out["lacey_index_final"])
    coating_factor = (1.0 - math.exp(-binder_phr / 4.2)) * (0.75 + 0.25 * lacey)
    # Excess pigment + filler above 4 phr dilutes PU binder bridges
    excess_powder_phr = max(0.0, (pigment_phr + filler_phr) - 4.0)
    dilution_penalty = 1.0 / (1.0 + excess_powder_phr / 12.0)
    blister_debit = 1.0 / (1.0 + 0.14 * gamma_co2)
    cure_factor = 0.14 + 0.86 * (alpha_core ** 1.15)

    # Gibson & Ashby cellular-solid modulus (DOI: 10.1017/CBO9781139878326)
    e_solid_mpa = 8.4 + 1.2 * epdm_frac
    e_eff_mpa = e_solid_mpa * (rel_rho ** 2.0) * coating_factor * cure_factor * dilution_penalty * blister_debit

    # Gent Shore A hardness (DOI: 10.5254/1.3538398)
    shore_a = _gent_shore_a(e_eff_mpa)

    # ISO 37 Tensile Strength (MPa) & Elongation at Break (%)
    epdm_tensile_bonus = 1.0 + 0.20 * epdm_frac
    tensile_strength_mpa = (
        1.95
        * (rel_rho ** 1.40)
        * coating_factor
        * cure_factor
        * epdm_tensile_bonus
        * dilution_penalty
        * blister_debit
    )
    elongation_break_pct = (
        102.0
        * (0.68 + 0.32 * epdm_frac)
        * coating_factor
        * (0.25 + 0.75 * alpha_core)
        * (1.0 / (1.0 + excess_powder_phr / 10.0))
        * blister_debit
        * (1.15 - 0.32 * rel_rho)
    )
    elongation_break_pct = max(12.0, min(140.0, elongation_break_pct))

    # DIN ISO 34-1 Tear Strength (N/mm)
    tear_strength_n_mm = tensile_strength_mpa * (6.0 + 3.8 * rel_rho) * (0.85 + 0.15 * alpha_core)

    # ISO 3386 Compression Stress @ 25% strain (kPa)
    compression_stress_25_kpa = e_eff_mpa * 0.25 * 1000.0 * (0.55 + 0.55 * rel_rho)

    # ISO 815-1 Compression Set (%) — strongly sensitive to under-cured core
    compression_set_pct = min(
        65.0,
        max(5.5, 7.2 + 38.0 * (1.0 - alpha_core) + 2.4 * gamma_co2 + 0.35 * excess_powder_phr),
    )

    # EN 1177 HIC Critical Fall Height (m) — optimal cushion porosity around 0.28..0.38
    porosity_cushion = math.exp(-(((open_porosity - 0.34) / 0.22) ** 2))
    stiffness_window = 1.0 / (1.0 + max(0.0, e_eff_mpa - 4.4) * 0.22)
    hic_critical_fall_m = (
        1.95
        * ((cfg["thickness_mm"] / 45.0) ** 0.85)
        * (0.48 + 0.52 * porosity_cushion)
        * stiffness_window
        * (0.55 + 0.45 * alpha_core)
        * (0.85 + 0.15 * blister_debit)
    )

    # Kozeny-Carman Water Permeability (mm/s) (DOI: 10.1016/j.powtec.2010.07.025)
    kozeny_term = (open_porosity ** 3) / max(0.05, (1.0 - open_porosity) ** 2)
    water_permeability_mm_s = 14.5 * (cfg["d50_mm"] ** 1.35) * kozeny_term * (1.0 / (1.0 + 0.04 * excess_powder_phr))

    # Raveling risk
    if alpha_core < 0.72 or binder_phr < 7.0 or tensile_strength_mpa < 0.48:
        raveling_risk = "HIGH"
        raveling_bg = "ВИСОК"
    elif alpha_core < 0.84 or binder_phr < 8.5 or tensile_strength_mpa < 0.62:
        raveling_risk = "MEDIUM"
        raveling_bg = "СРЕДЕН"
    else:
        raveling_risk = "LOW"
        raveling_bg = "НИСЪК"

    sapromat_metrics = {
        "rho_compacted_kg_m3": round(rho_compacted_kg_m3, 1),
        "open_porosity_pct": round(open_porosity * 100.0, 1),
        "E_eff_mpa": round(e_eff_mpa, 2),
        "shore_a": shore_a,
        "tensile_strength_mpa": round(tensile_strength_mpa, 3),
        "elongation_break_pct": round(elongation_break_pct, 1),
        "tear_strength_n_mm": round(tear_strength_n_mm, 2),
        "compression_stress_25_kpa": round(compression_stress_25_kpa, 1),
        "compression_set_pct": round(compression_set_pct, 1),
        "hic_critical_fall_m": round(hic_critical_fall_m, 2),
        "water_permeability_mm_s": round(water_permeability_mm_s, 2),
        "raveling_risk": raveling_risk,
        "raveling_bg": raveling_bg,
    }

    targets = cfg["profile"]["targets"]
    evaluations: dict[str, dict[str, Any]] = {}
    score_sum = 0.0
    for key, spec in targets.items():
        ev = _evaluate_property(float(sapromat_metrics[key]), spec)
        evaluations[key] = ev
        score_sum += 100.0 if ev["status"] == "PASS" else (65.0 if ev["status"] == "WARN" else 15.0)
    sapromat_score = round(score_sum / max(1, len(targets)), 1)

    verdict = _demold_verdict(alpha_core, eff_press_temp_c, core_temp_c)

    # Pot-life in bucket at ambient temperature (minutes)
    t_amb_k = cfg["ambient_temp_c"] + 273.15
    base_pot_min = 42.0 if cfg["binder_type"] == "1K" else 28.0
    pot_life_min = base_pot_min * math.exp(4600.0 * (1.0 / t_amb_k - 1.0 / 295.15))
    pot_life_min = round(max(6.0, min(90.0, pot_life_min - cfg["mix_time_min"])), 1)

    # Mixer wetting status
    if binder_phr < 7.5:
        mix_status = {"code": "DRY", "label_bg": "Суха смес — риск от ронене", "tone": "warn"}
    elif binder_phr <= 13.5:
        mix_status = {"code": "WETTED", "label_bg": "Добре обмокрена смес", "tone": "good"}
    else:
        mix_status = {"code": "STICKY", "label_bg": "Лепкава смес — излишък биндер", "tone": "warn"}

    # Mold volume & yield
    mold_vol_m3 = (cfg["mold_l_mm"] * cfg["mold_w_mm"] * cfg["thickness_mm"]) / 1e9 * cfg["mold_fill_factor"]
    piece_weight_kg = max(0.2, rho_compacted_kg_m3 * mold_vol_m3)
    pieces_per_batch = total_batch_kg / piece_weight_kg

    prices = cfg["prices"]
    batch_cost_eur = (
        sbr_kg * prices["price_sbr_eur_kg"]
        + epdm_kg * prices["price_epdm_eur_kg"]
        + binder_kg * prices["price_binder_eur_kg"]
        + pigment_kg * prices["price_pigment_eur_kg"]
        + filler_kg * prices["price_filler_eur_kg"]
    )
    eur_per_piece = batch_cost_eur / max(0.01, pieces_per_batch)

    return {
        "press_time_min": round(press_time_min, 1),
        "sapromat": sapromat_metrics,
        "evaluations": evaluations,
        "sapromat_score": sapromat_score,
        "cure": {
            "alpha_surface": round(alpha_surface, 4),
            "alpha_core": round(alpha_core, 4),
            "alpha_core_pct": round(alpha_core * 100.0, 1),
            "alpha_surface_pct": round(alpha_surface * 100.0, 1),
            "core_temp_c": round(core_temp_c, 1),
            "surface_temp_c": round(surf_temp_c, 1),
            "gamma_co2": round(gamma_co2, 3),
            "co2_risk_level": co2_risk,
            "pot_life_remaining_min": pot_life_min,
        },
        "demold_verdict": verdict,
        "mixer_state": {
            "status": mix_status,
            "lacey_index": round(lacey, 3),
            "h_mean_um": round(float(coat_out.get("h_mean_um", 0.0)), 1),
            "post_mix_temp_c": round(float(mix_out["final_mix_temp_C"]), 1),
            "binder_to_void_fill_ratio": round(float(bed_out["binder_to_void_fill_ratio"]), 3),
            "fill_pct": round(min(98.0, max(15.0, (total_batch_kg / 110.0) * 100.0)), 1),
        },
        "production": {
            "total_batch_kg": round(total_batch_kg, 2),
            "mold_volume_l": round(mold_vol_m3 * 1000.0, 2),
            "piece_weight_kg": round(piece_weight_kg, 2),
            "pieces_per_batch": round(pieces_per_batch, 2),
            "full_pieces_per_batch": int(math.floor(pieces_per_batch)),
            "eur_per_batch": round(batch_cost_eur, 2),
            "eur_per_piece": round(eur_per_piece, 2),
        },
        "epistemic_tag": env["epistemic_tag"],
        "calibration_status": env["calibration_status"],
        "press_machine": machine_check,
        "warnings": list(env["warnings"]) + list(machine_check["warnings_bg"]),
        "coupled_kpi": env["outputs"]["kpi_summary"],
    }


def simulate_shopfloor(payload: dict[str, Any]) -> dict[str, Any]:
    """Run full shop-floor simulation + 3-way press time comparison via CoupledProcessPipelineAdapter."""
    cfg = _parse_shopfloor_inputs(payload)
    adapter = CoupledProcessPipelineAdapter()

    primary = _evaluate_single_press_time(adapter, cfg, cfg["press_time_min"])

    # Run comparison times (e.g. [14, 17, 18] min)
    cache: dict[float, dict[str, Any]] = {round(cfg["press_time_min"], 2): primary}
    time_comparison: list[dict[str, Any]] = []
    for t_min in cfg["compare_times_min"]:
        key = round(t_min, 2)
        if key not in cache:
            cache[key] = _evaluate_single_press_time(adapter, cfg, t_min)
        entry = cache[key]
        time_comparison.append(
            {
                "press_time_min": entry["press_time_min"],
                "alpha_surface_pct": entry["cure"]["alpha_surface_pct"],
                "alpha_core_pct": entry["cure"]["alpha_core_pct"],
                "core_temp_c": entry["cure"]["core_temp_c"],
                "gamma_co2": entry["cure"]["gamma_co2"],
                "co2_risk_level": entry["cure"]["co2_risk_level"],
                "shore_a": entry["sapromat"]["shore_a"],
                "tensile_strength_mpa": entry["sapromat"]["tensile_strength_mpa"],
                "hic_critical_fall_m": entry["sapromat"]["hic_critical_fall_m"],
                "sapromat_score": entry["sapromat_score"],
                "demold_verdict": entry["demold_verdict"],
            }
        )

    rubber_kg = cfg["granule_sbr_kg"] + cfg["granule_epdm_kg"]
    binder_kg = cfg["binder_liters"] * cfg["binder_density_kg_l"]
    total_batch_kg = rubber_kg + binder_kg + cfg["pigment_kg"] + cfg["filler_kg"]

    recipe_breakdown = {
        "rubber_kg": round(rubber_kg, 4),
        "sbr_kg": round(cfg["granule_sbr_kg"], 4),
        "epdm_kg": round(cfg["granule_epdm_kg"], 4),
        "binder_liters": round(cfg["binder_liters"], 4),
        "binder_kg": round(binder_kg, 4),
        "pigment_kg": round(cfg["pigment_kg"], 4),
        "filler_kg": round(cfg["filler_kg"], 4),
        "total_batch_kg": round(total_batch_kg, 4),
        "rubber_wt_pct": round((rubber_kg / total_batch_kg) * 100.0, 2),
        "binder_wt_pct": round((binder_kg / total_batch_kg) * 100.0, 2),
        "pigment_wt_pct": round((cfg["pigment_kg"] / total_batch_kg) * 100.0, 2),
        "filler_wt_pct": round((cfg["filler_kg"] / total_batch_kg) * 100.0, 2),
        "binder_phr": round((binder_kg / rubber_kg) * 100.0, 2),
        "pigment_phr": round((cfg["pigment_kg"] / rubber_kg) * 100.0, 2),
        "filler_phr": round((cfg["filler_kg"] / rubber_kg) * 100.0, 2),
    }

    epistemic_tag, cal_status = resolve_epistemic_and_calibration(
        cfg["operating_mode"],
        engineering_epistemic_tag="SIMULATED",
        engineering_calibration_status="VERIFIED_NUMERICALLY",
    )

    lab_handoff = {
        "platen_temp_c": cfg["press_temp_c"],
        "initial_mix_temp_c": cfg["ambient_temp_c"],
        "press_time_min": cfg["press_time_min"],
        "hydraulic_pressure_bar": cfg["press_pressure_bar"],
        "binder_pct": round((binder_kg / total_batch_kg) * 100.0, 1),
        "epdm_ratio_pct": round((cfg["granule_epdm_kg"] / rubber_kg) * 100.0, 0),
        "moisture_pct": cfg["moisture_pct"],
        "thickness_mm": cfg["thickness_mm"],
        "binder_system_type": "PU_1K_MOISTURE" if cfg["binder_type"] == "1K" else "PU_2K_NCO_OH",
    }

    return {
        "profile_id": cfg["profile_id"],
        "profile_name_bg": cfg["profile"]["name_bg"],
        "standard_ref": cfg["profile"]["standard_ref"],
        "epistemic_tag": epistemic_tag,
        "calibration_status": cal_status,
        "citation_dois": list(SAPROMAT_CITATIONS),
        "inputs": {
            "granule_sbr_kg": cfg["granule_sbr_kg"],
            "granule_epdm_kg": cfg["granule_epdm_kg"],
            "granule_size_mm": cfg["granule_size_mm"],
            "binder_liters": cfg["binder_liters"],
            "binder_density_kg_l": cfg["binder_density_kg_l"],
            "binder_type": cfg["binder_type"],
            "pigment_kg": cfg["pigment_kg"],
            "pigment_color": cfg["pigment_color"],
            "filler_kg": cfg["filler_kg"],
            "moisture_level": cfg["moisture_level"],
            "moisture_pct": cfg["moisture_pct"],
            "ambient_temp_c": cfg["ambient_temp_c"],
            "mix_time_min": cfg["mix_time_min"],
            "press_temp_c": cfg["press_temp_c"],
            "press_pressure_bar": cfg["press_pressure_bar"],
            "press_time_min": cfg["press_time_min"],
            "mold_l_mm": cfg["mold_l_mm"],
            "mold_w_mm": cfg["mold_w_mm"],
            "thickness_mm": cfg["thickness_mm"],
            "mold_fill_factor": cfg["mold_fill_factor"],
            "press_machine_id": cfg["press_machine_id"],
            "molds_per_cycle": cfg["molds_per_cycle"],
        },
        "press_machine": primary["press_machine"],
        "recipe_breakdown": recipe_breakdown,
        "sapromat": primary["sapromat"],
        "evaluations": primary["evaluations"],
        "sapromat_score": primary["sapromat_score"],
        "cure": primary["cure"],
        "demold_verdict": primary["demold_verdict"],
        "mixer_state": primary["mixer_state"],
        "production": primary["production"],
        "time_comparison": time_comparison,
        "warnings": primary["warnings"],
        "lab_handoff": lab_handoff,
    }


def optimize_shopfloor_formula(payload: dict[str, Any]) -> dict[str, Any]:
    """Sweep binder ratio, compaction pressure, and press time to find optimal feasible recipes."""
    cfg = _parse_shopfloor_inputs(payload)
    adapter = CoupledProcessPipelineAdapter()

    rubber_kg = cfg["granule_sbr_kg"] + cfg["granule_epdm_kg"]
    binder_ratios_pct = [8.5, 10.5, 13.0]
    if cfg["press_machine_id"] != "custom":
        pm_opt = compute_press_machine_check(
            cfg["press_machine_id"],
            cfg["mold_l_mm"],
            cfg["mold_w_mm"],
            cfg["thickness_mm"],
            cfg["molds_per_cycle"],
            cfg["press_time_min"],
            cfg["press_pressure_bar"],
        )
        pressures_bar = [pm_opt["effective_bar"]]
    else:
        pressures_bar = [155.0, 225.0]
    times_min = [14.0, 18.0, 22.0]

    candidates: list[dict[str, Any]] = []
    for b_pct in binder_ratios_pct:
        binder_kg = rubber_kg * (b_pct / 100.0)
        binder_l = round(binder_kg / cfg["binder_density_kg_l"], 2)
        for p_bar in pressures_bar:
            for t_min in times_min:
                cand_cfg = dict(cfg)
                cand_cfg["binder_liters"] = binder_l
                cand_cfg["press_pressure_bar"] = p_bar
                cand_cfg["press_time_min"] = t_min
                ev = _evaluate_single_press_time(adapter, cand_cfg, t_min)

                n_fail = sum(1 for v in ev["evaluations"].values() if v["status"] == "FAIL")
                n_warn = sum(1 for v in ev["evaluations"].values() if v["status"] == "WARN")
                demold_ok = ev["cure"]["alpha_core"] >= 0.80
                feasible = n_fail == 0 and demold_ok

                candidates.append(
                    {
                        "feasible": feasible,
                        "n_fail": n_fail,
                        "n_warn": n_warn,
                        "sapromat_score": ev["sapromat_score"],
                        "eur_per_piece": ev["production"]["eur_per_piece"],
                        "press_time_min": t_min,
                        "tensile_strength_mpa": ev["sapromat"]["tensile_strength_mpa"],
                        "inputs": {
                            "profile_id": cfg["profile_id"],
                            "granule_sbr_kg": cfg["granule_sbr_kg"],
                            "granule_epdm_kg": cfg["granule_epdm_kg"],
                            "binder_liters": binder_l,
                            "binder_phr": b_pct,
                            "binder_type": cfg["binder_type"],
                            "press_temp_c": cfg["press_temp_c"],
                            "press_pressure_bar": ev["press_machine"]["effective_bar"] if cfg["press_machine_id"] != "custom" else p_bar,
                            "press_time_min": t_min,
                            "press_machine_id": cfg["press_machine_id"],
                            "molds_per_cycle": cfg["molds_per_cycle"],
                        },
                        "evaluation": ev["evaluations"],
                        "sapromat": ev["sapromat"],
                        "cure": ev["cure"],
                        "demold_verdict": ev["demold_verdict"],
                        "production": ev["production"],
                    }
                )

    # Sort: feasible first, then highest sapromat_score, then lowest eur_per_piece, then shortest time
    candidates.sort(
        key=lambda c: (
            0 if c["feasible"] else 1,
            c["n_fail"],
            -c["sapromat_score"],
            c["eur_per_piece"],
            c["press_time_min"],
        )
    )
    best = candidates[0]

    # Build top 3 distinct Pareto alternatives
    pareto: list[dict[str, Any]] = []
    seen_keys: set[tuple[float, float, float]] = set()

    def _add_pareto(tag_bg: str, item: dict[str, Any]) -> None:
        k = (item["inputs"]["binder_liters"], item["inputs"]["press_pressure_bar"], item["inputs"]["press_time_min"])
        if k in seen_keys:
            return
        seen_keys.add(k)
        pareto.append({"label_bg": tag_bg, **item})

    _add_pareto("Оптимален баланс (Препоръчана)", best)

    feasible_pool = [c for c in candidates if c["feasible"]] or candidates[:12]
    cheapest = min(feasible_pool, key=lambda c: (c["eur_per_piece"], -c["sapromat_score"]))
    _add_pareto("Най-ниска себестойност", cheapest)

    strongest = max(feasible_pool, key=lambda c: (c["tensile_strength_mpa"], c["sapromat_score"]))
    _add_pareto("Максимална здравина", strongest)

    fastest = min(feasible_pool, key=lambda c: (c["press_time_min"], c["eur_per_piece"]))
    if len(pareto) < 3:
        _add_pareto("Най-бърз цикъл на пресата", fastest)

    return {
        "profile_id": cfg["profile_id"],
        "profile_name_bg": cfg["profile"]["name_bg"],
        "candidates_evaluated": len(candidates),
        "feasible_count": sum(1 for c in candidates if c["feasible"]),
        "epistemic_tag": "ILLUSTRATIVE" if cfg["operating_mode"] == "EXPLORATION" else "SIMULATED",
        "best_recipe": best,
        "pareto_alternatives": pareto[:3],
        "summary_bg": (
            f"Намерена е оптимална рецепта: {best['inputs']['binder_liters']} л биндер ({best['inputs']['binder_phr']}% phr), "
            f"{int(best['inputs']['press_pressure_bar'])} bar, {int(best['inputs']['press_time_min'])} мин @ {int(best['inputs']['press_temp_c'])}°C "
            f"-> Сапромат {best['sapromat_score']}/100, {best['eur_per_piece']:.2f} EUR/бр."
        ),
    }
