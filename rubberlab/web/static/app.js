/* RUBBERLAB — Standalone Bulgarian-First 3D Digital Twin & Formulation Workbench (Slice 4) */
import { RubberlabTwin3D } from "./js/twin3d.js";
import {
  renderCurePotLifeChart,
  renderThermalHistoryChart,
  renderCoatingCo2Panel,
} from "./js/charts.js";
import { ScienceDrawer } from "./js/science_drawer.js";
import { ModeBannerController } from "./js/mode_banner.js";
import { LabCalibrationPanel } from "./js/lab_panel.js";
import { ShopfloorWorkbench } from "./js/shopfloor.js";
import { CorkPanel } from "./js/cork_panel.js";

const PRESETS = {
  epdm_40mm_1k: {
    nameBg: "EPDM 40mm 1K детска плоча",
    nameEn: "EPDM 40mm 1K Playground Tile",
    binderType: "PU_1K_MOISTURE",
    platenTemp: 60,
    mixTemp: 22,
    pressTime: 18,
    hydPressure: 120,
    puPct: 10.0,
    epdmShare: 100,
    viscosity: 1800,
    moisture: 0.35,
    thickness: 40,
    rpm: 55,
  },
  sbr_20mm_2k: {
    nameBg: "SBR 20mm 2K горещо пресоване",
    nameEn: "SBR 20mm 2K Hot Pressing",
    binderType: "PU_2K_NCO_OH",
    platenTemp: 125,
    mixTemp: 24,
    pressTime: 10,
    hydPressure: 150,
    puPct: 8.5,
    epdmShare: 0,
    viscosity: 1400,
    moisture: 0.20,
    thickness: 20,
    rpm: 65,
  },
  wet_granule_co2: {
    nameBg: "Влажен гранулат 1.2% H2O — тест за CO2 мехури",
    nameEn: "Wet Granule 1.2% H2O — CO2 Blister Test",
    binderType: "PU_2K_NCO_OH",
    platenTemp: 110,
    mixTemp: 25,
    pressTime: 12,
    hydPressure: 130,
    puPct: 10.0,
    epdmShare: 50,
    viscosity: 1600,
    moisture: 1.20,
    thickness: 30,
    rpm: 60,
  },
  cold_hall_viscous: {
    nameBg: "Студена зала 12°C / висок вискозитет",
    nameEn: "Cold Hall 12°C / High Viscosity",
    binderType: "PU_1K_MOISTURE",
    platenTemp: 45,
    mixTemp: 12,
    pressTime: 22,
    hydPressure: 110,
    puPct: 9.0,
    epdmShare: 70,
    viscosity: 4200,
    moisture: 0.25,
    thickness: 40,
    rpm: 45,
  },
};

let activePresetKey = "epdm_40mm_1k";
let baselineState = { ...PRESETS.epdm_40mm_1k };
let liveState = { ...PRESETS.epdm_40mm_1k };
let baselineSimData = null;
let liveSimData = null;
let simDebounceTimer = null;
let simSeq = 0;

let twin3d = null;
let scienceDrawer = null;
let modeBanner = null;
let labPanel = null;
let shopfloor = null;
let corkPanel = null;
let labInitialized = false;

window.__RUBBERLAB_SIM_COUNT = 0;

const $ = (id) => document.getElementById(id);

function showToast(msg) {
  const el = $("toast");
  if (!el) return;
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add("hidden"), 3200);
}

async function api(path, options) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json();
  if (!res.ok || data.ok === false) {
    const code = data?.error?.code || res.status;
    const msg = data?.error?.message || res.statusText;
    throw new Error(`${code}: ${msg}`);
  }
  return data;
}

function buildCoupledPayload(s) {
  const epdmMass = Number(((100 * s.epdmShare) / 100).toFixed(2));
  const sbrMass = Number((100 - epdmMass).toFixed(2));
  const ingredients = [];
  if (epdmMass > 0) {
    ingredients.push({
      family: "EPDM",
      mass_kg: epdmMass,
      true_density_kg_m3: 1250.0,
      bulk_density_kg_m3: 500.0,
      d50_mm: 2.2,
    });
  }
  if (sbrMass > 0) {
    ingredients.push({
      family: "SBR",
      mass_kg: sbrMass,
      true_density_kg_m3: 1180.0,
      bulk_density_kg_m3: 480.0,
      d50_mm: 2.0,
    });
  }
  ingredients.push({
    family: "PU_BINDER",
    mass_kg: Number(s.puPct),
    true_density_kg_m3: 1100.0,
  });

  return {
    job_type: "COUPLED_PROCESS_PIPELINE",
    operating_mode: "EXPLORATION",
    payload: {
      ingredients,
      fidelity_level: 1,
      viscosity_mpa_s: s.viscosity,
      mixer_class: "MIXER_PADDLE",
      rpm: s.rpm,
      mixing_duration_s: 180.0,
      fill_fraction: 0.62,
      initial_mix_temp_C: s.mixTemp,
      binder_pre_dose_temp_C: s.mixTemp,
      heater_setpoint_C: s.platenTemp + 5.0,
      platen_temp_C: s.platenTemp,
      thickness_mm: s.thickness,
      press_duration_s: s.pressTime * 60.0,
      hydraulic_pressure_bar: s.hydPressure,
      cylinder_area_m2: 0.045,
      mould_area_eff_m2: 1.0,
      binder_system_type: s.binderType === "UNKNOWN" ? "PU_1K_MOISTURE" : s.binderType,
      ambient_rh_pct: 60.0,
      nco_pct: 10.0,
      moisture_pct: s.moisture,
      has_sds: false,
    },
  };
}

