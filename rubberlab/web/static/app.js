/* RUBBERLAB — Standalone Bulgarian-First Interactive Lab & Formulation Core UI */
(function () {
  "use strict";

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

  const I18N = {
    bg: {
      banner_exploration: "РЕЖИМ ИЗСЛЕДВАНЕ (EXPLORATION) · ИЛЮСТРАТИВНО · ЛАБОРАТОРЕН СИМУЛАТОР — НЕ Е ЗА ПРОИЗВОДСТВО",
      banner_engineering: "ИНЖЕНЕРЕН РЕЖИМ (ENGINEERING) · ПРОСЛЕДИМИ ДАННИ · FAIL-CLOSED (ИЗИСКВА TDS/SDS/COA)",
      banner_laboratory: "ЛАБОРАТОРЕН РЕЖИМ (LABORATORY) · КАЛИБРАЦИЯ СРЕЩУ ИЗМЕРЕНИ ПРОБИ",
      brand_sub: "Индустриална лаборатория за EPDM/SBR/PU · Точен Decimal · Fail-Closed",
      tab_lab: "Интерактивна лаборатория",
      tab_formulations: "Рецептури",
      tab_registry: "Регистър и проследимост",
      tab_audit: "Съвместимост и одит",
      mode_exploration: "Изследване",
      mode_engineering: "Инженерен",
      mode_laboratory: "Лабораторен",
      btn_science: "Научна база (16 CID · 23 DOI)",
      presets_title: "Бързи лабораторни пресети (готови за тест)",
      presets_sub: "Изберете сценарий и плъзнете параметрите по-долу — промените в работния прозорец, гелирането и CO2 риска се обновяват мигновено.",
      btn_reset_base: "Върни към базата",
      whatif_title: "Какво ще стане, ако...?",
      delta_title: "База vs Промяна (моментен ефект)",
      blk1_title: "Какво да очаквате (Лабораторен прогнозен протокол)",
      blk2_title: "Кога и как протича реакцията",
      blk3_title: "Интерактивна 2D схема: Смесване → Пресоване → Ядро на плочата",
      blk4_title: "Умни предупреждения и безопасност (GHS / CO2 / Ядро)",
    },
    en: {
      banner_exploration: "EXPLORATION MODE · ILLUSTRATIVE · LAB SIMULATOR — NOT FOR PRODUCTION",
      banner_engineering: "ENGINEERING MODE · TRACEABLE DATA · FAIL-CLOSED (REQUIRES TDS/SDS/COA)",
      banner_laboratory: "LABORATORY MODE · CALIBRATION AGAINST MEASURED SPECIMENS",
      brand_sub: "Industrial EPDM/SBR/PU Laboratory · Exact Decimal · Fail-Closed",
      tab_lab: "Interactive Lab",
      tab_formulations: "Formulations",
      tab_registry: "Registry & Traceability",
      tab_audit: "Compatibility & Audit",
      mode_exploration: "Exploration",
      mode_engineering: "Engineering",
      mode_laboratory: "Laboratory",
      btn_science: "Science Base (16 CID · 23 DOI)",
      presets_title: "Instant Lab Presets (Ready in 3 Seconds)",
      presets_sub: "Pick a scenario and drag the sliders below — pot-life, gel time, core cure, and CO2 risk update instantaneously.",
      btn_reset_base: "Reset to Baseline",
      whatif_title: "What-If Live Controls",
      delta_title: "Baseline vs Change (Live Delta)",
      blk1_title: "What to Expect (Lab Forecast Protocol)",
      blk2_title: "Reaction Timeline & Core Lag",
      blk3_title: "Interactive 2D Schematic: Mixing → Pressing → Tile Core",
      blk4_title: "Smart Safety & Process Alerts (GHS / CO2 / Core)",
    },
  };

  let currentMode = "EXPLORATION";
  let currentLang = "bg";
  let activePresetKey = "epdm_40mm_1k";
  let baselineState = { ...PRESETS.epdm_40mm_1k };
  let liveState = { ...PRESETS.epdm_40mm_1k };
  let scienceCache = { substances: [], citations: [] };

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

  /**
   * Slice 1 illustrative What-If estimator (<150ms, strictly badged ILLUSTRATIVE,
   * except exact hydraulic-to-tile pressure & mass-balance ratios badged CALCULATED).
   */
  function computeIllustrativeMetrics(s) {
    // Exact hydraulic cylinder (A_cyl = 0.045 m^2) -> 1m x 1m mould (A_mould = 1.0 m^2)
    // P_hyd [bar] = P_hyd * 0.1 MPa => F = P_hyd * 0.1 * 0.045 MN => P_tile = F / 1.0 MPa
    const tileMPa = s.hydPressure * 0.1 * 0.045;

    // Mean film thickness estimate (µm) for nominal 2.2 mm granule bed
    const filmUm = s.puPct * 14.5 * (1 + (100 - s.epdmShare) * 0.0008);

    // Thermal lag: surface approaches platen quickly, core lags with thickness^2
    const tauThermal = (s.thickness * s.thickness) / 95.0; // min characteristic
    const surfaceTempC = s.mixTemp + (s.platenTemp - s.mixTemp) * (1 - Math.exp(-s.pressTime / 2.2));
    const coreTempC = s.mixTemp + (s.platenTemp - s.mixTemp) * (1 - Math.exp(-s.pressTime / Math.max(3.5, tauThermal)));

    // Illustrative Arrhenius-style working window (pot-life) & gel time
    const tempFactor = Math.exp((s.mixTemp - 22) * 0.055);
    const moistureAccel = s.binderType === "PU_1K_MOISTURE" ? (1 + s.moisture * 0.85) : (1 + s.moisture * 0.45);
    const viscPenalty = s.viscosity > 3000 ? 0.72 : 1.0;
    const basePot = s.binderType === "PU_2K_NCO_OH" ? 28 : 42;
    const potLifeMin = Math.max(4, (basePot / (tempFactor * moistureAccel)) * viscPenalty);
    const tGelMin = Math.max(2.5, potLifeMin * 0.68 / Math.max(0.7, Math.exp((s.platenTemp - 60) * 0.018)));

    // Cure % at end of pressTime
    const cureRateSurf = Math.exp((surfaceTempC - 60) * 0.025) * (s.binderType === "PU_2K_NCO_OH" ? 0.16 : 0.10) * (0.75 + s.moisture * 0.6);
    const cureRateCore = Math.exp((coreTempC - 60) * 0.025) * (s.binderType === "PU_2K_NCO_OH" ? 0.14 : 0.075) * (0.65 + s.moisture * 0.35);
    const surfaceCurePct = Math.min(99, (1 - Math.exp(-cureRateSurf * s.pressTime)) * 100);
    const coreCurePct = Math.min(98, (1 - Math.exp(-cureRateCore * s.pressTime)) * 100);

    // Estimated time to 88% core cure
    const demouldMin = Math.max(5, Math.min(90, -Math.log(1 - 0.88) / Math.max(0.015, cureRateCore)));

    // Viscosity at pressing (after ~4 min mixing/transfer)
    const pressVisc = Math.round(s.viscosity * Math.exp((22 - s.mixTemp) * 0.035) * (1 + 4 / Math.max(5, potLifeMin)));

    // CO2 blister risk (Spec 12.3 screening)
    let co2Risk = "LOW";
    let co2LabelBg = "НИСЪК";
    if (s.moisture >= 1.0) {
      co2Risk = "CRITICAL";
      co2LabelBg = "КРИТИЧЕН";
    } else if (s.moisture > 0.5) {
      co2Risk = "ELEVATED";
      co2LabelBg = "ПОВИШЕН";
    }

    return {
      tileMPa,
      filmUm,
      surfaceTempC,
      coreTempC,
      potLifeMin,
      tGelMin,
      surfaceCurePct,
      coreCurePct,
      demouldMin,
      pressVisc,
      co2Risk,
      co2LabelBg,
      shearHeatC: Math.round((s.rpm / 60) * (s.viscosity / 1800) * 3.5),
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
    const m = computeIllustrativeMetrics(liveState);
    const b = computeIllustrativeMetrics(baselineState);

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
    $("d-co2-diff").className = `delta-diff mono ${m.co2Risk === "CRITICAL" ? "delta-neg" : m.co2Risk === "ELEVATED" ? "delta-warn" : "delta-pos"}`;

    // 2. Block 1: Plain-Bulgarian Executive Summary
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
      `а ориентировъчното време за безопасен демонтаж (88% в ядрото) е <strong>~${m.demouldMin.toFixed(0)} мин</strong>. ` +
      `<span class="muted">(ИЛЮСТРАТИВНА оценка — проверете с реални TDS/CoA партиди в Инженерен режим.)</span>`;

    // 3. Block 2: Horizontal Reaction Timeline
    const steps = [
      { title: "1. Смесване", time: `0–3 мин (${liveState.rpm} RPM)`, note: `ΔT срязване ≈ +${m.shearHeatC}°C` },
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
      `Разлика повърхност–ядро: ${lagGap.toFixed(0)}% (Повърхност ${m.surfaceTempC.toFixed(0)}°C vs Ядро ${m.coreTempC.toFixed(0)}°C при ${liveState.thickness} mm плоча).`;

    // 4. Block 3: KPI Cards
    $("kpi-temps-main").textContent = `${liveState.platenTemp}°C → ${m.coreTempC.toFixed(0)}°C`;
    $("kpi-temps-sub").textContent = `Зад.: ${liveState.platenTemp}°C · Матр.: ${(liveState.platenTemp - 4).toFixed(0)}°C · Пов.: ${m.surfaceTempC.toFixed(0)}°C · Ядро: ${m.coreTempC.toFixed(0)}°C`;

    $("kpi-press-main").textContent = `${liveState.hydPressure} bar → ${m.tileMPa.toFixed(2)} MPa`;
    $("kpi-press-sub").textContent = `Хидравлично ≠ налягане върху плочата (Spec 11.3)`;

    $("kpi-visc-main").textContent = `${liveState.viscosity} → ${m.pressVisc} mPa·s`;
    $("kpi-visc-sub").textContent = `Оставащо работно време: ~${Math.max(0, m.potLifeMin - 4).toFixed(1)} мин`;

    $("kpi-coat-main").textContent = `${m.filmUm.toFixed(0)} µm · ${liveState.puPct.toFixed(1)} phr`;
    $("kpi-coat-sub").textContent = `EPDM ${liveState.epdmShare}% / SBR ${100 - liveState.epdmShare}% · ${liveState.thickness} mm`;

    // 5. Block 4: 2D Canvas
    if (window.RubberlabProcess2D) {
      window.RubberlabProcess2D.renderProcess2D($("process-canvas"), liveState, m);
    }

    // 6. Block 5: Smart Bulgarian Alerts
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
        text: `НЕДОСТАТЪЧНО ОМОКРЯНЕ (СТУДЕНА СМЕС / ВИСОК ВИСКОЗИТЕТ): ${liveState.viscosity} mPa·s при ${liveState.mixTemp}°C затруднява равномерния филм върху гранулите. Предварително темпериране на смолата подобрява омокрянето.`,
      });
    }
    if (m.shearHeatC >= 6) {
      alerts.push({
        cls: "alert-high",
        text: `ПРЕГРЯВАНЕ В МИКСЕРА (+${m.shearHeatC}°C): Високите обороти (${liveState.rpm} RPM) и вискозитет скъсяват работния прозорец.`,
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
    document.querySelectorAll(".preset-card").forEach((c) => {
      c.classList.toggle("active", c.dataset.preset === key);
    });
    syncSlidersFromState(liveState);
    renderLabProtocol();
  }

  function setMode(mode) {
    currentMode = mode;
    document.body.dataset.mode = mode;
    document.querySelectorAll(".mode-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.setMode === mode);
    });
    const banner = $("mode-banner");
    const badge = $("mode-banner-badge");
    const text = $("mode-banner-text");
    banner.className = "mode-banner " + (mode === "EXPLORATION" ? "mode-exploration" : mode === "ENGINEERING" ? "mode-engineering" : "mode-laboratory");
    const dict = I18N[currentLang];
    if (mode === "EXPLORATION") {
      text.textContent = dict.banner_exploration;
      badge.textContent = currentLang === "bg" ? "ИЛЮСТРАТИВНО" : "ILLUSTRATIVE";
      badge.className = "ep-badge ep-illustrative";
      $("eng-gate-notice").classList.add("hidden");
    } else if (mode === "ENGINEERING") {
      text.textContent = dict.banner_engineering;
      badge.textContent = "FAIL-CLOSED";
      badge.className = "ep-badge ep-calculated";
      $("eng-gate-notice").classList.remove("hidden");
    } else {
      text.textContent = dict.banner_laboratory;
      badge.textContent = currentLang === "bg" ? "ИЗМЕРЕНО / КАЛИБРАЦИЯ" : "MEASURED / CALIBRATION";
      badge.className = "ep-badge ep-measured";
      $("eng-gate-notice").classList.add("hidden");
    }
  }

  function setLang(lang) {
    currentLang = lang;
    document.body.dataset.lang = lang;
    document.documentElement.lang = lang;
    const dict = I18N[lang];
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.dataset.i18n;
      if (dict[k]) el.textContent = dict[k];
    });
    setMode(currentMode);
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
      });
    });
    $("sel-binder-type").addEventListener("change", (e) => {
      liveState.binderType = e.target.value;
      renderLabProtocol();
    });
  }

  // Science Drawer (PubChem 16 CIDs + OpenAlex 23 DOIs)
  async function loadScienceData() {
    try {
      const [subs, cits] = await Promise.all([
        api("/api/v1/science/substances"),
        api("/api/v1/science/citations"),
      ]);
      scienceCache.substances = subs.substances || [];
      scienceCache.citations = cits.citations || [];
      $("pubchem-count").textContent = String(scienceCache.substances.length);
      $("openalex-count").textContent = String(scienceCache.citations.length);
      renderScienceDrawer();
    } catch (err) {
      showToast("Грешка при зареждане на научната база: " + err.message);
    }
  }

  function renderScienceDrawer() {
    $("drawer-substances").innerHTML = scienceCache.substances
      .map(
        (s) => `
        <div class="sci-card">
          <div class="card-head" style="margin-bottom:4px;">
            <span class="sci-card-title">${s.substance_name}</span>
            <span class="ep-badge ep-calculated">${s.material_family}</span>
          </div>
          <div class="mono muted">CID ${s.pubchem_cid} · ${s.molecular_formula} · MW ${s.molecular_weight_g_mol} g/mol</div>
          <div class="muted" style="margin:4px 0;">${s.engineering_role || ""}</div>
          <div class="muted">GHS: <strong>${s.ghs_signal_word || "—"}</strong> · ${(s.ghs_h_codes || []).slice(0, 6).join(", ")}</div>
          <div style="margin-top:6px;">
            <a class="sci-link" href="${s.pubchem_url}" target="_blank" rel="noopener noreferrer">${s.pubchem_url}</a>
          </div>
        </div>`
      )
      .join("");

    $("drawer-citations").innerHTML = scienceCache.citations
      .map(
        (c) => `
        <div class="sci-card">
          <div class="card-head" style="margin-bottom:4px;">
            <span class="ep-badge ep-unknown">${c.topic}</span>
            <span class="muted mono">${c.publication_year || "—"} · цит. ${c.cited_by_count ?? 0}</span>
          </div>
          <div class="sci-card-title">${c.title}</div>
          <div class="muted">${(c.authors || []).slice(0, 4).join(", ")} — <em>${c.venue || ""}</em></div>
          <div style="margin-top:6px;">
            <a class="sci-link" href="${c.doi}" target="_blank" rel="noopener noreferrer">${c.doi}</a>
          </div>
        </div>`
      )
      .join("");
  }

  function openScienceDrawer(tab) {
    $("science-drawer").classList.remove("hidden");
    if (scienceCache.substances.length === 0) loadScienceData();
    if (tab === "citations") {
      document.querySelectorAll(".drawer-tab").forEach((t) => t.classList.toggle("active", t.dataset.drawerTab === "citations"));
      $("drawer-substances").classList.add("hidden");
      $("drawer-citations").classList.remove("hidden");
    }
  }

  // Formulations & Registry Tabs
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
              .map(
                (d) => `<div class="list-item"><strong class="mono">${d.doc_id}</strong> [${d.type}] — ${d.supplier} (${d.title})</div>`
              )
              .join("");
      $("inspections-summary").innerHTML =
        (reg.incoming_inspections || []).length === 0
          ? `<div class="muted">Все още няма записани входящи контроли (влага / ситов анализ / плътност).</div>`
          : reg.incoming_inspections
              .map(
                (i) => `<div class="list-item"><strong class="mono">${i.inspection_id}</strong> · Партида ${i.lot_id} · Влага ${i.moisture_pct ?? "—"}% · ${i.disposition}</div>`
              )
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
              (e) => `<div class="list-item"><strong class="mono">${e.type}</strong> · ${e.formulation_id || "—"} (рев. ${e.revision ?? "—"})<div class="muted">${e.at} · ${e.reason || ""}</div></div>`
            )
            .join("")
        : `<div class="muted">Одитният дневник е празен.</div>`;
    } catch (err) {
      showToast(err.message);
    }
  }

  async function init() {
    bindSliders();
    applyPreset("epdm_40mm_1k");
    setMode("EXPLORATION");

    // Tab switching
    document.querySelectorAll(".tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.tab;
        document.querySelectorAll(".tab").forEach((t) => {
          const active = t.dataset.tab === target;
          t.classList.toggle("active", active);
          t.setAttribute("aria-selected", active ? "true" : "false");
        });
        document.querySelectorAll(".tab-panel").forEach((p) => {
          p.classList.toggle("active", p.id === `tab-${target}`);
        });
        if (target === "formulations") loadFormulations();
        if (target === "registry") loadRegistry();
        if (target === "audit") loadAudit();
      });
    });

    // Presets
    document.querySelectorAll(".preset-card").forEach((card) => {
      card.addEventListener("click", () => applyPreset(card.dataset.preset));
    });
    $("btn-reset-baseline").addEventListener("click", () => applyPreset(activePresetKey));

    // Mode switcher
    document.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => setMode(btn.dataset.setMode));
    });

    // BG / EN toggle
    $("btn-lang-toggle").addEventListener("click", () => {
      setLang(currentLang === "bg" ? "en" : "bg");
    });

    // Science drawer
    $("btn-science-drawer").addEventListener("click", () => openScienceDrawer("substances"));
    $("btn-close-drawer").addEventListener("click", () => $("science-drawer").classList.add("hidden"));
    document.querySelectorAll("[data-open-science]").forEach((btn) => {
      btn.addEventListener("click", () => openScienceDrawer("substances"));
    });
    document.querySelectorAll(".drawer-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        const which = tab.dataset.drawerTab;
        document.querySelectorAll(".drawer-tab").forEach((t) => t.classList.toggle("active", t.dataset.drawerTab === which));
        $("drawer-substances").classList.toggle("hidden", which !== "substances");
        $("drawer-citations").classList.toggle("hidden", which !== "citations");
      });
    });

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

    // Load meta & preload science counts silently
    try {
      const meta = await api("/api/v1/meta");
      const dbName = String(meta.db || "—").split(/[\\/]/).pop();
      $("db-pill").textContent = `база: ${dbName}`;
    } catch (_) {
      // Ignore if DB not yet initialized
    }
    loadScienceData();
  }

  window.addEventListener("DOMContentLoaded", init);
})();
