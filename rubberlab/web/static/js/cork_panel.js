/**
 * RUBBERLAB cork tab: the accepted entries of the cork ledger, the targets and the sources. Read only.
 * Every text from the server becomes a text node, never markup.
 */
import { CorkFigure } from "./cork_figure.js";

const VIEWS = ["TRIED", "FAILED", "NEXT", "IDEA", "TARGETS"];
const FIELDS = ["hypothesis", "tried", "result", "why_failed", "next_step", "idea"];
const LONG_TEXT = 600;

const WORDS = {
  bg: {
    title: "Корк, който се държи като гума",
    lead: "Какво е опитано, защо не е сработило и какво следва. Само записи, приети от независимия съдия.",
    measured: "наши измервания",
    accepted: "приети записи",
    sources: "числа и факти от литературата",
    loading: "Зареждане…",
    error: "Данните за корка не се заредиха.",
    views: { TRIED: "Опитано", FAILED: "Защо не сработи", NEXT: "Следва", IDEA: "Идеи", TARGETS: "Цели и източници" },
    leads: {
      TRIED: "Опити на други или наши. Неуспешните са в „Защо не сработи“.",
      FAILED: "Какво се е провалило и защо.",
      NEXT: "Планирани опити.",
      IDEA: "Идеи, а не доказани решения.",
      TARGETS: "Целите са наши допускания, докато първите проби не ги потвърдят или променят.",
    },
    empty: "Още няма приет запис тук.",
    fields: { hypothesis: "Хипотеза", tried: "Опитано", result: "Резултат", why_failed: "Защо не сработи", next_step: "Следваща стъпка", idea: "Идея" },
    questions: "Отворени въпроси",
    ours: "ИМА НАШ РЕЗУЛТАТ",
    foreign: "ЧИСЛАТА СА САМО ЧУЖДИ",
    numberless: "БЕЗ ЧИСЛА ОТ ИЗТОЧНИК",
    more: "Покажи целия текст",
    less: "Свий текста",
    details: "Числа, настройки и проверка",
    values: ["Свойство", "Стойност", "Вид", "Източник"],
    tags: { MEASURED: "ИЗМЕРЕНО", CALCULATED: "ИЗЧИСЛЕНО", PREDICTED: "ПРОГНОЗА", SIMULATED: "СИМУЛИРАНО", ILLUSTRATIVE: "ИЛЮСТРАТИВНО", UNKNOWN: "НЕИЗВЕСТНО", unproven: "БЕЗ ДОКАЗАТЕЛСТВО" },
    unknown: "неизвестно",
    settings: "Наши настройки",
    planned: "планирано",
    used: "използвано в партида",
    labels: "Какво е всяко число в текста (по реда в текста)",
    // The server writes these in English (_number_labels in rubberlab/cork/ledger.py); unknown words stay as they are.
    phrases: {
      "no value row: a target, a process fact or source text": "без ред със стойност: цел, факт за процеса или текст от източник",
      "the same number as": "същото число като",
      "or an accepted target or process fact with the same number": "или приета цел или факт за процеса със същото число",
      "check: after the list stands another unit": "провери: след списъка стои друга мерна единица",
      "check: the sentence says": "провери: изречението казва",
      "our planned setting:": "наша планирана настройка:",
      "our setting for batch": "наша настройка за партида",
    },
    verdict: "Съдия",
    author: "Автор",
    corrects: "поправя",
    targetHeads: ["Свойство", "Цел", "Основание", "Чужди материали"],
    assumed: "ДОПУСКАНЕ",
    floor: "Корк в материала",
    candidates: "Кандидати",
    candidateHeads: ["Кандидат", "Състав", "Приети записи"],
    allSources: "Всички източници",
    sourceHeads: ["Източник", "Какво казва"],
    source: {
      quote: "Цитат",
      context: "Материал и изпитване",
      text: "Факт",
      read: "Прочетено",
      accessed: "Отворено на",
      batch: "Наша партида",
      result: "Резултат",
      uncertainty: "Неопределеност",
      method: "Метод",
      recorded: "Записано на",
      note: "Числото е за чужд материал, а не за нашия.",
    },
    read: { FULL_TEXT_OPEN: "пълен текст", ABSTRACT: "само резюме" },
    open: "Отвори източника",
    close: "Затвори",
    legend: "Числата от литературата са за чужди материали. „Прогноза“ е очакване, а не резултат на нашия материал. „Модел“ е наше обяснение, още недоказано.",
  },
  en: {
    title: "Cork that behaves like rubber",
    lead: "What was tried, why it failed and what comes next. Only entries accepted by the independent judge.",
    measured: "our own measurements",
    accepted: "accepted entries",
    sources: "numbers and facts from literature",
    loading: "Loading…",
    error: "The cork data did not load.",
    views: { TRIED: "Tried", FAILED: "Why it failed", NEXT: "Next", IDEA: "Ideas", TARGETS: "Targets and sources" },
    leads: {
      TRIED: "Trials by others or by us. Failed ones are under “Why it failed”.",
      FAILED: "What failed and why.",
      NEXT: "Planned trials.",
      IDEA: "Ideas, not proven solutions.",
      TARGETS: "The targets are our assumptions until the first samples confirm or change them.",
    },
    empty: "No accepted entry here yet.",
    fields: { hypothesis: "Hypothesis", tried: "Tried", result: "Result", why_failed: "Why it failed", next_step: "Next step", idea: "Idea" },
    questions: "Open questions",
    ours: "HAS OUR OWN RESULT",
    foreign: "NUMBERS FROM OTHERS ONLY",
    numberless: "NO SOURCED NUMBERS",
    more: "Show the whole text",
    less: "Show less",
    details: "Numbers, settings and check",
    values: ["Property", "Value", "Kind", "Source"],
    tags: { MEASURED: "MEASURED", CALCULATED: "CALCULATED", PREDICTED: "PREDICTED", UNKNOWN: "UNKNOWN", unproven: "NO PROOF" },
    unknown: "unknown",
    settings: "Our settings",
    planned: "planned",
    used: "used in batch",
    labels: "What each number in the text is (in the order of the text)",
    phrases: {},
    verdict: "Judge",
    author: "Author",
    corrects: "corrects",
    targetHeads: ["Property", "Target", "Reason", "Other people's materials"],
    assumed: "ASSUMPTION",
    floor: "Cork in the material",
    candidates: "Candidates",
    candidateHeads: ["Candidate", "Composition", "Accepted entries"],
    allSources: "All sources",
    sourceHeads: ["Source", "What it says"],
    source: {
      quote: "Quote",
      context: "Material and test",
      text: "Fact",
      read: "Read",
      accessed: "Opened on",
      batch: "Our batch",
      result: "Result",
      uncertainty: "Uncertainty",
      method: "Method",
      recorded: "Recorded on",
      note: "The number is about someone else's material, not ours.",
    },
    read: { FULL_TEXT_OPEN: "full text", ABSTRACT: "abstract only" },
    open: "Open the source",
    close: "Close",
    legend: "Literature numbers are about other people's materials. “Predicted” is what we expect, not a result of our material. “Model” is our explanation, not yet proven.",
  },
};