/**
 * Fast local estimator for <16ms slider feel, overridden by live COUPLED_PROCESS_PIPELINE results.
 */
function computeMetrics(s, simData) {
  const tileMPaFallback = s.hydPressure * 0.1 * 0.045;
  const filmUmFallback = s.puPct * 14.5 * (1 + (100 - s.epdmShare) * 0.0008);
  const tauThermal = (s.thickness * s.thickness) / 95.0;
  const surfaceTempFallback = s.mixTemp + (s.platenTemp - s.mixTemp) * (1 - Math.exp(-s.pressTime / 2.2));
  const coreTempFallback = s.mixTemp + (s.platenTemp - s.mixTemp) * (1 - Math.exp(-s.pressTime / Math.max(3.5, tauThermal)));
  const tempFactor = Math.exp((s.mixTemp - 22) * 0.055);
  const moistureAccel = s.binderType === "PU_1K_MOISTURE" ? (1 + s.moisture * 0.85) : (1 + s.moisture * 0.45);
  const viscPenalty = s.viscosity > 3000 ? 0.72 : 1.0;
  const basePot = s.binderType === "PU_2K_NCO_OH" ? 28 : 42;
  const potLifeFallback = Math.max(4, (basePot / (tempFactor * moistureAccel)) * viscPenalty);
  const tGelFallback = Math.max(2.5, (potLifeFallback * 0.68) / Math.max(0.7, Math.exp((s.platenTemp - 60) * 0.018)));
  const cureRateSurf = Math.exp((surfaceTempFallback - 60) * 0.025) * (s.binderType === "PU_2K_NCO_OH" ? 0.16 : 0.10) * (0.75 + s.moisture * 0.6);
  const cureRateCore = Math.exp((coreTempFallback - 60) * 0.025) * (s.binderType === "PU_2K_NCO_OH" ? 0.14 : 0.075) * (0.65 + s.moisture * 0.35);
  const surfCureFallback = Math.min(99, (1 - Math.exp(-cureRateSurf * s.pressTime)) * 100);
  const coreCureFallback = Math.min(98, (1 - Math.exp(-cureRateCore * s.pressTime)) * 100);
  const demouldFallback = Math.max(5, Math.min(90, -Math.log(1 - 0.88) / Math.max(0.015, cureRateCore)));

  const kpi = simData?.outputs?.kpi_summary;
  const stages = simData?.outputs?.stages;
  const therm = stages?.thermal_press?.outputs;
  const cure = stages?.cure_kinetics?.outputs;
  const mix = stages?.mixing?.outputs;

  const tileMPa = kpi?.nominal_tile_pressure_mpa ?? tileMPaFallback;
  const filmUm = kpi?.h_mean_um ?? filmUmFallback;
  const surfaceTempC = therm?.temperatures?.product_surface_temp_C?.slice(-1)[0] ?? surfaceTempFallback;
  const coreTempC = kpi?.product_core_temp_C ?? coreTempFallback;
  const mouldTempC = therm?.temperatures?.mould_wall_temp_C?.slice(-1)[0] ?? (s.platenTemp - 4);
  const potLifeMin = kpi?.pot_life_s != null ? kpi.pot_life_s / 60 : potLifeFallback;
  const tGelMin = kpi?.gel_time_s != null ? kpi.gel_time_s / 60 : tGelFallback;
  const surfaceCurePct = cure?.surface_alpha_final != null ? cure.surface_alpha_final * 100 : (kpi?.final_alpha != null ? kpi.final_alpha * 100 : surfCureFallback);
  const coreCurePct = cure?.core_alpha_final != null ? cure.core_alpha_final * 100 : (kpi?.final_alpha != null ? kpi.final_alpha * 100 : coreCureFallback);
  const demouldMin = cure?.time_to_85pct_cure_s != null ? cure.time_to_85pct_cure_s / 60 : demouldFallback;
  const pressVisc = Math.round(s.viscosity * Math.exp((22 - s.mixTemp) * 0.035) * (1 + 4 / Math.max(5, potLifeMin)));
  const shearHeatC = mix?.delta_T_shear_C != null ? mix.delta_T_shear_C : (s.rpm / 60) * (s.viscosity / 1800) * 3.5;

  const rawRisk = String(kpi?.co2_risk_level || (s.moisture >= 1.0 ? "CRITICAL_BLISTER_RISK" : s.moisture > 0.5 ? "ELEVATED" : "LOW"));
  const co2Risk = rawRisk.includes("CRITICAL") ? "CRITICAL" : rawRisk === "ELEVATED" ? "ELEVATED" : "LOW";
  const co2LabelBg = co2Risk === "CRITICAL" ? "КРИТИЧЕН" : co2Risk === "ELEVATED" ? "ПОВИШЕН" : "НИСЪК";

  return {
    tileMPa,
    filmUm,
    surfaceTempC,
    coreTempC,
    mouldTempC,
    potLifeMin,
    tGelMin,
    surfaceCurePct,
    coreCurePct,
    demouldMin,
    pressVisc,
    co2Risk,
    co2LabelBg,
    shearHeatC,
    pressTime: s.pressTime,
  };
}

