/**
 * RUBBERLAB — Linked Real-Time 2D Engineering Charts (Pure SVG, Zero External Chart CDN)
 * 1. Cure & Pot-Life Plot: alpha(t) + log viscosity eta(t) + ghost baseline curves
 * 2. 6-Layer Thermal History Plot: T_setpoint, T_platen, T_mould, T_surface, T_core
 * 3. Coating & CO2 Hazard Panel: h_mean +- sigma_h, binder-to-void fill %, CO2 gauge
 */

function polylinePath(xs, ys, xMin, xMax, yMin, yMax, padL, padR, padT, padB, W, H) {
  if (!xs.length || !ys.length) return "";
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const xSpan = Math.max(1e-9, xMax - xMin);
  const ySpan = Math.max(1e-9, yMax - yMin);
  return xs
    .map((x, i) => {
      const px = padL + ((x - xMin) / xSpan) * plotW;
      const py = padT + (1 - Math.max(0, Math.min(1, (ys[i] - yMin) / ySpan))) * plotH;
      return `${i === 0 ? "M" : "L"}${px.toFixed(1)},${py.toFixed(1)}`;
    })
    .join(" ");
}

function renderGrid(W, H, padL, padR, padT, padB, yTicks, xMaxMin, xUnit) {
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  let out = `<rect x="${padL}" y="${padT}" width="${plotW}" height="${plotH}" fill="#070b11" stroke="#223044" stroke-width="1" rx="4"/>`;
  for (let i = 0; i < yTicks.length; i++) {
    const frac = i / Math.max(1, yTicks.length - 1);
    const y = padT + (1 - frac) * plotH;
    out += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="#1b2636" stroke-width="1"/>`;
    out += `<text x="${padL - 6}" y="${(y + 3.5).toFixed(1)}" fill="#93a7c0" font-size="10" font-family="Consolas,monospace" text-anchor="end">${yTicks[i]}</text>`;
  }
  const xSteps = 4;
  for (let i = 0; i <= xSteps; i++) {
    const frac = i / xSteps;
    const x = padL + frac * plotW;
    const val = (frac * xMaxMin).toFixed(0);
    out += `<line x1="${x.toFixed(1)}" y1="${padT}" x2="${x.toFixed(1)}" y2="${H - padB}" stroke="#151f2d" stroke-width="1"/>`;
    out += `<text x="${x.toFixed(1)}" y="${H - 6}" fill="#93a7c0" font-size="10" font-family="Consolas,monospace" text-anchor="middle">${val} ${xUnit}</text>`;
  }
  return out;
}

export function renderCurePotLifeChart(svgEl, liveSim, baseSim, liveMetrics, baseMetrics) {
  if (!svgEl) return;
  const W = 440;
  const H = 200;
  const padL = 42;
  const padR = 46;
  const padT = 18;
  const padB = 24;

  const cure = liveSim?.outputs?.stages?.cure_kinetics?.outputs;
  const baseCure = baseSim?.outputs?.stages?.cure_kinetics?.outputs;

  let timeMin = [];
  let alphaPct = [];
  let surfAlphaPct = null;
  let logEta = null;
  let potLifeMin = liveMetrics?.potLifeMin ?? null;
  let tGelMin = liveMetrics?.tGelMin ?? null;

  if (cure && Array.isArray(cure.time_s) && cure.time_s.length > 1) {
    timeMin = cure.time_s.map((t) => t / 60);
    alphaPct = (cure.core_alpha_series || cure.alpha || []).map((a) => a * 100);
    if (Array.isArray(cure.surface_alpha_series)) {
      surfAlphaPct = cure.surface_alpha_series.map((a) => a * 100);
    }
    if (Array.isArray(cure.viscosity_pa_s)) {
      logEta = cure.viscosity_pa_s.map((v) => Math.log10(Math.max(1, v * 1000))); // mPa*s log10
    }
    if (cure.pot_life_s != null) potLifeMin = cure.pot_life_s / 60;
    if (cure.gel_time_s != null) tGelMin = cure.gel_time_s / 60;
  } else {
    const dur = Math.max(5, Number(liveMetrics?.pressTime || 18));
    for (let i = 0; i <= 24; i++) {
      const t = (dur * i) / 24;
      timeMin.push(t);
      alphaPct.push(Math.min(99, (liveMetrics?.coreCurePct || 75) * (1 - Math.exp((-2.8 * t) / dur))));
    }
  }

  const xMax = Math.max(5, timeMin[timeMin.length - 1] || 15);
  let svg = renderGrid(W, H, padL, padR, padT, padB, ["0%", "25%", "50%", "75%", "100%"], xMax, "мин");

  // Ghost baseline curve when Baseline vs Change differs
  const hasGhost =
    baseCure &&
    Array.isArray(baseCure.time_s) &&
    baseCure.time_s.length > 1 &&
    (Math.abs((liveMetrics?.coreCurePct || 0) - (baseMetrics?.coreCurePct || 0)) > 0.2 ||
      Math.abs((liveMetrics?.tGelMin || 0) - (baseMetrics?.tGelMin || 0)) > 0.05 ||
      Math.abs((liveMetrics?.surfaceTempC || 0) - (baseMetrics?.surfaceTempC || 0)) > 0.5);

  if (hasGhost) {
    const bTime = baseCure.time_s.map((t) => t / 60);
    const bAlpha = (baseCure.core_alpha_series || baseCure.alpha || []).map((a) => a * 100);
    const gPath = polylinePath(bTime, bAlpha, 0, xMax, 0, 100, padL, padR, padT, padB, W, H);
    svg += `<path class="ghost-curve" d="${gPath}" fill="none" stroke="#94a3b8" stroke-width="1.8" stroke-dasharray="5 4" opacity="0.55"/>`;
  }

  // Surface alpha (for 1K moisture cure lag visibility)
  if (surfAlphaPct) {
    const sPath = polylinePath(timeMin, surfAlphaPct, 0, xMax, 0, 100, padL, padR, padT, padB, W, H);
    svg += `<path d="${sPath}" fill="none" stroke="#38bdf8" stroke-width="1.6" stroke-dasharray="3 2" opacity="0.8"/>`;
  }

  // Core / primary conversion alpha(t)
  const aPath = polylinePath(timeMin, alphaPct, 0, xMax, 0, 100, padL, padR, padT, padB, W, H);
  svg += `<path d="${aPath}" fill="none" stroke="#10b981" stroke-width="2.4"/>`;

  // Log viscosity eta(t) on secondary axis (log10 mPa*s in [2.5, 6.5])
  if (logEta) {
    const ePath = polylinePath(timeMin, logEta, 0, xMax, 2.5, 6.5, padL, padR, padT, padB, W, H);
    svg += `<path d="${ePath}" fill="none" stroke="#f59e0b" stroke-width="2.0"/>`;
    // Horizontal pot-life viscosity limit (50,000 mPa*s => log10 = 4.70)
    const yPot = padT + (1 - (4.7 - 2.5) / 4.0) * (H - padT - padB);
    svg += `<line x1="${padL}" y1="${yPot.toFixed(1)}" x2="${W - padR}" y2="${yPot.toFixed(1)}" stroke="#f59e0b" stroke-width="1" stroke-dasharray="4 3" opacity="0.7"/>`;
    svg += `<text x="${W - padR + 4}" y="${(yPot + 3).toFixed(1)}" fill="#fcd34d" font-size="9.5" font-family="Consolas,monospace">η_max</text>`;
  }

  // Vertical t_gel marker
  if (tGelMin != null && tGelMin > 0 && tGelMin <= xMax) {
    const xGel = padL + (tGelMin / xMax) * (W - padL - padR);
    svg += `<line x1="${xGel.toFixed(1)}" y1="${padT}" x2="${xGel.toFixed(1)}" y2="${H - padB}" stroke="#f43f5e" stroke-width="1.4" stroke-dasharray="3 3"/>`;
    svg += `<text x="${Math.min(W - padR - 4, xGel + 4).toFixed(1)}" y="${padT + 12}" fill="#fda4af" font-size="9.5" font-family="Consolas,monospace">t_gel ${tGelMin.toFixed(1)}m</text>`;
  }

  // Legend
  svg += `<text x="${padL + 6}" y="12" fill="#6ee7b7" font-size="10" font-family="Consolas,monospace">■ α(t) Ядро</text>`;
  if (surfAlphaPct) {
    svg += `<text x="${padL + 90}" y="12" fill="#7dd3fc" font-size="10" font-family="Consolas,monospace">┄ α(t) Пов.</text>`;
  } else if (logEta) {
    svg += `<text x="${padL + 90}" y="12" fill="#fcd34d" font-size="10" font-family="Consolas,monospace">■ log η(t)</text>`;
  }
  if (hasGhost) {
    svg += `<text x="${W - padR - 4}" y="12" fill="#94a3b8" font-size="10" font-family="Consolas,monospace" text-anchor="end">┄ База</text>`;
  }

  svgEl.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svgEl.innerHTML = svg;
}

export function renderThermalHistoryChart(svgEl, liveSim, baseSim, liveState) {
  if (!svgEl) return;
  const W = 440;
  const H = 200;
  const padL = 42;
  const padR = 16;
  const padT = 18;
  const padB = 24;

  const therm = liveSim?.outputs?.stages?.thermal_press?.outputs;
  const temps = therm?.temperatures;
  const timeMin = Array.isArray(therm?.time_s) && therm.time_s.length > 1
    ? therm.time_s.map((t) => t / 60)
    : [0, 5, 10, 15, 20];

  const xMax = Math.max(5, timeMin[timeMin.length - 1] || 15);
  const tSet = Number(temps?.heater_setpoint_C ?? ((liveState?.platenTemp || 60) + 5));
  const tPlaten = temps?.platen_temp_C || timeMin.map(() => liveState?.platenTemp || 60);
  const tMould = temps?.mould_wall_temp_C || tPlaten.map((v) => v - 4);
  const tSurf = temps?.product_surface_temp_C || timeMin.map((_, i) => 22 + ((liveState?.platenTemp || 60) - 22) * (i / (timeMin.length - 1)));
  const tCore = temps?.product_core_temp_C || timeMin.map((_, i) => 22 + ((liveState?.platenTemp || 60) - 22) * 0.65 * (i / (timeMin.length - 1)));

  const yMax = Math.max(100, Math.ceil((Math.max(tSet, ...tPlaten) + 15) / 20) * 20);
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => `${Math.round(f * yMax)}°`);

  let svg = renderGrid(W, H, padL, padR, padT, padB, yTicks, xMax, "мин");

  // Shaded thermal lag band between Surface and Core
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const topPts = timeMin.map((x, i) => {
    const px = padL + (x / xMax) * plotW;
    const py = padT + (1 - Math.min(1, Math.max(0, tSurf[i] / yMax))) * plotH;
    return `${px.toFixed(1)},${py.toFixed(1)}`;
  });
  const botPts = timeMin
    .map((x, i) => {
      const px = padL + (x / xMax) * plotW;
      const py = padT + (1 - Math.min(1, Math.max(0, tCore[i] / yMax))) * plotH;
      return `${px.toFixed(1)},${py.toFixed(1)}`;
    })
    .reverse();
  svg += `<polygon points="${topPts.concat(botPts).join(" ")}" fill="rgba(56, 189, 248, 0.14)"/>`;

  // Setpoint dashed line
  const ySet = padT + (1 - Math.min(1, tSet / yMax)) * plotH;
  svg += `<line x1="${padL}" y1="${ySet.toFixed(1)}" x2="${W - padR}" y2="${ySet.toFixed(1)}" stroke="#f43f5e" stroke-width="1.2" stroke-dasharray="4 3"/>`;

  const pPlaten = polylinePath(timeMin, tPlaten, 0, xMax, 0, yMax, padL, padR, padT, padB, W, H);
  const pMould = polylinePath(timeMin, tMould, 0, xMax, 0, yMax, padL, padR, padT, padB, W, H);
  const pSurf = polylinePath(timeMin, tSurf, 0, xMax, 0, yMax, padL, padR, padT, padB, W, H);
  const pCore = polylinePath(timeMin, tCore, 0, xMax, 0, yMax, padL, padR, padT, padB, W, H);

  svg += `<path d="${pPlaten}" fill="none" stroke="#fb923c" stroke-width="1.8"/>`;
  svg += `<path d="${pMould}" fill="none" stroke="#facc15" stroke-width="1.6" stroke-dasharray="4 2"/>`;
  svg += `<path d="${pSurf}" fill="none" stroke="#38bdf8" stroke-width="2.1"/>`;
  svg += `<path d="${pCore}" fill="none" stroke="#10b981" stroke-width="2.4"/>`;

  // Legend
  svg += `<text x="${padL + 4}" y="12" fill="#fda4af" font-size="9.5" font-family="Consolas,monospace">┄ Зад.</text>`;
  svg += `<text x="${padL + 56}" y="12" fill="#fb923c" font-size="9.5" font-family="Consolas,monospace">■ Плоча</text>`;
  svg += `<text x="${padL + 116}" y="12" fill="#facc15" font-size="9.5" font-family="Consolas,monospace">┄ Матр.</text>`;
  svg += `<text x="${padL + 178}" y="12" fill="#7dd3fc" font-size="9.5" font-family="Consolas,monospace">■ Пов.</text>`;
  svg += `<text x="${padL + 228}" y="12" fill="#6ee7b7" font-size="9.5" font-family="Consolas,monospace">■ Ядро</text>`;

  svgEl.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svgEl.innerHTML = svg;
}

export function renderCoatingCo2Panel(svgEl, liveSim, liveMetrics) {
  if (!svgEl) return;
  const W = 440;
  const H = 135;

  const coat = liveSim?.outputs?.stages?.coating?.outputs;
  const bed = liveSim?.outputs?.stages?.bed_balance?.outputs;
  const cure = liveSim?.outputs?.stages?.cure_kinetics?.outputs;

  const hMean = Number(coat?.h_mean_um ?? liveMetrics?.filmUm ?? 120);
  const hSigma = Number(coat?.h_mean_sigma_um ?? hMean * 0.14);
  const fillPct = Math.min(100, Math.max(0, Number(bed?.binder_to_void_fill_ratio ?? 0.28) * 100));
  const gamma = Number(cure?.co2_hazard?.gamma_co2 ?? (liveMetrics?.co2Risk === "CRITICAL" ? 1.8 : liveMetrics?.co2Risk === "ELEVATED" ? 0.65 : 0.18));
  const risk = String(cure?.co2_hazard?.risk_level || liveMetrics?.co2Risk || "LOW");

  const filmNorm = Math.min(1, hMean / 300);
  const filmLow = Math.max(0, (hMean - hSigma) / 300);
  const filmHigh = Math.min(1, (hMean + hSigma) / 300);
  const barX = 14;
  const barW = 240;

  const riskColor = risk.includes("CRITICAL") ? "#f43f5e" : risk === "ELEVATED" ? "#f59e0b" : "#10b981";
  const gaugeNorm = Math.min(1, gamma / 2.0);
  const angle = Math.PI * (1 - gaugeNorm);
  const cx = 352;
  const cy = 96;
  const r = 52;
  const nx = cx + Math.cos(angle) * (r - 8);
  const ny = cy - Math.sin(angle) * (r - 8);

  svgEl.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svgEl.innerHTML = `
    <rect x="0" y="0" width="${W}" height="${H}" fill="#070b11" rx="6"/>
    <!-- Film Thickness h_mean +- sigma_h -->
    <text x="${barX}" y="22" fill="#cbd5e1" font-size="11" font-family="Consolas,monospace">Филм смола h_mean: ${hMean.toFixed(1)} ± ${hSigma.toFixed(1)} µm</text>
    <rect x="${barX}" y="30" width="${barW}" height="14" fill="#172130" rx="4"/>
    <rect x="${barX}" y="30" width="${(barW * filmNorm).toFixed(1)}" height="14" fill="#f59e0b" rx="4"/>
    <line x1="${(barX + barW * filmLow).toFixed(1)}" y1="27" x2="${(barX + barW * filmHigh).toFixed(1)}" y2="27" stroke="#fde68a" stroke-width="2"/>

    <!-- Binder-to-Void Fill Ratio -->
    <text x="${barX}" y="72" fill="#cbd5e1" font-size="11" font-family="Consolas,monospace">Запълване на порите (V_b / V_void): ${fillPct.toFixed(1)}%</text>
    <rect x="${barX}" y="80" width="${barW}" height="14" fill="#172130" rx="4"/>
    <rect x="${barX}" y="80" width="${(barW * (fillPct / 100)).toFixed(1)}" height="14" fill="#38bdf8" rx="4"/>
    <text x="${barX}" y="116" fill="#93a7c0" font-size="10" font-family="Consolas,monospace">Средна оценка (не доказва пълно омокряне)</text>

    <!-- CO2 Expansion Ratio Gauge -->
    <text x="${cx}" y="22" fill="#cbd5e1" font-size="11" font-family="Consolas,monospace" text-anchor="middle">CO2 Γ_CO2 Газ/Смола</text>
    <path d="M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}" fill="none" stroke="#1e293b" stroke-width="11" stroke-linecap="round"/>
    <path d="M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}" fill="none" stroke="${riskColor}" stroke-width="11" stroke-linecap="round" stroke-dasharray="${(Math.PI * r * gaugeNorm).toFixed(1)} 200"/>
    <line x1="${cx}" y1="${cy}" x2="${nx.toFixed(1)}" y2="${ny.toFixed(1)}" stroke="#f8fafc" stroke-width="2.2" stroke-linecap="round"/>
    <circle cx="${cx}" cy="${cy}" r="4.5" fill="#f8fafc"/>
    <text x="${cx}" y="${cy + 20}" fill="${riskColor}" font-size="11.5" font-weight="bold" font-family="Consolas,monospace" text-anchor="middle">${gamma.toFixed(2)}x · ${risk.replace("_BLISTER_RISK", "")}</text>
  `;
}