const TAG_CLASSES = { MEASURED: "ep-measured", CALCULATED: "ep-calculated", PREDICTED: "ep-predicted", UNKNOWN: "ep-unknown" };

function el(tag, attributes, ...children) {
  const node = document.createElement(tag);
  for (const [name, v] of Object.entries(attributes || {})) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), v);
    else node.setAttribute(name, v);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

const badge = (kind, text) => el("span", { class: `ep-badge ${kind}` }, text);

/** Arrow keys move through a row of buttons and choose at once; up and down only between radio buttons. */
function arrows(row) {
  const steps = { ArrowRight: 1, ArrowLeft: -1, ...(row.getAttribute("role") === "radiogroup" && { ArrowDown: 1, ArrowUp: -1 }) };
  row.addEventListener("keydown", (e) => {
    const step = steps[e.key];
    const at = [...row.children].indexOf(document.activeElement);
    if (!step || at < 0) return;
    e.preventDefault();
    const next = row.children[(at + step + row.children.length) % row.children.length];
    next.click();
    next.focus();
  });
}

function table(kind, heads, rows) {
  return el(
    "div",
    { class: "table-wrap" },
    el(
      "table",
      { class: `data-table ${kind}` },
      el("thead", {}, el("tr", {}, ...heads.map((h) => el("th", { scope: "col" }, h)))),
      el("tbody", {}, ...rows.map((cells) => el("tr", {}, ...cells.map((c) => el("td", {}, ...[c].flat())))))
    )
  );
}

const isOurs = (v) => v.evidence?.kind === "LAB_RESULT";

