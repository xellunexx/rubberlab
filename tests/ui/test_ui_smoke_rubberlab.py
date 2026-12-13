"""Playwright Python UI Smoke & Visual Verification Gate for RUBBERLAB Slice 4 (P4-3D-Twin).

Verifies:
- 100% offline execution (zero external CDN requests, vendored Three.js v0.170.0 HTTP 200)
- Zero console errors and zero uncaught page errors
- Non-blank WebGL 3D Digital Twin canvas + measurable pixel delta across 4 stations
  (mixer -> coating -> press -> specimen)
- Linked 2D SVG engineering charts (cure/pot-life with ghost curves, 6-layer thermal,
  coating & CO2 hazard gauge) with non-zero bounding boxes
- Live What-If slider -> /api/v1/simulations (COUPLED_PROCESS_PIPELINE) + "База vs Промяна" delta
- Operating Mode switch EXPLORATION <-> ENGINEERING visibly updating banner & epistemic badges
- Clickable PubChem CID + OpenAlex DOI provenance drawer
- Seamless Canvas2D fallback on ?renderer=2d (sole renderer, never both WebGL + 2D)
- Zero horizontal overflow at 1440x900 and 1280x800
- Captures PNG screenshots into --out-dir for visual inspection.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

# Ensure repo root is importable when run as a script
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402

from rubberlab.store import sqlite_store  # noqa: E402
from rubberlab.web.server import create_server  # noqa: E402


STATIC_DIR = REPO_ROOT / "rubberlab" / "web" / "static"
FORBIDDEN_CDN_RE = re.compile(
    r"https?://(?:cdn\.jsdelivr\.net|unpkg\.com|cdnjs\.cloudflare\.com|fonts\.googleapis\.com|fonts\.gstatic\.com)",
    re.IGNORECASE,
)


def _assert_offline_static_assets(base_url: str) -> None:
    vendor_dir = STATIC_DIR / "vendor" / "three"
    for fname in ("three.module.min.js", "OrbitControls.js", "LICENSE"):
        fpath = vendor_dir / fname
        assert fpath.is_file() and fpath.stat().st_size > 100, f"Missing vendored Three.js file: {fpath}"
        with urlopen(f"{base_url}/static/vendor/three/{fname}", timeout=10) as resp:
            assert resp.status == 200, f"Expected HTTP 200 for {fname}, got {resp.status}"

    for asset in STATIC_DIR.rglob("*"):
        if not asset.is_file():
            continue
        if asset.suffix.lower() not in (".html", ".css", ".js", ".mjs"):
            continue
        if "vendor" in asset.parts:
            continue
        text = asset.read_text(encoding="utf-8", errors="ignore")
        m = FORBIDDEN_CDN_RE.search(text)
        assert m is None, f"Runtime CDN URL found in {asset}: {m.group(0)}"
        assert "jarvis" not in text.lower(), f"Forbidden Jarvis reference found in {asset}"


def _sample_webgl_canvas_signature(page) -> dict:
    """Capture canvas pixel stats via toDataURL / 2D copy so we can verify non-blank + station delta."""
    return page.evaluate(
        """() => {
          const canvas = document.querySelector('#twin-viewport canvas');
          if (!canvas) return { exists: false };
          const w = canvas.width;
          const h = canvas.height;
          if (!w || !h) return { exists: true, w, h, nonBlank: false, sample: [] };
          const tmp = document.createElement('canvas');
          tmp.width = 64;
          tmp.height = 40;
          const ctx = tmp.getContext('2d');
          ctx.drawImage(canvas, 0, 0, 64, 40);
          const data = ctx.getImageData(0, 0, 64, 40).data;
          let rSum = 0, gSum = 0, bSum = 0, distinct = new Set();
          const sample = [];
          for (let i = 0; i < data.length; i += 16) {
            const r = data[i], g = data[i + 1], b = data[i + 2];
            rSum += r; gSum += g; bSum += b;
            distinct.add((r >> 3) * 1024 + (g >> 3) * 32 + (b >> 3));
            sample.push(r, g, b);
          }
          return {
            exists: true,
            w,
            h,
            distinctBuckets: distinct.size,
            meanRgb: [rSum / (data.length / 16), gSum / (data.length / 16), bSum / (data.length / 16)],
            sample,
          };
        }"""
    )


def _pixel_delta(sig_a: dict, sig_b: dict) -> float:
    sa = sig_a.get("sample") or []
    sb = sig_b.get("sample") or []
    n = min(len(sa), len(sb))
    if n == 0:
        return 0.0
    total = sum(abs(sa[i] - sb[i]) for i in range(n))
    return total / n


def run_ui_smoke(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_str:
        db_path = Path(tmp_str) / "ui_smoke.db"
        sqlite_store.init_db(db_path)
        sqlite_store.seed_scientific_references(db_path)

        server = create_server(db_path, host="127.0.0.1", port=0)
        port = server.server_address[1]
        base_url = f"http://127.0.0.1:{port}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            _assert_offline_static_assets(base_url)

            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True,
                    args=[
                        "--use-gl=angle",
                        "--use-angle=swiftshader",
                        "--enable-webgl",
                        "--ignore-gpu-blocklist",
                    ],
                )
                try:
                    context = browser.new_context(viewport={"width": 1440, "height": 900})
                    page = context.new_page()

                    console_errors: list[str] = []
                    page_errors: list[str] = []
                    external_requests: list[str] = []
                    sim_posts: list[int] = []

                    page.on(
                        "console",
                        lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
                    )
                    page.on("pageerror", lambda err: page_errors.append(str(err)))

                    def _on_request(req):
                        u = urlparse(req.url)
                        if u.scheme in ("http", "https") and u.hostname not in ("127.0.0.1", "localhost"):
                            external_requests.append(req.url)

                    def _on_response(resp):
                        if "/api/v1/simulations" in resp.url and resp.request.method == "POST":
                            sim_posts.append(resp.status)

                    page.on("request", _on_request)
                    page.on("response", _on_response)

                    # 0. Slice 6: Default / renders Bulgarian Shop-Floor Mixer/Press Workbench (Цех / Смесител)
                    page.goto(base_url + "/", wait_until="networkidle", timeout=15000)
                    page.wait_for_function(
                        "() => window.__RUBBERLAB_SHOPFLOOR_READY === true && document.querySelector('#tab-shopfloor').classList.contains('active')",
                        timeout=12000,
                    )
                    assert page.locator(".sf-profile-card").count() == 6, "Expected 6 Innoflex product profile cards"
                    assert page.locator("#sf-compare-grid .sf-cmp-card").count() == 3, "Expected 3 press-time comparison cards (14/17/18 min)"
                    assert page.locator("#sf-sapromat-grid .sf-sap-card").count() == 8, "Expected 8 Sapromat indicator cards"
                    mixer_bbox = page.locator("#sf-mixer-svg").bounding_box()
                    assert mixer_bbox and mixer_bbox["width"] > 150 and mixer_bbox["height"] > 80, (
                        f"Shopfloor mixer SVG invalid bbox: {mixer_bbox}"
                    )
                    ov_sf_1440 = page.evaluate(
                        "() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })"
                    )
                    assert ov_sf_1440["sw"] <= ov_sf_1440["cw"] + 1, (
                        f"Horizontal overflow on Shopfloor at 1440x900: {ov_sf_1440}"
                    )

                    # Live kg/L update in mixer
                    prev_sf = page.evaluate("() => window.__RUBBERLAB_SHOPFLOOR_COUNT || 0")
                    page.locator("#sf-binder-l").fill("7.4")
                    page.locator("#sf-binder-l").dispatch_event("input")
                    page.wait_for_function(
                        "(prev) => (window.__RUBBERLAB_SHOPFLOOR_COUNT || 0) > prev",
                        arg=prev_sf,
                        timeout=8000,
                    )

                    # Verify 9 Cemilusta presses + "custom" in selector and live press simulation
                    assert page.locator("#sf-press-machine option").count() == 10, (
                        "Expected custom + 9 Cemilusta presses in #sf-press-machine"
                    )
                    prev_sf = page.evaluate("() => window.__RUBBERLAB_SHOPFLOOR_COUNT || 0")
                    page.locator("#sf-press-machine").select_option("ssp_80")
                    page.locator("#sf-molds-cycle").fill("4")
                    page.locator("#sf-molds-cycle").dispatch_event("input")
                    page.wait_for_function(
                        "(prev) => (window.__RUBBERLAB_SHOPFLOOR_COUNT || 0) > prev && (document.querySelector('#sf-machine-summary')?.textContent || '').includes('SSP-80')",
                        arg=prev_sf,
                        timeout=8000,
                    )

                    # Click Formula Optimizer
                    page.locator("#btn-sf-optimize").click()
                    page.locator("#sf-opt-banner").wait_for(state="visible", timeout=15000)
                    assert page.locator(".sf-opt-alt-card").count() >= 1, "Expected Pareto alternatives from optimizer"

                    # Capture Shop-Floor screenshot at 1440x900 for visual inspection
                    page.screenshot(path=str(out_dir / "ui-1440-shopfloor.png"), full_page=True)

                    # Check zero horizontal overflow on Shopfloor at 1280x800 too
                    page.set_viewport_size({"width": 1280, "height": 800})
                    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
                    ov_sf_1280 = page.evaluate(
                        "() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })"
                    )
                    assert ov_sf_1280["sw"] <= ov_sf_1280["cw"] + 1, (
                        f"Horizontal overflow on Shopfloor at 1280x800: {ov_sf_1280}"
                    )
                    page.set_viewport_size({"width": 1440, "height": 900})

                    # 1. Handoff to Scientific Lab via "Отвори в Научна лаборатория ->"
                    page.locator("#btn-sf-to-lab").click()
                    page.wait_for_function(
                        "() => document.querySelector('#tab-lab').classList.contains('active')",
                        timeout=6000,
                    )
                    # Wait for live coupled simulation & 3D viewport ready
                    page.wait_for_function(
                        "() => window.__RUBBERLAB_TWIN_READY === true && document.querySelector('#twin-viewport canvas') !== null && (window.__RUBBERLAB_SIM_COUNT || 0) >= 1",
                        timeout=12000,
                    )
                    page.wait_for_function(
                        "() => document.querySelectorAll('#chart-cure-svg path').length > 0 && document.querySelectorAll('#chart-thermal-svg path').length > 0",
                        timeout=12000,
                    )

                    assert len(sim_posts) >= 1 and all(s in (200, 201) for s in sim_posts), (
                        f"Expected successful POST /api/v1/simulations on load, got {sim_posts}"
                    )

                    # 2. Check WebGL canvas non-blank & station switch pixel deltas
                    stations = ["mixer", "coating", "press", "specimen"]
                    sigs: dict[str, dict] = {}
                    for st in stations:
                        btn = page.locator(f'.station-btn[data-station="{st}"]')
                        btn.click()
                        page.wait_for_function(
                            "(s) => window.__RUBBERLAB_ACTIVE_STATION === s",
                            arg=st,
                            timeout=5000,
                        )
                        # Let two animation frames render the new station
                        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
                        sig = _sample_webgl_canvas_signature(page)
                        assert sig.get("exists") and sig.get("distinctBuckets", 0) >= 8, (
                            f"WebGL canvas appears blank on station '{st}': {sig}"
                        )
                        sigs[st] = sig
                        if st == "mixer":
                            page.screenshot(path=str(out_dir / "ui-1440-overview.png"), full_page=False)
                        elif st == "press":
                            page.screenshot(path=str(out_dir / "ui-1440-press.png"), full_page=False)

                    for a, b in (("mixer", "coating"), ("coating", "press"), ("press", "specimen")):
                        delta = _pixel_delta(sigs[a], sigs[b])
                        assert delta > 1.5, f"Insufficient WebGL pixel delta {a} -> {b}: {delta:.2f}"

                    # 3. Verify SVG charts have non-zero bounding boxes
                    for svg_id in ("#chart-cure-svg", "#chart-thermal-svg", "#chart-coating-svg"):
                        bbox = page.locator(svg_id).bounding_box()
                        assert bbox and bbox["width"] > 100 and bbox["height"] > 60, (
                            f"SVG chart {svg_id} has invalid bbox: {bbox}"
                        )
                        path_count = page.locator(f"{svg_id} path, {svg_id} rect, {svg_id} circle").count()
                        assert path_count >= 2, f"SVG chart {svg_id} missing rendered primitives ({path_count})"

                    # 4. What-If slider drag -> live COUPLED_PROCESS_PIPELINE + "База vs Промяна" delta + ghost curve
                    prev_posts = len(sim_posts)
                    page.locator("#sl-platen-temp").fill("120")
                    page.locator("#sl-platen-temp").dispatch_event("input")
                    page.wait_for_function(
                        "() => !document.querySelector('#d-tgel-diff').textContent.includes('База (0)')",
                        timeout=6000,
                    )
                    page.wait_for_function(
                        "(prev) => (window.__RUBBERLAB_SIM_COUNT || 0) > prev",
                        arg=prev_posts,
                        timeout=8000,
                    )
                    ghost_count = page.locator("#chart-cure-svg .ghost-curve").count()
                    assert ghost_count >= 1, "Expected ghost reference curve in cure SVG chart after What-If change"

                    # 5. Operating Mode switch EXPLORATION <-> ENGINEERING visibly updates banner & badges
                    banner_before = page.locator("#mode-banner-text").text_content() or ""
                    page.locator('.mode-btn[data-set-mode="ENGINEERING"]').click()
                    page.wait_for_function(
                        "() => document.body.dataset.mode === 'ENGINEERING'",
                        timeout=4000,
                    )
                    banner_after = page.locator("#mode-banner-text").text_content() or ""
                    assert banner_before != banner_after and "ENGINEERING" in banner_after.upper(), (
                        f"Mode banner did not update: before={banner_before!r} after={banner_after!r}"
                    )
                    assert page.locator("#eng-gate-notice").is_visible(), (
                        "Expected Engineering Mode fail-closed notice to be visible"
                    )
                    page.locator('.mode-btn[data-set-mode="EXPLORATION"]').click()
                    page.wait_for_function(
                        "() => document.body.dataset.mode === 'EXPLORATION'",
                        timeout=4000,
                    )

                    # 6. Clickable PubChem CID + OpenAlex DOI provenance drawer
                    page.locator("#btn-science-drawer").click()
                    page.locator("#science-drawer").wait_for(state="visible", timeout=5000)
                    page.wait_for_function(
                        "() => document.querySelectorAll('#drawer-substances .sci-card').length >= 16",
                        timeout=6000,
                    )
                    pubchem_links = page.locator('#drawer-substances a[href*="pubchem.ncbi.nlm.nih.gov/compound/"]').count()
                    assert pubchem_links >= 16, f"Expected >=16 PubChem CID links, got {pubchem_links}"
                    page.screenshot(path=str(out_dir / "ui-1440-drawer.png"), full_page=False)

                    page.locator('.drawer-tab[data-drawer-tab="citations"]').click()
                    page.wait_for_function(
                        "() => document.querySelectorAll('#drawer-citations .sci-card').length >= 23",
                        timeout=6000,
                    )
                    doi_links = page.locator('#drawer-citations a[href*="doi.org/"]').count()
                    assert doi_links >= 20, f"Expected >=20 OpenAlex DOI links, got {doi_links}"
                    page.locator("#btn-close-drawer").click()
                    page.locator("#science-drawer").wait_for(state="hidden", timeout=4000)

                    # 7. Slice 5: Switch to LABORATORY mode, ingest lab test, run calibration fit, verify SVG plots & OOD gate
                    page.locator('.mode-btn[data-set-mode="LABORATORY"]').click()
                    page.wait_for_function(
                        "() => document.body.dataset.mode === 'LABORATORY' && document.querySelector('#tab-calibration').classList.contains('active')",
                        timeout=5000,
                    )
                    lab_banner = page.locator("#mode-banner-text").text_content() or ""
                    assert "LABORATORY" in lab_banner.upper(), f"Expected LABORATORY banner, got {lab_banner!r}"

                    # Ingest a MEASURED lab test
                    page.locator("#lab-batch-ref").fill("SMOKE-B1")
                    page.locator("#btn-lab-submit").click()
                    page.wait_for_function(
                        "() => (document.querySelector('#lab-tests-tbody')?.textContent || '').includes('SMOKE-B1')",
                        timeout=6000,
                    )

                    # Run 1-click DSC calibration fit
                    page.locator("#btn-cal-demo").click()
                    page.wait_for_function(
                        "() => document.querySelector('#cal-status-badge')?.textContent?.trim() === 'VALIDATED_WITHIN_DOMAIN'",
                        timeout=8000,
                    )
                    for cal_svg in ("#chart-cal-parity-svg", "#chart-cal-residual-svg"):
                        cbbox = page.locator(cal_svg).bounding_box()
                        assert cbbox and cbbox["width"] > 100 and cbbox["height"] > 60, (
                            f"Calibration SVG {cal_svg} has invalid bbox: {cbbox}"
                        )
                        cprims = page.locator(f"{cal_svg} circle, {cal_svg} line").count()
                        assert cprims >= 5, f"Calibration SVG {cal_svg} missing primitives ({cprims})"

                    # Trigger OUT_OF_DOMAIN probe
                    page.locator("#btn-ood-preset-out").click()
                    page.wait_for_function(
                        "() => document.querySelector('#ood-status-badge')?.textContent?.trim() === 'OUT_OF_DOMAIN'",
                        timeout=6000,
                    )
                    ov_lab_1440 = page.evaluate(
                        "() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })"
                    )
                    assert ov_lab_1440["sw"] <= ov_lab_1440["cw"] + 1, (
                        f"Horizontal overflow on Lab panel at 1440x900: {ov_lab_1440}"
                    )
                    page.screenshot(path=str(out_dir / "ui-1440-lab.png"), full_page=True)

                    # Switch back to EXPLORATION for remaining viewport checks
                    page.locator('.mode-btn[data-set-mode="EXPLORATION"]').click()
                    page.wait_for_function(
                        "() => document.body.dataset.mode === 'EXPLORATION' && document.querySelector('#tab-lab').classList.contains('active')",
                        timeout=4000,
                    )

                    # 8. Zero horizontal overflow at 1440x900
                    ov_1440 = page.evaluate(
                        "() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })"
                    )
                    assert ov_1440["sw"] <= ov_1440["cw"] + 1, f"Horizontal overflow at 1440x900: {ov_1440}"

                    # 9. Zero horizontal overflow at 1280x800 + screenshot
                    page.set_viewport_size({"width": 1280, "height": 800})
                    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
                    ov_1280 = page.evaluate(
                        "() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })"
                    )
                    assert ov_1280["sw"] <= ov_1280["cw"] + 1, f"Horizontal overflow at 1280x800: {ov_1280}"
                    page.locator('.station-btn[data-station="mixer"]').click()
                    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
                    page.screenshot(path=str(out_dir / "ui-1280-overview.png"), full_page=False)

                    # 10. Seamless ?renderer=2d fallback (sole renderer: Canvas2D visible, zero WebGL canvas)
                    page.goto(base_url + "/?renderer=2d", wait_until="networkidle", timeout=15000)
                    page.wait_for_function(
                        "() => window.__RUBBERLAB_RENDERER_MODE === '2d'",
                        timeout=8000,
                    )
                    webgl_count = page.locator("#twin-viewport canvas").count()
                    assert webgl_count == 0, f"Expected 0 WebGL canvases in ?renderer=2d mode, found {webgl_count}"
                    assert page.locator("#process-canvas").is_visible(), "Expected #process-canvas visible in 2d fallback"

                    assert not external_requests, f"External CDN/network requests detected: {external_requests}"
                    assert not console_errors, f"Browser console errors detected: {console_errors}"
                    assert not page_errors, f"Uncaught page errors detected: {page_errors}"

                    print(
                        f"UI-SMOKE PASS | sim_posts={len(sim_posts)} | "
                        f"deltas=({sigs['mixer']['distinctBuckets']},{sigs['coating']['distinctBuckets']},"
                        f"{sigs['press']['distinctBuckets']},{sigs['specimen']['distinctBuckets']}) | "
                        f"overflow_1440={ov_1440['sw']}/{ov_1440['cw']} | "
                        f"overflow_1280={ov_1280['sw']}/{ov_1280['cw']} | external_reqs=0 | errors=0"
                    )
                finally:
                    browser.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


def main() -> int:
    parser = argparse.ArgumentParser(description="RUBBERLAB Slice 4 Playwright UI Smoke Gate")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=REPO_ROOT / "out_ui_smoke",
        help="Directory to write verification screenshots",
    )
    args = parser.parse_args()
    run_ui_smoke(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