function fmtDelta(curr, base, unit, invertGood) {
  const diff = curr - base;
  if (Math.abs(diff) < 0.05) return { text: "База (0)", cls: "" };
  const sign = diff > 0 ? "+" : "";
  const isGood = invertGood ? diff < 0 : diff > 0;
  return { text: `${sign}${diff.toFixed(1)} ${unit}`, cls: isGood ? "delta-pos" : "delta-neg" };
}

function renderLabProtocol() {
  const m = computeMetrics(liveState, liveSimData);
  const b = computeMetrics(baselineState, baselineSimData);

  // 1. Delta Strip
  $("d-potlife").textContent = `${m.potLifeMin.toFixed(1)} мин`;
  const dp = fmtDelta(m.potLifeMin, b.potLifeMin, "мин", false);
  $("d-potlife-diff").textContent = dp.text;
  $("d-potlife-diff").className = `delta-diff mono ${dp.cls}`;

  $("d-tgel").textContent = `${m.tGelMin.toFixed(1)} мин`;
  const dg = fmtDelta(m.tGelMin, b.tGelMin, "мин", true);
  $("d-tgel-diff").textContent = dg.text;
  $("d-tgel-diff").className = `delta-diff mono ${dg.cls}`;

  $("d-core-cure").textContent = `${m.coreCurePct.toFixed(0)} %`;
  const dc = fmtDelta(m.coreCurePct, b.coreCurePct, "%", false);
  $("d-core-cure-diff").textContent = dc.text;
  $("d-core-cure-diff").className = `delta-diff mono ${dc.cls}`;

  $("d-film").textContent = `${m.filmUm.toFixed(0)} µm`;
  const df = fmtDelta(m.filmUm, b.filmUm, "µm", false);
  $("d-film-diff").textContent = df.text;
  $("d-film-diff").className = `delta-diff mono ${df.cls}`;

  $("d-co2").textContent = m.co2LabelBg;
  $("d-co2-diff").textContent = m.co2Risk === b.co2Risk ? `База (${b.co2LabelBg})` : `от ${b.co2LabelBg}`;
  $("d-co2-diff").className = `delta-diff mono ${
    m.co2Risk === "CRITICAL" ? "delta-neg" : m.co2Risk === "ELEVATED" ? "delta-warn" : "delta-pos"
  }`;

  // 2. 3D Digital Twin + Linked 2D SVG Engineering Charts
  if (twin3d) {
    twin3d.updateData(liveState, m, liveSimData);
  }
  renderCurePotLifeChart($("chart-cure-svg"), liveSimData, baselineSimData, m, b);
  renderThermalHistoryChart($("chart-thermal-svg"), liveSimData, baselineSimData, liveState);
  renderCoatingCo2Panel($("chart-coating-svg"), liveSimData, m);

  // 3. Block 1: Executive Summary
  const binderName =
    liveState.binderType === "PU_1K_MOISTURE"
      ? "1K влаговтвърдяваща PU система"
      : liveState.binderType === "PU_2K_NCO_OH"
      ? "2K реактивна PU (NCO:OH) система"
      : "недефинирана свързваща система (UNKNOWN)";
  $("exec-summary").innerHTML =
    `При <strong>${binderName}</strong> (${liveState.puPct.toFixed(1)}% PU, дебелина <strong>${liveState.thickness} mm</strong>, плоча <strong>${liveState.platenTemp}°C</strong>, влага <strong>${liveState.moisture.toFixed(2)}% H2O</strong>): ` +
    `очакваният работен прозорец (pot-life) е <strong>~${m.potLifeMin.toFixed(1)} мин</strong>, начало на гелиране <strong>t_gel ≈ ${m.tGelMin.toFixed(1)} мин</strong>, ` +
    `втвърдяване в ядрото след ${liveState.pressTime} мин пресоване е <strong>${m.coreCurePct.toFixed(0)}%</strong> (срещу ${m.surfaceCurePct.toFixed(0)}% на повърхността), ` +
    `а ориентировъчното време за безопасен демонтаж (85–88% в ядрото) е <strong>~${m.demouldMin.toFixed(0)} мин</strong>. ` +
    `<span class="muted">(ИЛЮСТРАТИВНА оценка от COUPLED_PROCESS_PIPELINE — проверете с реални TDS/CoA партиди в Инженерен режим.)</span>`;

  // 4. Block 2: Horizontal Reaction Timeline
  const steps = [
    { title: "1. Смесване", time: `0–3 мин (${liveState.rpm} RPM)`, note: `ΔT срязване ≈ +${m.shearHeatC.toFixed(1)}°C` },
    { title: "2. Омокряне", time: `~${m.filmUm.toFixed(0)} µm филм`, note: liveState.viscosity > 3200 ? "Висок вискозитет — риск от сухи зони" : "Добро разпределение" },
    { title: "3. Работен прозорец", time: `до ${m.potLifeMin.toFixed(1)} мин`, note: `Вискозитет ≈ ${m.pressVisc} mPa·s` },
    { title: "4. Гелиране", time: `t_gel ≈ ${m.tGelMin.toFixed(1)} мин`, note: `Повърхност ${m.surfaceCurePct.toFixed(0)}% / Ядро ${m.coreCurePct.toFixed(0)}%` },
    { title: "5. Демонтаж", time: `~${m.demouldMin.toFixed(0)} мин`, note: m.coreCurePct >= 85 ? "Ядрото достига целева якост" : "Ядрото изостава — удължете цикъла" },
  ];
  $("reaction-timeline").innerHTML = steps
    .map(
      (st) => `
      <div class="tl-step">
        <div class="tl-step-title">${st.title}</div>
        <div class="tl-step-time mono">${st.time}</div>
        <div class="tl-step-note">${st.note}</div>
      </div>`
    )
    .join("");
  const lagGap = Math.max(0, m.surfaceCurePct - m.coreCurePct);
  $("core-lag-note").textContent =
    `Разлика повърхност–ядро: ${lagGap.toFixed(0)}% (Повърхност ${m.surfaceTempC.toFixed(1)}°C vs Ядро ${m.coreTempC.toFixed(1)}°C при ${liveState.thickness} mm плоча).`;

  // 5. Block 3: KPI Cards
  $("kpi-temps-main").textContent = `${liveState.platenTemp}°C → ${m.coreTempC.toFixed(1)}°C`;
  $("kpi-temps-sub").textContent = `Зад.: ${(liveState.platenTemp + 5).toFixed(0)}°C · Матр.: ${m.mouldTempC.toFixed(0)}°C · Пов.: ${m.surfaceTempC.toFixed(0)}°C · Ядро: ${m.coreTempC.toFixed(0)}°C`;

  $("kpi-press-main").textContent = `${liveState.hydPressure} bar → ${m.tileMPa.toFixed(2)} MPa`;
  $("kpi-press-sub").textContent = `Хидравлично ≠ налягане върху плочата (Spec 11.3)`;

  $("kpi-visc-main").textContent = `${liveState.viscosity} → ${m.pressVisc} mPa·s`;
  $("kpi-visc-sub").textContent = `Оставащо работно време: ~${Math.max(0, m.potLifeMin - 4).toFixed(1)} мин`;

  $("kpi-coat-main").textContent = `${m.filmUm.toFixed(1)} µm · ${liveState.puPct.toFixed(1)} phr`;
  $("kpi-coat-sub").textContent = `EPDM ${liveState.epdmShare}% / SBR ${100 - liveState.epdmShare}% · ${liveState.thickness} mm`;

  // 6. Block 4: Smart Bulgarian Alerts (merged with live backend warnings)
  const alerts = [];
  if (m.co2Risk === "CRITICAL") {
    alerts.push({
      cls: "alert-critical",
      text: `КРИТИЧЕН РИСК ОТ CO2 МЕХУРИ: Влажността ${liveState.moisture.toFixed(2)}% H2O реагира с NCO групите (NCO + H2O → CO2), причинявайки разпенване, мехури и разслояване. Изсушете гранулата < 0.4% H2O.`,
    });
  } else if (m.co2Risk === "ELEVATED") {
    alerts.push({
      cls: "alert-high",
      text: `ПОВИШЕНА ВЛАГА (${liveState.moisture.toFixed(2)}% H2O): Възможно е ускорено образуване на повърхностна кора и локални CO2 пори. Проверете влажността по Karl Fischer.`,
    });
  }
  if (m.coreCurePct < 80) {
    alerts.push({
      cls: "alert-high",
      text: `НЕДОВТВЪРДЕНО ЯДРО (${m.coreCurePct.toFixed(0)}%): При дебелина ${liveState.thickness} mm и ${liveState.pressTime} мин пресоване ядрото изостава спрямо повърхността (${m.surfaceCurePct.toFixed(0)}%). Увеличете времето или температурата.`,
    });
  }
  if (liveState.viscosity >= 3500 || liveState.mixTemp <= 14) {
    alerts.push({
      cls: "alert-high",
      text: `НЕДОСТАТЪЧНО ОМОКРЯНЕ (СТУДЕНА СМЕС / ВИСОК ВИСКОЗИТЕТ): ${liveState.viscosity} mPa·s при ${liveState.mixTemp}°C затруднява равномерния филм върху гранулите.`,
    });
  }
  if (m.shearHeatC >= 6) {
    alerts.push({
      cls: "alert-high",
      text: `ПРЕГРЯВАНЕ В МИКСЕРА (+${m.shearHeatC.toFixed(1)}°C): Високите обороти (${liveState.rpm} RPM) и вискозитет скъсяват работния прозорец.`,
    });
  }
  alerts.push({
    cls: "alert-high",
    text: `GHS БЕЗОПАСНОСТ (PubChem CID 7570 / 13192): Диизоцианатите носят H334 / H317 (респираторна и кожна сенсибилизация). Задължителна аспирация, ЛПС и актуален SDS. RUBBERLAB никога не препоръчва катализатори (Spec 6.8).`,
  });
  if (alerts.length === 1) {
    alerts.unshift({
      cls: "alert-ok",
      text: `ПАРАМЕТРИТЕ СА В БАЛАНСИРАН ИЛЮСТРАТИВЕН ПРОЗОРЕЦ: Ниска влага, добро омокряне и приемливо втвърдяване в ядрото.`,
    });
  }

  $("smart-alerts").innerHTML = alerts
    .map((a) => `<div class="alert-item ${a.cls}">${a.text}</div>`)
    .join("");
}