export class CorkPanel {
  constructor({ api, root }) {
    Object.assign(this, { api, root, lang: "bg", view: null, data: null, error: null });
    this.figure = new CorkFigure({ el, arrows, source: (id) => this.sourceLine(id) });
  }

  setLang(lang) {
    if (lang === this.lang) return;
    this.lang = lang;
    if (this.data || this.error) this.render();
    else if (this.turn) this.loading();
  }

  loading() {
    this.root.replaceChildren(el("p", { class: "muted" }, WORDS[this.lang].loading));
  }

  /** Runs at every opening. A late answer gives way to a newer one, and an answer without news changes nothing. */
  async load() {
    const turn = (this.turn = (this.turn ?? 0) + 1);
    this.error = null;
    if (this.data) this.figure.start();
    else this.loading();
    try {
      const [ledger, programme] = await Promise.all([this.api("/api/v1/cork/ledger"), this.api("/api/v1/cork/candidates")]);
      if (turn !== this.turn) return;
      const answer = JSON.stringify([ledger, programme]);
      if (this.data && answer === this.answer) return;
      this.answer = answer;
      this.data = { ...programme, entries: ledger.entries };
      this.sources = new Map(programme.literature.map((s) => [s.evidence_id, s]));
      for (const [id, fact] of Object.entries(programme.process_facts)) this.sources.set(id, { evidence_id: id, text: fact.text, url: fact.source });
      for (const { evidence: s } of ledger.entries.flatMap((e) => e.values)) {
        if (s?.kind === "LITERATURE" && !this.sources.has(s.evidence_id)) this.sources.set(s.evidence_id, s);
      }
    } catch (err) {
      if (turn !== this.turn) return;
      this.data = null;
      this.error = err.message;
    }
    this.render();
  }

  render() {
    const t = WORDS[this.lang];
    if (this.error) {
      this.root.replaceChildren(el("div", { class: "alert-item alert-critical", role: "alert" }, el("strong", {}, t.error), " ", this.error));
      return;
    }
    const { entries } = this.data;
    const measured = new Set(entries.flatMap((e) => e.values.filter(isOurs).map((v) => v.evidence.laboratory_result.result_id)));
    const number = (n, text, id) => el("div", {}, el("dt", {}, text), el("dd", id ? { id } : {}, String(n)));
    this.dialog = el("dialog", { "aria-labelledby": "cork-source-title", onclick: (e) => this.closeFromOutside(e) });
    this.tabs = el(
      "div",
      { class: "cork-views", role: "tablist", "aria-label": t.title },
      ...VIEWS.map((v) =>
        el(
          "button",
          { type: "button", role: "tab", id: `cork-view-${v}`, "data-view": v, "aria-controls": "cork-list", onclick: () => this.show(v) },
          `${t.views[v]} `,
          v === "TARGETS" ? null : el("span", { class: "cork-count" }, String(entries.filter((e) => e.view === v).length))
        )
      )
    );
    arrows(this.tabs);
    this.list = el("div", { id: "cork-list", role: "tabpanel", tabindex: "0" });
    this.root.replaceChildren(
      el(
        "header",
        { class: "cork-head" },
        el("div", {}, el("h2", {}, t.title), el("p", { class: "muted" }, t.lead)),
        el("dl", {}, number(measured.size, t.measured, "cork-measured"), number(entries.length, t.accepted), number(this.sources.size, t.sources))
      ),
      el("div", { class: "cork-grid" }, this.figure.render(this.lang), el("section", { class: "card" }, this.tabs, this.list)),
      el("p", { class: "muted" }, t.legend),
      this.dialog
    );
    this.show(this.view ?? VIEWS.find((v) => entries.some((e) => e.view === v)) ?? "TARGETS");
  }

  show(view) {
    this.view = view;
    const t = WORDS[this.lang];
    for (const b of this.tabs.children) {
      const on = b.dataset.view === view;
      b.setAttribute("aria-selected", on);
      b.tabIndex = on ? 0 : -1;
    }
    this.list.setAttribute("aria-labelledby", `cork-view-${view}`);
    this.list.replaceChildren(el("p", { class: "muted" }, t.leads[view]), ...(view === "TARGETS" ? this.targets() : this.entries(view)));
  }

