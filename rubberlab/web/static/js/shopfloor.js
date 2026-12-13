/* RUBBERLAB — Visual Bulgarian Shop-Floor Mixer/Press Workbench & Real Sapromat (Slice 6) */

const COLOR_SWATCHES = [
  { hex: "#9e3b2b", name: "Теракота" },
  { hex: "#2f7d4a", name: "Зелено" },
  { hex: "#232830", name: "Черно" },
  { hex: "#6c757d", name: "Сиво" },
  { hex: "#1d6fa5", name: "Синьо" },
  { hex: "#d49b27", name: "Охра" },
  { hex: "#b84a62", name: "Бордо" },
  { hex: "#c8b89a", name: "Пясъчно" },
];

function esc(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function mixHex(hexA, hexB, t) {
  const parse = (h) => {
    const clean = (h || "#232830").replace("#", "");
    const n = parseInt(clean.length === 3 ? clean.replace(/(.)/g, "$1$1") : clean, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  };
  const [r1, g1, b1] = parse(hexA);
  const [r2, g2, b2] = parse(hexB);
  const clamp = (v) => Math.max(0, Math.min(255, Math.round(v)));
  const r = clamp(r1 + (r2 - r1) * t);
  const g = clamp(g1 + (g2 - g1) * t);
  const b = clamp(b1 + (b2 - b1) * t);
  return `rgb(${r}, ${g}, ${b})`;
}

export class ShopfloorWorkbench {
  constructor({ api, showToast, onOpenInLab }) {
    this.api = api;
    this.showToast = showToast;
    this.onOpenInLab = onOpenInLab;
    this.profiles = [];
    this.profileMap = {};
    this.presses = [];
    this.pressMap = {};
    this.activeProfileId = "slab_45_sbr";
    this.state = {
      profile_id: "slab_45_sbr",
      granule_sbr_kg: 68.0,
      granule_epdm_kg: 0.0,
      granule_size_mm: "1.0-3.5",
      binder_liters: 6.2,
      binder_density_kg_l: 1.10,
      binder_type: "2K",
      pigment_kg: 1.8,
      pigment_color: "#9e3b2b",
      filler_kg: 0.0,
      moisture_level: "dry",
      ambient_temp_c: 22.0,
      mix_time_min: 4.0,
      press_temp_c: 130.0,
      press_pressure_bar: 150.0,
      press_time_min: 17.0,
      mold_l_mm: 500.0,
      mold_w_mm: 500.0,
      thickness_mm: 45.0,
      mold_fill_factor: 1.0,
      press_machine_id: "custom",
      molds_per_cycle: 1,
      compare_times_min: [14, 17, 18],
    };
    this.lastResult = null;
    this.debounceTimer = null;
    this.simSeq = 0;
    this.bound = false;
  }

  async init() {
    this.renderSwatches();
    this.bindEvents();
    try {
      const data = await this.api("/api/v1/shopfloor/profiles");
      this.profiles = data.profiles || [];
      this.profileMap = Object.fromEntries(this.profiles.map((p) => [p.id, p]));
      this.presses = data.presses || [];
      this.pressMap = Object.fromEntries(this.presses.map((pr) => [pr.id, pr]));
      this.renderPressOptions();
      this.renderProfiles();
      if (this.profileMap[this.activeProfileId]) {
        this.applyProfile(this.activeProfileId, { runNow: true });
      } else if (this.profiles.length) {
        this.applyProfile(this.profiles[0].id, { runNow: true });
      }
    } catch (err) {
      this.showToast(`Грешка при зареждане на профилите: ${err.message}`);
    }
  }

  renderPressOptions() {
    const sel = document.getElementById("sf-press-machine");
    if (!sel) return;
    const opts = ['<option value="custom">Свободна настройка (ръчно bar)</option>'];
    for (const pr of this.presses) {
      const tag = pr.hot_press ? `${Math.round(pr.tonnage_tons)}t · макс ${pr.max_specific_kg_cm2} kg/cm²` : `СТУДЕНА · ${Math.round(pr.tonnage_tons)}t`;
      opts.push(`<option value="${esc(pr.id)}">${esc(pr.name)} (${esc(pr.useful_l_mm)}×${esc(pr.useful_w_mm)}, ${esc(tag)})</option>`);
    }
    sel.innerHTML = opts.join("");
    sel.value = this.state.press_machine_id || "custom";
  }

  renderProfiles() {
    const grid = document.getElementById("sf-profiles-grid");
    if (!grid) return;
    grid.innerHTML = this.profiles
      .map((p, idx) => {
        const active = p.id === this.activeProfileId ? " active" : "";
        return `
          <button type="button" class="sf-profile-card${active}" data-sf-profile="${esc(p.id)}">
            <div class="sf-profile-top">
              <span class="preset-num mono">0${idx + 1}</span>
              <span class="ep-badge ep-calculated">${esc(p.standard_ref)}</span>
            </div>
            <div class="sf-profile-name">${esc(p.short_bg || p.name_bg)}</div>
            <div class="sf-profile-sub">${esc(p.subtitle_bg)}</div>
          </button>
        `;
      })
      .join("");

    grid.querySelectorAll(".sf-profile-card").forEach((btn) => {
      btn.addEventListener("click", () => this.applyProfile(btn.dataset.sfProfile, { runNow: true }));
    });
  }

  renderSwatches() {
    const wrap = document.getElementById("sf-color-swatches");
    if (!wrap) return;
    wrap.innerHTML = COLOR_SWATCHES.map(
      (sw) => `
        <button type="button" class="sf-swatch${sw.hex === this.state.pigment_color ? " active" : ""}"
          data-color="${sw.hex}" title="${esc(sw.name)}" aria-label="${esc(sw.name)}"
          style="background:${sw.hex};"></button>
      `
    ).join("");
    wrap.querySelectorAll(".sf-swatch").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.state.pigment_color = btn.dataset.color;
        wrap.querySelectorAll(".sf-swatch").forEach((b) => b.classList.toggle("active", b === btn));
        if (this.state.pigment_kg <= 0) {
          this.state.pigment_kg = 1.2;
          const el = document.getElementById("sf-pigment-kg");
          if (el) el.value = "1.2";
        }
        this.scheduleSimulate();
      });
    });
  }

  applyProfile(profileId, { runNow = true } = {}) {
    const p = this.profileMap[profileId];
    if (!p) return;
    this.activeProfileId = profileId;
    const d = p.defaults || {};
    this.state = {
      ...this.state,
      profile_id: p.id,
      granule_sbr_kg: d.granule_sbr_kg ?? 68.0,
      granule_epdm_kg: d.granule_epdm_kg ?? 0.0,
      granule_size_mm: d.granule_size_mm ?? "1.0-3.5",
      binder_liters: d.binder_liters ?? 6.2,
      binder_density_kg_l: d.binder_density_kg_l ?? 1.10,
      binder_type: d.binder_type ?? "2K",
      pigment_kg: d.pigment_kg ?? 1.5,
      pigment_color: d.pigment_color ?? "#9e3b2b",
      filler_kg: d.filler_kg ?? 0.0,
      moisture_level: d.moisture_level ?? "dry",
      ambient_temp_c: d.ambient_temp_c ?? 22.0,
      mix_time_min: d.mix_time_min ?? 4.0,
      press_temp_c: d.press_temp_c ?? 130.0,
      press_pressure_bar: d.press_pressure_bar ?? 150.0,
      press_time_min: d.press_time_min ?? 17.0,
      mold_l_mm: p.mold_l_mm,
      mold_w_mm: p.mold_w_mm,
      thickness_mm: p.thickness_mm,
      mold_fill_factor: p.mold_fill_factor ?? 1.0,
    };

    document.querySelectorAll(".sf-profile-card").forEach((c) => {
      c.classList.toggle("active", c.dataset.sfProfile === profileId);
    });
    const optBox = document.getElementById("sf-opt-banner");
    if (optBox) optBox.classList.add("hidden");

    this.syncInputsFromState();
    if (runNow) this.runSimulate();
  }

  syncInputsFromState() {
    const setVal = (id, v) => {
      const el = document.getElementById(id);
      if (el) el.value = String(v);
    };
    setVal("sf-sbr-kg", this.state.granule_sbr_kg);
    setVal("sf-epdm-kg", this.state.granule_epdm_kg);
    setVal("sf-granule-size", this.state.granule_size_mm);
    setVal("sf-binder-l", this.state.binder_liters);
    setVal("sf-binder-type", this.state.binder_type);
    setVal("sf-pigment-kg", this.state.pigment_kg);
    setVal("sf-filler-kg", this.state.filler_kg);
    setVal("sf-ambient-c", this.state.ambient_temp_c);
    setVal("sf-mix-min", this.state.mix_time_min);
    setVal("sf-press-temp", this.state.press_temp_c);
    setVal("sf-press-bar", this.state.press_pressure_bar);
    setVal("sf-press-time", this.state.press_time_min);
    setVal("sf-mold-l", this.state.mold_l_mm);
    setVal("sf-mold-w", this.state.mold_w_mm);
    setVal("sf-mold-h", this.state.thickness_mm);
    setVal("sf-press-machine", this.state.press_machine_id || "custom");
    setVal("sf-molds-cycle", this.state.molds_per_cycle || 1);
    setVal("sf-cmp-t1", this.state.compare_times_min[0] ?? 14);
    setVal("sf-cmp-t2", this.state.compare_times_min[1] ?? 17);
    setVal("sf-cmp-t3", this.state.compare_times_min[2] ?? 18);

    document.querySelectorAll(".sf-moist-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.moist === this.state.moisture_level);
    });
    document.querySelectorAll(".sf-swatch").forEach((b) => {
      b.classList.toggle("active", b.dataset.color === this.state.pigment_color);
    });
    this.updateLiveEquivalents();
  }

  updateLiveEquivalents() {
    const sbr = Number(this.state.granule_sbr_kg) || 0;
    const epdm = Number(this.state.granule_epdm_kg) || 0;
    const bL = Number(this.state.binder_liters) || 0;
    const bKg = bL * (Number(this.state.binder_density_kg_l) || 1.1);
    const pig = Number(this.state.pigment_kg) || 0;
    const fil = Number(this.state.filler_kg) || 0;
    const total = sbr + epdm + bKg + pig + fil;
    const pct = total > 0 ? (bKg / total) * 100 : 0;
    const eq = document.getElementById("sf-binder-equiv");
    if (eq) eq.textContent = `= ${bKg.toFixed(2)} кг (${pct.toFixed(1)}%)`;
  }

  bindEvents() {
    if (this.bound) return;
    this.bound = true;

    const numFields = [
      ["sf-sbr-kg", "granule_sbr_kg"],
      ["sf-epdm-kg", "granule_epdm_kg"],
      ["sf-binder-l", "binder_liters"],
      ["sf-pigment-kg", "pigment_kg"],
      ["sf-filler-kg", "filler_kg"],
      ["sf-ambient-c", "ambient_temp_c"],
      ["sf-mix-min", "mix_time_min"],
      ["sf-press-temp", "press_temp_c"],
      ["sf-press-bar", "press_pressure_bar"],
      ["sf-press-time", "press_time_min"],
      ["sf-mold-l", "mold_l_mm"],
      ["sf-mold-w", "mold_w_mm"],
      ["sf-mold-h", "thickness_mm"],
      ["sf-molds-cycle", "molds_per_cycle"],
    ];

    for (const [id, key] of numFields) {
      const el = document.getElementById(id);
      if (!el) continue;
      el.addEventListener("input", () => {
        const val = parseFloat(el.value);
        if (!Number.isNaN(val)) {
          this.state[key] = key === "molds_per_cycle" ? Math.max(1, Math.round(val)) : val;
          this.updateLiveEquivalents();
          this.scheduleSimulate();
        }
      });
    }

    const pressSel = document.getElementById("sf-press-machine");
    if (pressSel) {
      pressSel.addEventListener("change", () => {
        this.state.press_machine_id = pressSel.value || "custom";
        this.scheduleSimulate();
      });
    }

    const sizeEl = document.getElementById("sf-granule-size");
    if (sizeEl) {
      sizeEl.addEventListener("change", () => {
        this.state.granule_size_mm = sizeEl.value;
        this.scheduleSimulate();
      });
    }

    const typeEl = document.getElementById("sf-binder-type");
    if (typeEl) {
      typeEl.addEventListener("change", () => {
        this.state.binder_type = typeEl.value;
        this.scheduleSimulate();
      });
    }

    document.querySelectorAll(".sf-moist-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.state.moisture_level = btn.dataset.moist;
        document.querySelectorAll(".sf-moist-btn").forEach((b) => b.classList.toggle("active", b === btn));
        this.scheduleSimulate();
      });
    });

    ["sf-cmp-t1", "sf-cmp-t2", "sf-cmp-t3"].forEach((id, idx) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.addEventListener("input", () => {
        const val = parseFloat(el.value);
        if (!Number.isNaN(val) && val > 0) {
          this.state.compare_times_min[idx] = val;
          this.scheduleSimulate();
        }
      });
    });

    const optBtn = document.getElementById("btn-sf-optimize");
    if (optBtn) {
      optBtn.addEventListener("click", () => this.runOptimize());
    }

    const labBtn = document.getElementById("btn-sf-to-lab");
    if (labBtn) {
      labBtn.addEventListener("click", () => {
        if (this.lastResult && this.lastResult.lab_handoff && this.onOpenInLab) {
          this.onOpenInLab(this.lastResult.lab_handoff);
        }
      });
    }
  }

  scheduleSimulate() {
    clearTimeout(this.debounceTimer);
    this.debounceTimer = setTimeout(() => this.runSimulate(), 90);
  }

  async runSimulate() {
    const reqId = ++this.simSeq;
    const pill = document.getElementById("sf-status-pill");
    if (pill) pill.textContent = "изчисляване...";
    try {
      const res = await this.api("/api/v1/shopfloor/simulate", {
        method: "POST",
        body: JSON.stringify(this.state),
      });
      if (reqId !== this.simSeq) return;
      this.lastResult = res;
      window.__RUBBERLAB_SHOPFLOOR_READY = true;
      window.__RUBBERLAB_SHOPFLOOR_COUNT = (window.__RUBBERLAB_SHOPFLOOR_COUNT || 0) + 1;
      if (pill) pill.textContent = `Сапромат: ${res.sapromat_score}/100`;
      this.renderResult(res);
    } catch (err) {
      if (reqId !== this.simSeq) return;
      if (pill) pill.textContent = "невалиден вход";
      this.showToast(err.message);
    }
  }

  async runOptimize() {
    const btn = document.getElementById("btn-sf-optimize");
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Търсене на оптимална рецепта...";
    }
    try {
      const opt = await this.api("/api/v1/shopfloor/optimize", {
        method: "POST",
        body: JSON.stringify(this.state),
      });
      this.renderOptimizerBanner(opt);
      if (opt.best_recipe && opt.best_recipe.inputs) {
        this.applyOptimizedRecipe(opt.best_recipe.inputs);
      }
      this.showToast(opt.summary_bg || "Намерена е оптимална рецепта!");
    } catch (err) {
      this.showToast(`Оптимизатор: ${err.message}`);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = "Намери перфектната рецепта";
      }
    }
  }

  applyOptimizedRecipe(inp) {
    this.state.binder_liters = inp.binder_liters;
    this.state.press_pressure_bar = inp.press_pressure_bar;
    this.state.press_time_min = inp.press_time_min;
    this.state.press_temp_c = inp.press_temp_c;
    this.syncInputsFromState();
    this.runSimulate();
  }

  renderOptimizerBanner(opt) {
    const box = document.getElementById("sf-opt-banner");
    if (!box) return;
    box.classList.remove("hidden");
    const alts = opt.pareto_alternatives || [];
    box.innerHTML = `
      <div class="sf-opt-head">
        <div>
          <strong>Оптимизатор на рецептура (${esc(opt.profile_name_bg)}):</strong>
          <span>${esc(opt.summary_bg)}</span>
        </div>
        <span class="ep-badge ep-simulated">${opt.feasible_count}/${opt.candidates_evaluated} валидни</span>
      </div>
      <div class="sf-opt-alts">
        ${alts
          .map(
            (a, idx) => `
          <div class="sf-opt-alt-card">
            <div class="sf-opt-alt-title">${esc(a.label_bg)}</div>
            <div class="mono sf-opt-alt-meta">
              ${a.inputs.binder_liters} л биндер · ${Math.round(a.inputs.press_pressure_bar)} bar · ${Math.round(a.inputs.press_time_min)} мин
            </div>
            <div class="sf-opt-alt-foot">
              <span class="mono">Сапромат <strong>${a.sapromat_score}</strong> · <strong>${a.eur_per_piece.toFixed(2)} €</strong>/бр.</span>
              <button type="button" class="btn btn-outline btn-xs sf-apply-alt" data-alt-idx="${idx}">Приложи</button>
            </div>
          </div>
        `
          )
          .join("")}
      </div>
    `;
    box.querySelectorAll(".sf-apply-alt").forEach((b) => {
      b.addEventListener("click", () => {
        const alt = alts[Number(b.dataset.altIdx)];
        if (alt && alt.inputs) this.applyOptimizedRecipe(alt.inputs);
      });
    });
  }

  renderResult(res) {
    this.renderMachineStrip(res);
    this.renderMixerVisual(res);
    this.renderTimeComparison(res);
    this.renderSapromatGrid(res);
    this.renderProductionStrip(res);
  }

  renderMachineStrip(res) {
    const pm = res.press_machine;
    if (!pm) return;
    const strip = document.getElementById("sf-machine-strip");
    const sumEl = document.getElementById("sf-machine-summary");
    const badgeEl = document.getElementById("sf-machine-badge");
    const metaEl = document.getElementById("sf-machine-meta");
    const warnEl = document.getElementById("sf-machine-warn");
    const barEl = document.getElementById("sf-press-bar");

    if (sumEl) sumEl.textContent = pm.summary_bg || pm.name;
    const tone = pm.status === "PASS" ? (pm.machine_id === "custom" ? "ok" : "good") : pm.status === "WARN" ? "warn" : "danger";
    if (strip) strip.className = `sf-machine-strip sf-tone-${tone}`;
    if (badgeEl) {
      badgeEl.textContent = pm.status_bg;
      badgeEl.className = `sf-pill sf-pill-${tone}`;
    }
    if (metaEl) {
      if (pm.machine_id === "custom") {
        metaEl.textContent = `Калъпи/цикъл: ${pm.molds_per_cycle} · Ориентир ток: ${pm.kwh_per_piece} kWh/бр.`;
      } else {
        metaEl.textContent = `Плоча ${pm.useful_l_mm}×${pm.useful_w_mm} мм (отвор ${pm.opening_mm} мм) · ${pm.tonnage_tons} t (${pm.pistons}) · Ток: ${pm.kwh_per_cycle} kWh/цикъл (${pm.kwh_per_piece} kWh/бр.)`;
        if (barEl) barEl.value = String(Math.round(pm.effective_bar));
      }
    }
    if (warnEl) {
      if (pm.warnings_bg && pm.warnings_bg.length) {
        warnEl.textContent = pm.warnings_bg.join(" ");
        warnEl.classList.remove("hidden");
      } else {
        warnEl.textContent = "";
        warnEl.classList.add("hidden");
      }
    }
  }

  renderMixerVisual(res) {
    const svg = document.getElementById("sf-mixer-svg");
    if (!svg) return;
    const rb = res.recipe_breakdown;
    const ms = res.mixer_state;
    const fillPct = ms.fill_pct || 60;
    const drumTop = 26;
    const drumH = 112;
    const fillH = Math.round((drumH * fillPct) / 100);
    const fillY = drumTop + drumH - fillH;

    // Mix color: blend base rubber (dark SBR or lighter EPDM) with pigment
    const epdmShare = rb.rubber_kg > 0 ? rb.epdm_kg / rb.rubber_kg : 0;
    const baseRubber = mixHex("#20262f", "#5b6778", epdmShare);
    const pigStrength = Math.min(0.85, (rb.pigment_kg / Math.max(1, rb.rubber_kg)) * 18.0 + (epdmShare > 0.5 ? 0.55 : 0));
    const mixColor = mixHex(baseRubber, this.state.pigment_color || "#9e3b2b", pigStrength);
    const sheenOpacity = Math.min(0.85, Math.max(0.18, rb.binder_phr / 14.0));

    // Deterministic granule dots inside fill region
    let granules = "";
    for (let i = 0; i < 28; i++) {
      const gx = 54 + ((i * 37) % 192);
      const gy = fillY + 8 + ((i * 23) % Math.max(10, fillH - 14));
      const r = 3 + (i % 3);
      granules += `<circle cx="${gx}" cy="${gy}" r="${r}" fill="${mixColor}" stroke="rgba(255,255,255,${sheenOpacity.toFixed(2)})" stroke-width="0.9" />`;
    }

    svg.innerHTML = `
      <rect x="36" y="18" width="228" height="126" rx="16" fill="#0d1420" stroke="#2a3b52" stroke-width="2.2" />
      <clipPath id="sf-drum-clip">
        <rect x="40" y="22" width="220" height="118" rx="13" />
      </clipPath>
      <g clip-path="url(#sf-drum-clip)">
        <rect x="40" y="${fillY}" width="220" height="${fillH + 6}" fill="${mixColor}" fill-opacity="0.72" />
        ${granules}
        <line x1="150" y1="16" x2="150" y2="128" stroke="#64748b" stroke-width="4" />
        <path d="M98 112 L150 96 L202 112" fill="none" stroke="#94a3b8" stroke-width="4.5" stroke-linecap="round" />
        <path d="M110 74 L150 62 L190 74" fill="none" stroke="#94a3b8" stroke-width="3.5" stroke-linecap="round" />
      </g>
      <text x="150" y="160" text-anchor="middle" fill="#93a7c0" font-size="9.6" font-family="Segoe UI, sans-serif">
        Общо: ${rb.total_batch_kg.toFixed(1)} кг · Биндер: ${rb.binder_wt_pct.toFixed(1)}% (${rb.binder_phr.toFixed(1)} phr) · Филм: ${ms.h_mean_um} µm
      </text>
    `;

    const statusBadge = document.getElementById("sf-mixer-status");
    if (statusBadge) {
      statusBadge.textContent = ms.status.label_bg;
      statusBadge.className = `sf-pill sf-pill-${ms.status.tone}`;
    }

    const potMin = res.cure.pot_life_remaining_min;
    const potText = document.getElementById("sf-potlife-text");
    const potBar = document.getElementById("sf-potlife-bar");
    if (potText) potText.textContent = `${potMin.toFixed(0)} мин оставащо време в кофата`;
    if (potBar) {
      const pct = Math.min(100, Math.max(8, (potMin / 45.0) * 100));
      potBar.style.width = `${pct.toFixed(0)}%`;
      potBar.className = `sf-potlife-fill ${potMin < 14 ? "fill-danger" : potMin < 22 ? "fill-warn" : "fill-good"}`;
    }
  }

  renderTimeComparison(res) {
    const grid = document.getElementById("sf-compare-grid");
    if (!grid) return;
    const items = res.time_comparison || [];
    grid.innerHTML = items
      .map((item) => {
        const v = item.demold_verdict;
        const corePct = item.alpha_core_pct;
        const surfPct = item.alpha_surface_pct;
        const coreColor =
          corePct < 65 ? "#f43f5e" : corePct < 80 ? "#f59e0b" : corePct < 90 ? "#38bdf8" : "#10b981";
        const surfColor = surfPct >= 85 ? "#10b981" : "#38bdf8";
        const hasBlisters = item.gamma_co2 > 0.35;
        const blisterDots = hasBlisters
          ? `<circle cx="24" cy="18" r="2.6" fill="#fde047" opacity="0.85" />
             <circle cx="146" cy="18" r="2.4" fill="#fde047" opacity="0.85" />
             <circle cx="140" cy="31" r="2.6" fill="#fde047" opacity="0.85" />`
          : "";
        return `
          <div class="sf-cmp-card sf-tone-${esc(v.tone)}">
            <div class="sf-cmp-head">
              <span class="mono sf-cmp-time">${item.press_time_min} мин</span>
              <span class="sf-pill sf-pill-${esc(v.tone)}">${esc(v.label_bg)}</span>
            </div>
            <svg class="sf-cross-svg" viewBox="0 0 170 48" aria-label="Разрез на плоча при ${item.press_time_min} мин">
              <rect x="4" y="4" width="162" height="40" rx="6" fill="${surfColor}" fill-opacity="0.32" stroke="${surfColor}" stroke-width="1.5" />
              <rect x="14" y="13" width="142" height="22" rx="4" fill="${coreColor}" fill-opacity="0.52" stroke="${coreColor}" stroke-width="1.2" />
              ${blisterDots}
              <text x="85" y="28" text-anchor="middle" fill="#f8fafc" font-size="11" font-weight="700" font-family="Consolas, monospace">
                Среда: ${corePct.toFixed(0)}% · ${item.core_temp_c.toFixed(0)}°C
              </text>
            </svg>
            <div class="sf-cmp-metrics mono">
              <div><span>Shore A</span><strong>${item.shore_a}</strong></div>
              <div><span>Опън</span><strong>${item.tensile_strength_mpa.toFixed(2)} MPa</strong></div>
              <div><span>HIC</span><strong>${item.hic_critical_fall_m.toFixed(2)} м</strong></div>
            </div>
            <div class="sf-cmp-advice">${esc(v.advice_bg)}</div>
          </div>
        `;
      })
      .join("");
  }

  renderSapromatGrid(res) {
    const grid = document.getElementById("sf-sapromat-grid");
    if (!grid) return;
    const evals = res.evaluations || {};
    const order = [
      "shore_a",
      "tensile_strength_mpa",
      "elongation_break_pct",
      "tear_strength_n_mm",
      "E_eff_mpa",
      "compression_stress_25_kpa",
      "hic_critical_fall_m",
      "water_permeability_mm_s",
    ];
    grid.innerHTML = order
      .filter((k) => evals[k])
      .map((k) => {
        const ev = evals[k];
        const tone = ev.status === "PASS" ? "good" : ev.status === "WARN" ? "warn" : "danger";
        const targetText =
          ev.min != null && ev.max != null
            ? `Цел: ${ev.min}–${ev.max} ${ev.unit}`
            : ev.min != null
              ? `Цел: >= ${ev.min} ${ev.unit}`
              : `Цел: <= ${ev.max} ${ev.unit}`;
        return `
          <div class="sf-sap-card sf-tone-${tone}">
            <div class="sf-sap-head">
              <span class="sf-sap-label">${esc(ev.label_bg)}</span>
              <span class="sf-pill sf-pill-${tone}">${esc(ev.status_bg)}</span>
            </div>
            <div class="sf-sap-val mono">${ev.value} <span class="sf-sap-unit">${esc(ev.unit)}</span></div>
            <div class="sf-sap-target muted">${esc(targetText)}</div>
          </div>
        `;
      })
      .join("");

    const scoreEl = document.getElementById("sf-sapromat-score");
    if (scoreEl) scoreEl.textContent = `${res.sapromat_score} / 100`;

    const ravEl = document.getElementById("sf-raveling-badge");
    if (ravEl) {
      const r = res.sapromat.raveling_risk;
      const tone = r === "LOW" ? "good" : r === "MEDIUM" ? "warn" : "danger";
      ravEl.textContent = `Риск от ронене: ${res.sapromat.raveling_bg}`;
      ravEl.className = `sf-pill sf-pill-${tone}`;
    }

    const verdictEl = document.getElementById("sf-demold-badge");
    if (verdictEl) {
      verdictEl.textContent = `Преса (${res.inputs.press_time_min} мин): ${res.demold_verdict.label_bg}`;
      verdictEl.className = `sf-pill sf-pill-${res.demold_verdict.tone}`;
    }
  }

  renderProductionStrip(res) {
    const p = res.production;
    const s = res.sapromat;
    const set = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.textContent = val;
    };
    set("sf-prod-pieces", `${p.pieces_per_batch.toFixed(1)} бр. (${p.full_pieces_per_batch} цели)`);
    set("sf-prod-weight", `${p.piece_weight_kg.toFixed(2)} кг`);
    set("sf-prod-density", `${s.rho_compacted_kg_m3.toFixed(0)} кг/м³ (${s.open_porosity_pct.toFixed(0)}% пори)`);
    set("sf-prod-cost", `${p.eur_per_piece.toFixed(2)} EUR/бр.`);
  }
}
