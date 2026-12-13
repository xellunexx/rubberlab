/**
 * RUBBERLAB 2D Interactive Process Canvas (Mixer -> Wetting -> Press Thermal Cutaway)
 * Pure Canvas2D fallback & Slice 1 interactive lab schematic. Zero external dependencies.
 */
(function (global) {
  "use strict";

  function tempToColor(tempC) {
    const t = Math.max(10, Math.min(160, Number(tempC) || 20));
    const norm = (t - 10) / 150;
    const r = Math.round(36 + norm * 212);
    const g = Math.round(130 - Math.abs(norm - 0.45) * 90);
    const b = Math.round(230 - norm * 195);
    return `rgb(${r}, ${g}, ${b})`;
  }

  function renderProcess2D(canvas, state, metrics) {
    if (!canvas || !canvas.getContext) return;
    const ctx = canvas.getContext("2d");
    const w = canvas.width;
    const h = canvas.height;

    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = "#070b11";
    ctx.fillRect(0, 0, w, h);

    // Subtle engineering grid
    ctx.strokeStyle = "rgba(34, 48, 68, 0.45)";
    ctx.lineWidth = 1;
    for (let x = 0; x < w; x += 30) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, h);
      ctx.stroke();
    }
    for (let y = 0; y < h; y += 30) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }

    // Station 1: Mixer Drum (left)
    const sx1 = 22, sy1 = 36, sw1 = 240, sh1 = 178;
    ctx.fillStyle = "#111824";
    ctx.strokeStyle = "#2b3e57";
    ctx.lineWidth = 1.5;
    ctx.fillRect(sx1, sy1, sw1, sh1);
    ctx.strokeRect(sx1, sy1, sw1, sh1);

    ctx.fillStyle = "#93a7c0";
    ctx.font = "bold 11px Consolas, monospace";
    ctx.fillText("01 · МИКСЕР (" + state.rpm + " RPM)", sx1 + 10, sy1 + 18);

    // Granules colored by EPDM / SBR ratio + PU halo
    const epdmFrac = state.epdmShare / 100;
    const puHalo = Math.min(3.5, Math.max(0.8, state.puPct / 4.5));
    for (let i = 0; i < 42; i++) {
      const col = i % 7;
      const row = Math.floor(i / 7);
      const gx = sx1 + 26 + col * 31 + ((row % 2) * 8);
      const gy = sy1 + 48 + row * 20;
      const isEpdm = (i / 42) < epdmFrac;
      ctx.beginPath();
      ctx.arc(gx, gy, 5.5 + puHalo, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(245, 158, 11, 0.35)";
      ctx.fill();
      ctx.beginPath();
      ctx.arc(gx, gy, 5.2, 0, Math.PI * 2);
      ctx.fillStyle = isEpdm ? "#38bdf8" : "#818cf8";
      ctx.fill();
    }
    ctx.fillStyle = "#fcd34d";
    ctx.font = "11px Consolas, monospace";
    ctx.fillText("Филм PU: ~" + metrics.filmUm.toFixed(0) + " µm (ИЛЮСТР.)", sx1 + 10, sy1 + sh1 - 10);

    // Arrow 1 -> 2
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(sx1 + sw1 + 8, sy1 + sh1 / 2);
    ctx.lineTo(sx1 + sw1 + 36, sy1 + sh1 / 2);
    ctx.stroke();

    // Station 2: Heated Press & Mould Thermal Cutaway (center)
    const sx2 = 304, sy2 = 36, sw2 = 285, sh2 = 178;
    ctx.fillStyle = "#111824";
    ctx.strokeStyle = "#2b3e57";
    ctx.lineWidth = 1.5;
    ctx.fillRect(sx2, sy2, sw2, sh2);
    ctx.strokeRect(sx2, sy2, sw2, sh2);

    ctx.fillStyle = "#93a7c0";
    ctx.font = "bold 11px Consolas, monospace";
    ctx.fillText("02 · ПРЕСА (" + state.platenTemp + "°C · " + metrics.tileMPa.toFixed(2) + " MPa)", sx2 + 10, sy2 + 18);

    // Upper heated platen
    ctx.fillStyle = tempToColor(state.platenTemp);
    ctx.fillRect(sx2 + 26, sy2 + 34, sw2 - 52, 18);
    // Compressed rubber slab with vertical surface->core->surface thermal gradient
    const slabY = sy2 + 56;
    const slabH = Math.max(36, Math.min(72, state.thickness * 0.9));
    const grad = ctx.createLinearGradient(0, slabY, 0, slabY + slabH);
    grad.addColorStop(0, tempToColor(metrics.surfaceTempC));
    grad.addColorStop(0.5, tempToColor(metrics.coreTempC));
    grad.addColorStop(1, tempToColor(metrics.surfaceTempC));
    ctx.fillStyle = grad;
    ctx.fillRect(sx2 + 32, slabY, sw2 - 64, slabH);
    ctx.strokeStyle = "#e2e8f0";
    ctx.lineWidth = 1;
    ctx.strokeRect(sx2 + 32, slabY, sw2 - 64, slabH);

    // CO2 micro-bubbles strictly mapped to moisture/CO2 risk
    if (metrics.co2Risk !== "LOW") {
      const bubbleCount = metrics.co2Risk === "CRITICAL" ? 16 : 6;
      ctx.strokeStyle = metrics.co2Risk === "CRITICAL" ? "#fda4af" : "#fde68a";
      for (let b = 0; b < bubbleCount; b++) {
        const bx = sx2 + 44 + ((b * 37) % (sw2 - 88));
        const by = slabY + 10 + ((b * 19) % Math.max(12, slabH - 18));
        ctx.beginPath();
        ctx.arc(bx, by, metrics.co2Risk === "CRITICAL" ? 4.2 : 2.8, 0, Math.PI * 2);
        ctx.stroke();
      }
    }

    // Lower heated platen
    ctx.fillStyle = tempToColor(state.platenTemp);
    ctx.fillRect(sx2 + 26, slabY + slabH + 4, sw2 - 52, 18);

    ctx.fillStyle = "#e2e8f0";
    ctx.font = "11px Consolas, monospace";
    ctx.fillText(
      "Повърхност: " + metrics.surfaceTempC.toFixed(0) + "°C | Ядро: " + metrics.coreTempC.toFixed(0) + "°C",
      sx2 + 10,
      sy2 + sh2 - 10
    );

    // Arrow 2 -> 3
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(sx2 + sw2 + 8, sy2 + sh2 / 2);
    ctx.lineTo(sx2 + sw2 + 36, sy2 + sh2 / 2);
    ctx.stroke();

    // Station 3: Core Cure Gauge & Specimen (right)
    const sx3 = 632, sy3 = 36, sw3 = 246, sh3 = 178;
    ctx.fillStyle = "#111824";
    ctx.strokeStyle = "#2b3e57";
    ctx.lineWidth = 1.5;
    ctx.fillRect(sx3, sy3, sw3, sh3);
    ctx.strokeRect(sx3, sy3, sw3, sh3);

    ctx.fillStyle = "#93a7c0";
    ctx.font = "bold 11px Consolas, monospace";
    ctx.fillText("03 · ЯДРО / ДЕМОНТАЖ (" + state.thickness + " mm)", sx3 + 10, sy3 + 18);

    // Cure progress bars: Surface vs Core
    const drawBar = (yPos, label, pct, color) => {
      ctx.fillStyle = "#cbd5e1";
      ctx.font = "11px Consolas, monospace";
      ctx.fillText(label + ": " + pct.toFixed(0) + "%", sx3 + 14, yPos);
      ctx.fillStyle = "#1e293b";
      ctx.fillRect(sx3 + 14, yPos + 6, sw3 - 28, 14);
      ctx.fillStyle = color;
      ctx.fillRect(sx3 + 14, yPos + 6, ((sw3 - 28) * Math.max(0, Math.min(100, pct))) / 100, 14);
    };
    drawBar(sy3 + 48, "Повърхност α", metrics.surfaceCurePct, "#38bdf8");
    drawBar(sy3 + 96, "Ядро α", metrics.coreCurePct, metrics.coreCurePct >= 85 ? "#10b981" : "#f59e0b");

    ctx.fillStyle = metrics.co2Risk === "CRITICAL" ? "#fda4af" : "#a7f3d0";
    ctx.font = "bold 11px Consolas, monospace";
    ctx.fillText("CO2 риск: " + metrics.co2LabelBg, sx3 + 14, sy3 + 150);
    ctx.fillStyle = "#93a7c0";
    ctx.font = "10.5px Consolas, monospace";
    ctx.fillText("Демонтаж след ~" + metrics.demouldMin.toFixed(0) + " мин (ИЛЮСТР.)", sx3 + 14, sy3 + 168);
  }

  global.RubberlabProcess2D = { renderProcess2D: renderProcess2D };
})(window);