  entries(view) {
    const found = this.data.entries.filter((e) => e.view === view);
    if (!found.length) return [el("p", { class: "cork-empty" }, WORDS[this.lang].empty)];
    return this.data.candidates
      .map((c) => [c, found.filter((e) => e.candidate_id === c.candidate_id)])
      .filter(([, own]) => own.length)
      .map(([c, own]) =>
        el(
          "section",
          { class: "cork-candidate" },
          el("h3", {}, el("span", { class: "mono" }, c.candidate_id), " ", c.binder_family),
          el("p", { class: "muted", lang: "en" }, c.chemistry),
          ...own.map((e) => this.entry(e))
        )
      );
  }

  entry(e) {
    const t = WORDS[this.lang];
    const sourced = e.values.filter((v) => v.evidence);
    const origin = e.values.some(isOurs) ? badge("ep-measured", t.ours) : sourced.length ? badge("ep-predicted", t.foreign) : badge("ep-unknown", t.numberless);
    return el(
      "article",
      { class: "cork-entry" },
      origin,
      ...FIELDS.filter((f) => e[f]).map((f) => el("div", {}, el("h4", {}, t.fields[f]), ...this.longText(e[f]))),
      e.open_questions.length ? el("div", {}, el("h4", {}, t.questions), el("ul", { lang: "en" }, ...e.open_questions.map((q) => el("li", {}, q)))) : null,
      el("details", {}, el("summary", {}, t.details), ...this.details(e))
    );
  }

  longText(text) {
    const t = WORDS[this.lang];
    const p = el("p", { class: "cork-text", lang: "en" }, text);
    if (text.length <= LONG_TEXT) return [p];
    const button = el("button", { type: "button", class: "btn btn-sm btn-outline", "aria-expanded": "false" }, t.more);
    p.classList.add("cork-short");
    button.addEventListener("click", () => {
      const short = p.classList.toggle("cork-short");
      button.setAttribute("aria-expanded", !short);
      button.textContent = short ? t.more : t.less;
    });
    return [p, button];
  }

  details(e) {
    const t = WORDS[this.lang];
    const parts = [];
    if (e.values.length) {
      parts.push(
        table(
          "cork-values",
          t.values,
          e.values.map((v) => [
            [
              this.data.targets[v.property_code]?.[this.lang] ?? el("span", { class: "mono" }, v.property_code),
              v.evidence?.context ? el("div", { class: "muted", lang: "en" }, v.evidence.context) : "",
            ],
            v.value_text === null ? t.unknown : [el("span", { class: "cork-number" }, `${v.value_text} ${v.unit ?? ""}`), v.calculation ? el("div", { class: "muted" }, `= ${v.calculation}`) : ""],
            this.tag(v),
            v.evidence ? this.chip(v.evidence) : "—",
          ])
        )
      );
    }
    if (e.settings.length) {
      const how = (s) => (s.batch_ref ? `${t.used} ${s.batch_ref}` : t.planned);
      parts.push(el("h4", {}, t.settings), el("ul", {}, ...e.settings.map((s) => el("li", {}, el("span", { class: "mono" }, s.setting_code), `: ${s.value_text} ${s.unit} (${how(s)})`))));
    }
    const labelled = Object.entries(e.number_labels);
    if (labelled.length) {
      parts.push(el("h4", {}, t.labels));
      for (const [field, numbers] of labelled) {
        const name = t.fields[field] ?? { open_questions: t.questions, verdict_reason: t.verdict }[field] ?? field;
        parts.push(
          el("p", { class: "muted" }, name),
          el("ul", {}, ...numbers.map((n) => el("li", {}, el("strong", {}, n.number), `: ${n.labels.map((l) => this.label(l)).join("; ")}`)))
        );
      }
    }
    const corrects = e.supersedes ? `, ${t.corrects} ${e.supersedes}` : "";
    return [
      ...parts,
      el("h4", {}, `${t.verdict}: ${e.judge}`),
      el("p", { class: "cork-text", lang: "en" }, e.verdict_reason),
      el("p", { class: "muted" }, `${e.entry_id}${corrects}. ${t.author}: ${e.agent}. ${e.created_at.slice(0, 16).replace("T", " ")}`),
    ];
  }

  label(text) {
    const { tags, phrases } = WORDS[this.lang];
    const known = Object.entries(phrases).reduce((s, [english, own]) => s.replace(english, () => own), text);
    return known.replace(/^[A-Z]+(?=, )/, (tag) => tags[tag] ?? tag);
  }