async function runCoupledSimulation(isBaseline = false) {
  const mySeq = ++simSeq;
  const pill = $("sim-status-pill");
  if (pill) pill.textContent = "солвър: изчислява...";
  try {
    const body = buildCoupledPayload(liveState);
    const res = await api("/api/v1/simulations", {
      method: "POST",
      body: JSON.stringify(body),
    });
    if (mySeq !== simSeq) return; // stale response
    const envelope = res.result || res;
    liveSimData = envelope;
    if (isBaseline || !baselineSimData) {
      baselineSimData = envelope;
    }
    window.__RUBBERLAB_SIM_COUNT = (window.__RUBBERLAB_SIM_COUNT || 0) + 1;
    if (pill) pill.textContent = `солвър: ${res.epistemic_tag || envelope.epistemic_tag || "OK"}`;
    renderLabProtocol();
  } catch (err) {
    if (pill) pill.textContent = "солвър: локална оценка";
    showToast("Симулация: " + err.message);
  }
}

function scheduleCoupledSimulation(isBaseline = false) {
  clearTimeout(simDebounceTimer);
  simDebounceTimer = setTimeout(() => runCoupledSimulation(isBaseline), isBaseline ? 0 : 90);
}

function syncSlidersFromState(s) {
  $("sl-platen-temp").value = s.platenTemp;
  $("val-platen-temp").textContent = s.platenTemp;
  $("sl-mix-temp").value = s.mixTemp;
  $("val-mix-temp").textContent = s.mixTemp;
  $("sl-press-time").value = s.pressTime;
  $("val-press-time").textContent = s.pressTime;
  $("sl-hyd-pressure").value = s.hydPressure;
  $("val-hyd-pressure").textContent = s.hydPressure;
  $("sl-pu-pct").value = s.puPct;
  $("val-pu-pct").textContent = Number(s.puPct).toFixed(1);
  $("sl-epdm-share").value = s.epdmShare;
  $("val-epdm-share").textContent = s.epdmShare;
  $("val-sbr-share").textContent = 100 - s.epdmShare;
  $("sl-viscosity").value = s.viscosity;
  $("val-viscosity").textContent = s.viscosity;
  $("sl-moisture").value = s.moisture;
  $("val-moisture").textContent = Number(s.moisture).toFixed(2);
  $("sl-thickness").value = s.thickness;
  $("val-thickness").textContent = s.thickness;
  $("sl-rpm").value = s.rpm;
  $("val-rpm").textContent = s.rpm;
  $("sel-binder-type").value = s.binderType;
}

