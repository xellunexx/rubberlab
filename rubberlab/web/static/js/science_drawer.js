/**
 * RUBBERLAB — Clickable Scientific Provenance Drawer (PubChem CID + OpenAlex DOI)
 * Spec 0.1 & 2.3: Tier-4 reference identities and peer-reviewed equations; never replace supplier TDS/SDS/CoA.
 */

export class ScienceDrawer {
  constructor(options) {
    this.api = options.api;
    this.onError = options.onError || (() => {});
    this.substances = [];
    this.citations = [];
    this.activeFamilyFilter = null;
    this.activeTopicFilter = null;

    this.drawerEl = document.getElementById("science-drawer");
    this.subsEl = document.getElementById("drawer-substances");
    this.citsEl = document.getElementById("drawer-citations");
    this.filterBannerEl = document.getElementById("drawer-filter-banner");
    this.pubchemCountEl = document.getElementById("pubchem-count");
    this.openalexCountEl = document.getElementById("openalex-count");

    this._bindEvents();
  }

  _bindEvents() {
    const closeBtn = document.getElementById("btn-close-drawer");
    if (closeBtn) {
      closeBtn.addEventListener("click", () => this.close());
    }
    const openBtn = document.getElementById("btn-science-drawer");
    if (openBtn) {
      openBtn.addEventListener("click", () => this.open({ tab: "substances" }));
    }
    document.querySelectorAll("[data-open-science]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.openScience || "";
        if (["PU_CURE_KINETICS", "COATING_WETTING", "THERMAL_PRESS", "GRANULAR_MIXING"].includes(key)) {
          this.open({ tab: "citations", topic: key });
        } else {
          this.open({ tab: "substances", family: key || null });
        }
      });
    });
    document.querySelectorAll(".drawer-tab").forEach((tab) => {
      tab.addEventListener("click", () => this._switchTab(tab.dataset.drawerTab));
    });
  }

  _switchTab(which) {
    document.querySelectorAll(".drawer-tab").forEach((t) => {
      t.classList.toggle("active", t.dataset.drawerTab === which);
    });
    if (this.subsEl) this.subsEl.classList.toggle("hidden", which !== "substances");
    if (this.citsEl) this.citsEl.classList.toggle("hidden", which !== "citations");
  }

  async load() {
    try {
      const [subs, cits] = await Promise.all([
        this.api("/api/v1/science/substances"),
        this.api("/api/v1/science/citations"),
      ]);
      this.substances = subs.substances || [];
      this.citations = cits.citations || [];
      if (this.pubchemCountEl) this.pubchemCountEl.textContent = String(this.substances.length);
      if (this.openalexCountEl) this.openalexCountEl.textContent = String(this.citations.length);
      this.render();
    } catch (err) {
      this.onError("Грешка при зареждане на научната база: " + err.message);
    }
  }

  open({ tab = "substances", family = null, topic = null, pickLabel = null } = {}) {
    this.activeFamilyFilter = family;
    this.activeTopicFilter = topic;
    if (this.drawerEl) this.drawerEl.classList.remove("hidden");
    this._switchTab(tab);
    if (this.substances.length === 0) {
      this.load();
    } else {
      this.render(pickLabel);
    }
  }

  close() {
    if (this.drawerEl) this.drawerEl.classList.add("hidden");
  }

  render(pickLabel = null) {
    if (this.filterBannerEl) {
      if (this.activeFamilyFilter || this.activeTopicFilter || pickLabel) {
        const label = pickLabel || this.activeFamilyFilter || this.activeTopicFilter;
        this.filterBannerEl.classList.remove("hidden");
        this.filterBannerEl.innerHTML = `
          <span>Фокус: <strong class="mono">${label}</strong></span>
          <button id="btn-clear-sci-filter" class="btn btn-ghost btn-sm" type="button">Покажи всички</button>
        `;
        const clr = document.getElementById("btn-clear-sci-filter");
        if (clr) {
          clr.addEventListener("click", () => {
            this.activeFamilyFilter = null;
            this.activeTopicFilter = null;
            this.render();
          });
        }
      } else {
        this.filterBannerEl.classList.add("hidden");
      }
    }

    const filteredSubs = this.activeFamilyFilter
      ? this.substances.filter((s) => String(s.material_family).toUpperCase() === this.activeFamilyFilter.toUpperCase())
      : this.substances;
    const subsToShow = filteredSubs.length ? filteredSubs : this.substances;

    if (this.subsEl) {
      this.subsEl.innerHTML = subsToShow
        .map(
          (s) => `
          <div class="sci-card">
            <div class="card-head" style="margin-bottom:4px;">
              <span class="sci-card-title">${s.substance_name}</span>
              <span class="ep-badge ep-calculated">${s.material_family}</span>
            </div>
            <div class="mono muted">CID ${s.pubchem_cid} · ${s.molecular_formula} · MW ${s.molecular_weight_g_mol} g/mol</div>
            ${s.canonical_smiles ? `<div class="mono muted" style="font-size:11px;margin-top:2px;word-break:break-all;">SMILES: ${s.canonical_smiles}</div>` : ""}
            <div class="muted" style="margin:4px 0;">${s.engineering_role || ""}</div>
            <div class="muted">GHS: <strong>${s.ghs_signal_word || "—"}</strong> · ${(s.ghs_h_codes || []).slice(0, 6).join(", ")}</div>
            <div style="margin-top:6px;">
              <a class="sci-link" href="${s.pubchem_url}" target="_blank" rel="noopener noreferrer">${s.pubchem_url}</a>
            </div>
          </div>`
        )
        .join("");
    }

    const filteredCits = this.activeTopicFilter
      ? this.citations.filter((c) => String(c.topic || "").toUpperCase().includes(this.activeTopicFilter.toUpperCase().split("_")[0]))
      : this.citations;
    const citsToShow = filteredCits.length ? filteredCits : this.citations;

    if (this.citsEl) {
      this.citsEl.innerHTML = citsToShow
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
  }
}