  /** Only a laboratory result of ours is a measurement, whatever the tag says. */
  tag(v) {
    const { tags } = WORDS[this.lang];
    if (v.epistemic_tag === "MEASURED" && !isOurs(v)) return badge("ep-danger", tags.unproven);
    return badge(TAG_CLASSES[v.epistemic_tag] ?? "ep-warn", tags[v.epistemic_tag] ?? v.epistemic_tag);
  }

  chip(source) {
    return el("button", { type: "button", class: "cork-source", onclick: () => this.openSource(source) }, source.evidence_id);
  }

  /** One stored source in a sentence: its button and its own words. */
  sourceLine(id) {
    const s = this.sources.get(id);
    return s ? el("span", {}, this.chip(s), " ", el("span", { lang: "en" }, s.context ?? s.text ?? s.quote)) : id;
  }

  targets() {
    const t = WORDS[this.lang];
    const { targets, candidates, entries, cork_floor: floor } = this.data;
    const sign = { ">=": "≥", "<=": "≤" };
    const goal = (x) => (x.op === "in" ? x.target.join("–") : `${sign[x.op] ?? x.op} ${x.target}`);
    return [
      el("p", {}, `${t.floor}: `, el("strong", { lang: "en" }, floor)),
      table(
        "cork-targets",
        t.targetHeads,
        Object.values(targets).map((x) => [
          x[this.lang],
          [el("strong", {}, `${goal(x)} `), el("span", { lang: "en" }, x.unit), el("div", { class: "muted", lang: "en" }, `${x.standard}; ${x.condition}`)],
          [x.basis === "ASSUMED" ? badge("ep-illustrative", t.assumed) : badge("ep-warn", x.basis), el("div", { class: "muted", lang: "en" }, x.why)],
          x.benchmarks.length ? x.benchmarks.flatMap((id) => [this.sources.has(id) ? this.chip(this.sources.get(id)) : id, " "]) : "—",
        ])
      ),
      el("h3", {}, t.candidates),
      table(
        "cork-candidates",
        t.candidateHeads,
        candidates.map((c) => [
          [el("span", { class: "mono" }, c.candidate_id), ` ${c.binder_family}`],
          el("span", { lang: "en" }, c.chemistry),
          String(entries.filter((e) => e.candidate_id === c.candidate_id).length),
        ])
      ),
      el(
        "details",
        {},
        el("summary", {}, `${t.allSources} (${this.sources.size})`),
        table("cork-sources", t.sourceHeads, [...this.sources.values()].map((s) => [this.chip(s), el("span", { lang: "en" }, s.context ?? s.text ?? s.quote)]))
      ),
    ];
  }

  /** The dialog's own edge is also "the dialog" to a click, so the place decides. */
  closeFromOutside({ target, clientX: x, clientY: y }) {
    const box = this.dialog.getBoundingClientRect();
    if (target === this.dialog && (x < box.left || x > box.right || y < box.top || y > box.bottom)) this.dialog.close();
  }

  openSource(s) {
    const t = WORDS[this.lang];
    const english = (text) => text && el("span", { lang: "en" }, text);
    const lab = s.laboratory_result;
    const rows = lab
      ? [
          [t.source.batch, lab.batch_ref],
          [t.source.result, `${lab.metric_name}: ${lab.value_text} ${lab.unit}`],
          [t.source.uncertainty, lab.uncertainty_text ?? t.unknown],
          [t.source.method, [lab.standard_code, lab.method_edition].filter(Boolean).join(", ")],
          [t.source.recorded, lab.recorded_at],
        ]
      : [
          [t.source.text, english(s.text)],
          [t.source.quote, english(s.quote)],
          [t.source.context, english(s.context)],
          [t.source.read, s.read_level && (t.read[s.read_level] ?? s.read_level)],
          [t.source.accessed, s.accessed_at],
        ];
    this.dialog.replaceChildren(
      el("h3", { id: "cork-source-title" }, s.evidence_id),
      el("dl", {}, ...rows.filter(([, v]) => v).flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])),
      lab ? "" : el("p", { class: "muted" }, t.source.note),
      el(
        "div",
        { class: "cork-row" },
        /^https:\/\//.test(s.url ?? "") ? el("a", { href: s.url, target: "_blank", rel: "noopener noreferrer" }, t.open) : el("span", {}, s.url ?? ""),
        el("button", { type: "button", class: "btn btn-secondary", onclick: () => this.dialog.close() }, t.close)
      )
    );
    this.dialog.showModal();
  }
}