function applyPreset(key) {
  const p = PRESETS[key];
  if (!p) return;
  activePresetKey = key;
  baselineState = { ...p };
  liveState = { ...p };
  baselineSimData = null;
  document.querySelectorAll(".preset-card").forEach((c) => {
    c.classList.toggle("active", c.dataset.preset === key);
  });
  syncSlidersFromState(liveState);
  renderLabProtocol();
  scheduleCoupledSimulation(true);
}

function bindSliders() {
  const map = [
    ["sl-platen-temp", "platenTemp", "val-platen-temp", (v) => Number(v)],
    ["sl-mix-temp", "mixTemp", "val-mix-temp", (v) => Number(v)],
    ["sl-press-time", "pressTime", "val-press-time", (v) => Number(v)],
    ["sl-hyd-pressure", "hydPressure", "val-hyd-pressure", (v) => Number(v)],
    ["sl-pu-pct", "puPct", "val-pu-pct", (v) => Number(v), (v) => Number(v).toFixed(1)],
    ["sl-epdm-share", "epdmShare", "val-epdm-share", (v) => Number(v)],
    ["sl-viscosity", "viscosity", "val-viscosity", (v) => Number(v)],
    ["sl-moisture", "moisture", "val-moisture", (v) => Number(v), (v) => Number(v).toFixed(2)],
    ["sl-thickness", "thickness", "val-thickness", (v) => Number(v)],
    ["sl-rpm", "rpm", "val-rpm", (v) => Number(v)],
  ];
  map.forEach(([slId, prop, valId, parseFn, fmtFn]) => {
    const el = $(slId);
    if (!el) return;
    el.addEventListener("input", () => {
      liveState[prop] = parseFn(el.value);
      $(valId).textContent = fmtFn ? fmtFn(liveState[prop]) : String(liveState[prop]);
      if (prop === "epdmShare") $("val-sbr-share").textContent = String(100 - liveState.epdmShare);
      renderLabProtocol();
      scheduleCoupledSimulation(false);
    });
  });
  $("sel-binder-type").addEventListener("change", (e) => {
    liveState.binderType = e.target.value;
    renderLabProtocol();
    scheduleCoupledSimulation(false);
  });
}

