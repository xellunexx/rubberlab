/**
 * RUBBERLAB — Operating Mode Banner & BG/EN Language Controller (Spec 0.1 & 1.4)
 */

export const I18N = {
  bg: {
    banner_exploration: "РЕЖИМ ИЗСЛЕДВАНЕ (EXPLORATION) · ИЛЮСТРАТИВНО · ЛАБОРАТОРЕН СИМУЛАТОР — НЕ Е ЗА ПРОИЗВОДСТВО",
    banner_engineering: "ИНЖЕНЕРЕН РЕЖИМ (ENGINEERING) · ПРОСЛЕДИМИ ДАННИ · FAIL-CLOSED (ИЗИСКВА TDS/SDS/COA)",
    banner_laboratory: "ЛАБОРАТОРЕН РЕЖИМ (LABORATORY) · КАЛИБРАЦИЯ СРЕЩУ ИЗМЕРЕНИ ПРОБИ",
    brand_sub: "Индустриална лаборатория за EPDM/SBR/PU · Точен Decimal · Fail-Closed",
    tab_lab: "Интерактивна лаборатория",
    tab_formulations: "Рецептури",
    tab_registry: "Регистър и проследимост",
    tab_audit: "Съвместимост и одит",
    tab_cork: "Корк",
    mode_exploration: "Изследване",
    mode_engineering: "Инженерен",
    mode_laboratory: "Лабораторен",
    btn_science: "Научна база (16 CID · 23 DOI)",
    presets_title: "Бързи лабораторни пресети (готови за тест)",
    presets_sub: "Изберете сценарий и плъзнете параметрите по-долу — 3D близнакът, графиките, работният прозорец и CO2 рискът се обновяват в реално време.",
    btn_reset_base: "Върни към базата",
    whatif_title: "Какво ще стане, ако...?",
    delta_title: "База vs Промяна (моментен ефект)",
    blk1_title: "Какво да очаквате (Лабораторен прогнозен протокол)",
    blk2_title: "Кога и как протича реакцията",
    blk3_title: "Интерактивен 3D Цифров Близнак (4 станции · Three.js)",
    blk_charts_title: "Свързани инженерни графики (Втвърдяване · Термичен профил · Покритие и CO2)",
    blk4_title: "Умни предупреждения и безопасност (GHS / CO2 / Ядро)",
    eng_notice_title: "ИНЖЕНЕРЕН РЕЖИМ (FAIL-CLOSED):",
    eng_notice_body: "Прогнозите без измерени TDS/SDS/CoA данни за конкретната партида са блокирани за производство (PRODUCTION: BLOCKED). Илюстративните плъзгачи остават маркирани като ИЛЮСТРАТИВНО.",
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
    tab_cork: "Cork",
    mode_exploration: "Exploration",
    mode_engineering: "Engineering",
    mode_laboratory: "Laboratory",
    btn_science: "Science Base (16 CID · 23 DOI)",
    presets_title: "Instant Lab Presets (Ready in 3 Seconds)",
    presets_sub: "Pick a scenario and drag the sliders below — the 3D digital twin, live SVG charts, pot-life, and CO2 risk update instantaneously.",
    btn_reset_base: "Reset to Baseline",
    whatif_title: "What-If Live Controls",
    delta_title: "Baseline vs Change (Live Delta)",
    blk1_title: "What to Expect (Lab Forecast Protocol)",
    blk2_title: "Reaction Timeline & Core Lag",
    blk3_title: "Interactive 3D Digital Twin (4 Stations · Three.js)",
    blk_charts_title: "Linked Engineering Charts (Cure · 6-Layer Thermal · Coating & CO2)",
    blk4_title: "Smart Safety & Process Alerts (GHS / CO2 / Core)",
    eng_notice_title: "ENGINEERING MODE (FAIL-CLOSED):",
    eng_notice_body: "Predictions without measured lot TDS/SDS/CoA data remain blocked for production (PRODUCTION: BLOCKED). Exploratory sliders stay explicitly badged ILLUSTRATIVE.",
  },
};

export class ModeBannerController {
  constructor(onModeChange) {
    this.mode = "EXPLORATION";
    this.lang = "bg";
    this.onModeChange = onModeChange || (() => {});

    document.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => this.setMode(btn.dataset.setMode));
    });
    const langBtn = document.getElementById("btn-lang-toggle");
    if (langBtn) {
      langBtn.addEventListener("click", () => this.setLang(this.lang === "bg" ? "en" : "bg"));
    }
  }

  setMode(mode) {
    this.mode = mode;
    document.body.dataset.mode = mode;
    document.querySelectorAll(".mode-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.setMode === mode);
    });
    const banner = document.getElementById("mode-banner");
    const badge = document.getElementById("mode-banner-badge");
    const text = document.getElementById("mode-banner-text");
    const notice = document.getElementById("eng-gate-notice");
    const dict = I18N[this.lang];

    if (banner) {
      banner.className =
        "mode-banner " +
        (mode === "EXPLORATION"
          ? "mode-exploration"
          : mode === "ENGINEERING"
          ? "mode-engineering"
          : "mode-laboratory");
    }

    if (mode === "EXPLORATION") {
      if (text) text.textContent = dict.banner_exploration;
      if (badge) {
        badge.textContent = this.lang === "bg" ? "ИЛЮСТРАТИВНО" : "ILLUSTRATIVE";
        badge.className = "ep-badge ep-illustrative";
      }
      if (notice) notice.classList.add("hidden");
    } else if (mode === "ENGINEERING") {
      if (text) text.textContent = dict.banner_engineering;
      if (badge) {
        badge.textContent = "FAIL-CLOSED · SIMULATED";
        badge.className = "ep-badge ep-simulated";
      }
      if (notice) notice.classList.remove("hidden");
    } else {
      if (text) text.textContent = dict.banner_laboratory;
      if (badge) {
        badge.textContent = this.lang === "bg" ? "ИЗМЕРЕНО / КАЛИБРАЦИЯ" : "MEASURED / CALIBRATION";
        badge.className = "ep-badge ep-measured";
      }
      if (notice) notice.classList.add("hidden");
    }

    // Update dynamic epistemic badges on simulation panels
    document.querySelectorAll("[data-dynamic-epistemic]").forEach((el) => {
      if (mode === "EXPLORATION") {
        el.textContent = this.lang === "bg" ? "ИЛЮСТРАТИВНО" : "ILLUSTRATIVE";
        el.className = "ep-badge ep-illustrative";
      } else if (mode === "ENGINEERING") {
        el.textContent = this.lang === "bg" ? "СИМУЛИРАНО (FAIL-CLOSED)" : "SIMULATED (FAIL-CLOSED)";
        el.className = "ep-badge ep-simulated";
      } else {
        el.textContent = this.lang === "bg" ? "КАЛИБРАЦИЯ (NOT_VALIDATED)" : "CALIBRATION (NOT_VALIDATED)";
        el.className = "ep-badge ep-predicted";
      }
    });

    this.onModeChange(mode, this.lang);
  }

  setLang(lang) {
    this.lang = lang;
    document.body.dataset.lang = lang;
    document.documentElement.lang = lang;
    const dict = I18N[lang];
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.dataset.i18n;
      if (dict[k]) el.textContent = dict[k];
    });
    this.setMode(this.mode);
  }
}