function bindTwinControls() {
  document.querySelectorAll(".station-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const st = btn.dataset.station;
      document.querySelectorAll(".station-btn").forEach((b) => b.classList.toggle("active", b.dataset.station === st));
      if (twin3d) twin3d.setStation(st);
    });
  });
  document.querySelectorAll(".cam-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (twin3d) twin3d.applyCameraPreset(btn.dataset.cam);
    });
  });
  const cutEl = $("sl-cutaway");
  if (cutEl) {
    cutEl.addEventListener("input", () => {
      const v = Number(cutEl.value);
      $("val-cutaway").textContent = `${v}%`;
      if (twin3d) twin3d.setCutaway(v);
    });
  }
  const scrubEl = $("sl-time-scrub");
  if (scrubEl) {
    scrubEl.addEventListener("input", () => {
      const v = Number(scrubEl.value);
      $("val-time-scrub").textContent = `${v}%`;
      if (twin3d) twin3d.setTimeFraction(v / 100);
    });
  }
}

// Formulations, Registry & Audit Tabs
async function loadFormulations() {
  try {
    const data = await api("/api/v1/formulations");
    const list = data.formulations || [];
    $("formulation-count").textContent = String(list.length);
    if (!list.length) {
      $("formulation-list").innerHTML = `<div class="muted">Няма рецептури. Натиснете „Импорт 110 kg референтна“.</div>`;
      return;
    }
    $("formulation-list").innerHTML = list
      .map(
        (f) => `
        <div class="list-item" data-fid="${f.formulation_id}">
          <div class="card-head" style="margin-bottom:3px;">
            <strong class="mono">${f.formulation_id}</strong>
            <span class="ep-badge ${f.history_status === "CONSISTENT" ? "ep-calculated" : "ep-danger"}">Рев. ${f.latest_revision ?? "?"}</span>
          </div>
          <div class="muted mono">Общо: ${f.total_mass_kg ?? "—"} kg · Свързващо: ${f.binder_phr ?? "—"} phr</div>
        </div>`
      )
      .join("");
    $("formulation-list").querySelectorAll(".list-item").forEach((item) => {
      item.addEventListener("click", () => loadFormulationDetail(item.dataset.fid));
    });
  } catch (err) {
    showToast(err.message);
  }
}

async function loadFormulationDetail(fid) {
  try {
    const snap = await api(`/api/v1/formulations/${encodeURIComponent(fid)}`);
    const f = snap.formulation;
    $("det-fid").textContent = `${f.formulation_id} (Рев. ${f.revision})`;
    $("det-readiness").textContent = `ПРОИЗВОДСТВО: ${snap.production_readiness}`;
    const rows = (f.ingredients || [])
      .map(
        (ing) =>
          `<li><strong class="mono">${ing.family}</strong>: ${ing.mass_kg} kg (марка: ${ing.grade_id || "UNKNOWN"}, партида: ${ing.lot_id || "UNKNOWN"})</li>`
      )
      .join("");
    $("det-body").innerHTML = `
      <p class="mono">Каучук: <strong>${f.calculated.rubber_mass_kg} kg</strong> · PU: <strong>${f.calculated.binder_mass_kg} kg</strong> · Общо: <strong>${f.calculated.total_mass_kg} kg</strong> · Дозировка: <strong>${f.calculated.binder_phr} phr</strong></p>
      <ul>${rows}</ul>
      <p class="muted">Блокиращи порти: ${(snap.blocking || []).join(", ") || "няма"}</p>
    `;
  } catch (err) {
    showToast(err.message);
  }
}

async function loadRegistry() {
  try {
    const reg = await api("/api/v1/registry");
    $("reg-counts").textContent = `Док: ${reg.documents.length} · Марки: ${reg.grades.length} · Партиди: ${reg.lots.length}`;
    $("registry-summary").innerHTML =
      reg.documents.length === 0
        ? `<div class="muted">Все още няма регистрирани TDS/SDS/CoA документи.</div>`
        : reg.documents
            .map((d) => `<div class="list-item"><strong class="mono">${d.doc_id}</strong> [${d.type}] — ${d.supplier} (${d.title})</div>`)
            .join("");
    $("inspections-summary").innerHTML =
      (reg.incoming_inspections || []).length === 0
        ? `<div class="muted">Все още няма записани входящи контроли (влага / ситов анализ / плътност).</div>`
        : reg.incoming_inspections
            .map((i) => `<div class="list-item"><strong class="mono">${i.inspection_id}</strong> · Партида ${i.lot_id} · Влага ${i.moisture_pct ?? "—"}% · ${i.disposition}</div>`)
            .join("");
  } catch (err) {
    showToast(err.message);
  }
}

async function loadAudit() {
  try {
    const aud = await api("/api/v1/audit");
    const evs = aud.events || [];
    $("audit-list").innerHTML = evs.length
      ? evs
          .slice(-20)
          .reverse()
          .map(
            (e) =>
              `<div class="list-item"><strong class="mono">${e.type}</strong> · ${e.formulation_id || "—"} (рев. ${e.revision ?? "—"})<div class="muted">${e.at} · ${e.reason || ""}</div></div>`
          )
          .join("")
      : `<div class="muted">Одитният дневник е празен.</div>`;
  } catch (err) {
    showToast(err.message);
  }
}

function ensureTwinAndLabReady({ runSim = true } = {}) {
  if (!twin3d) {
    twin3d = new RubberlabTwin3D({
      container: $("twin-viewport"),
      fallbackWrap: $("fallback-2d-wrap"),
      fallbackCanvas: $("process-canvas"),
      calloutContainer: $("twin-callouts"),
      onPick: (meta) => {
        scienceDrawer.open({
          tab: meta.family ? "substances" : "citations",
          family: meta.family || null,
          topic: meta.topic || null,
          pickLabel: meta.label || null,
        });
      },
    });
  }
  if (!labInitialized) {
    labInitialized = true;
    if (runSim) {
      applyPreset(activePresetKey);
    }
  } else {
    if (twin3d && typeof twin3d._resize === "function") twin3d._resize();
    renderLabProtocol();
  }
}

function openShopfloorRecipeInLab(handoff) {
  if (!handoff) return;
  document.querySelectorAll(".tab").forEach((t) => {
    const active = t.dataset.tab === "lab";
    t.classList.toggle("active", active);
    t.setAttribute("aria-selected", active ? "true" : "false");
  });
  document.querySelectorAll(".tab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === "tab-lab");
  });
  ensureTwinAndLabReady({ runSim: false });
  liveState = {
    ...liveState,
    binderType: handoff.binder_system_type || "PU_2K_NCO_OH",
    platenTemp: Number(handoff.platen_temp_c ?? 130),
    mixTemp: Number(handoff.initial_mix_temp_c ?? 22),
    pressTime: Number(handoff.press_time_min ?? 17),
    hydPressure: Number(handoff.hydraulic_pressure_bar ?? 150),
    puPct: Number(handoff.binder_pct ?? 9.5),
    epdmShare: Number(handoff.epdm_ratio_pct ?? 0),
    moisture: Number(handoff.moisture_pct ?? 0.15),
    thickness: Number(handoff.thickness_mm ?? 45),
  };
  baselineState = { ...liveState };
  baselineSimData = null;
  syncSlidersFromState(liveState);
  renderLabProtocol();
  runCoupledSimulation(true);
  showToast("Рецептата от Цеха е заредена в Научната лаборатория.");
}

function switchTab(target) {
  document.querySelectorAll(".tab").forEach((t) => {
    const active = t.dataset.tab === target;
    t.classList.toggle("active", active);
    t.setAttribute("aria-selected", active ? "true" : "false");
  });
  document.querySelectorAll(".tab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `tab-${target}`);
  });
  if (target === "lab") ensureTwinAndLabReady();
  if (target === "calibration" && labPanel) labPanel.load();
  if (target === "formulations") loadFormulations();
  if (target === "registry") loadRegistry();
  if (target === "audit") loadAudit();
  if (target === "cork") corkPanel.load();
}

async function init() {
  scienceDrawer = new ScienceDrawer({ api, onError: showToast });
  labPanel = new LabCalibrationPanel({ api, showToast });
  shopfloor = new ShopfloorWorkbench({
    api,
    showToast,
    onOpenInLab: openShopfloorRecipeInLab,
  });
  corkPanel = new CorkPanel({ api, root: $("tab-cork") });
  modeBanner = new ModeBannerController((mode, lang) => {
    if (lang !== corkPanel.lang) return corkPanel.setLang(lang); // a new language is not a new mode: the tab stays
    if (mode === "LABORATORY") {
      switchTab("calibration");
    } else {
      const calActive = document.getElementById("tab-calibration")?.classList.contains("active");
      if (calActive) switchTab("lab");
    }
  });

  bindSliders();
  bindTwinControls();
  modeBanner.setMode("EXPLORATION");

  const params = new URLSearchParams(window.location.search);
  if (params.get("renderer") === "2d") {
    switchTab("lab");
  } else {
    shopfloor.init();
  }

  // Tab switching
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchTab(btn.dataset.tab);
    });
  });

  // Presets
  document.querySelectorAll(".preset-card").forEach((card) => {
    card.addEventListener("click", () => applyPreset(card.dataset.preset));
  });
  $("btn-reset-baseline").addEventListener("click", () => applyPreset(activePresetKey));

  // Backend actions
  $("btn-import-ref").addEventListener("click", async () => {
    try {
      await api("/api/v1/import-reference", { method: "POST" });
      showToast("Импортирана е 110 kg референтна партида (RL-EPDM-SBR-001).");
      loadFormulations();
    } catch (err) {
      showToast(err.message);
    }
  });
  $("btn-refresh-formulations").addEventListener("click", loadFormulations);
  $("btn-refresh-registry").addEventListener("click", loadRegistry);
  $("btn-refresh-audit").addEventListener("click", loadAudit);
  $("btn-verify-docs").addEventListener("click", async () => {
    try {
      const v = await api("/api/v1/verify-documents");
      showToast(`SHA-256: MATCH=${v.counts.MATCH}, CHANGED=${v.counts.CHANGED}, MISSING=${v.counts.MISSING}`);
    } catch (err) {
      showToast(err.message);
    }
  });

  $("trace-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const t = $("trace-type").value;
      const id = $("trace-id").value.trim();
      const res = await api(`/api/v1/trace/${encodeURIComponent(t)}/${encodeURIComponent(id)}`);
      $("trace-output").textContent = JSON.stringify(res, null, 2);
    } catch (err) {
      $("trace-output").textContent = err.message;
    }
  });

  $("compat-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const families = $("compat-families").value.split(",").map((s) => s.trim()).filter(Boolean);
      const binder = $("compat-binder").value;
      const moisture = $("compat-moisture").value.trim();
      const res = await api("/api/v1/compatibility/evaluate", {
        method: "POST",
        body: JSON.stringify({ families, binder_system_type: binder, moisture_pct: moisture }),
      });
      $("compat-result").innerHTML =
        `<div class="alert-item ${res.verdict === "HAZARD_BLOCKED" ? "alert-critical" : "alert-high"}"><strong>Вердикт: ${res.verdict}</strong> · CO2 риск: ${res.co2_blister_risk}</div>` +
        (res.hazards || [])
          .map((h) => `<div class="alert-item alert-high"><strong>${h.code}</strong>: ${h.message_bg || h.message_en}</div>`)
          .join("");
    } catch (err) {
      $("compat-result").innerHTML = `<div class="alert-item alert-critical">${err.message}</div>`;
    }
  });

  try {
    const meta = await api("/api/v1/meta");
    const dbName = String(meta.db || "—").split(/[\\/]/).pop();
    $("db-pill").textContent = `база: ${dbName}`;
    document.querySelector('.tab[data-tab="cork"]').classList.toggle("hidden", !meta.cork_enabled);
  } catch (_) {
    // Ignore if DB not yet initialized
  }
  scienceDrawer.load();
}

window.addEventListener("DOMContentLoaded", init);
