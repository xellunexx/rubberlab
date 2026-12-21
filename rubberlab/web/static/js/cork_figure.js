/**
 * RUBBERLAB cork tab: how three binders hold cork granules, as a drawing in three stages.
 * The notes are our own explanation and hold no numbers; numbers come from the stored sources named in `refs`.
 */

const SVG_NS = "http://www.w3.org/2000/svg";
const WIDTH = 640;
const LOOP_MS = 15000;
const FRAME_MS = 33;

const MECHANISMS = [
  {
    id: "C1",
    colour: "#5eb3e6",
    name: { bg: "PU 1K (влага)", en: "PU 1K (moisture)" },
    title: { bg: "Полиуретан, втвърдяван от влага", en: "Moisture-cure polyurethane" },
    stages: [
      {
        name: { bg: "Омокряне", en: "Wetting" },
        mark: { bg: "филм от смола", en: "resin film" },
        note: {
          bg: "Смолата покрива гранулите с тънък филм. Те се допират само в малки точки и там ще се образуват мостовете.",
          en: "The resin covers the granules with a thin film. They touch only at small points, and the bridges will form there.",
        },
        refs: [],
      },
      {
        name: { bg: "Втвърдяване", en: "Cure" },
        mark: { bg: "мехурче CO₂", en: "CO₂ bubble" },
        note: {
          bg: "Влагата втвърдява смолата и отделя CO₂. В дебел детайл газът може да остави мехури.",
          en: "Moisture cures the resin and releases CO₂. In a thick part the gas can leave bubbles.",
        },
        refs: [],
      },
      {
        name: { bg: "Опън", en: "Pull" },
        mark: { bg: "скъсан мост", en: "broken bridge" },
        note: {
          bg: "Целият товар минава през тънките мостове, затова очакваме те да се скъсат първи. Източникът е за гранули от рециклиран каучук, не за корк.",
          en: "The whole load passes through the thin bridges, so we expect them to break first. The source is about recycled rubber granules, not cork.",
        },
        refs: ["B24"],
      },
    ],
  },
  {
    id: "C7",
    colour: "#4b5f7a",
    name: { bg: "NR/SBR (сяра)", en: "NR/SBR (sulfur)" },
    title: { bg: "Каучук, вулканизиран със сяра", en: "Sulfur-cured rubber" },
    stages: [
      {
        name: { bg: "Смесване", en: "Mixing" },
        mark: { bg: "каучук", en: "rubber" },
        note: {
          bg: "Каучукът запълва мястото между гранулите. Опасност: валците могат да смачкат корка.",
          en: "The rubber fills the space between the granules. Danger: the mill can crush the cork.",
        },
        refs: [],
      },
      {
        name: { bg: "Вулканизация", en: "Vulcanisation" },
        mark: { bg: "серен мост", en: "sulfur bridge" },
        note: { bg: "Сярата свързва каучуковите вериги в обща мрежа.", en: "Sulfur joins the rubber chains into one network." },
        refs: ["P3", "B40"],
      },
      {
        name: { bg: "Опън", en: "Pull" },
        mark: { bg: "непрекъсната гума", en: "continuous rubber" },
        note: {
          bg: "Очакваме непрекъснатата гума да носи опъна. Източникът е за каучук без корк и не казва колко удължение остава с корк.",
          en: "We expect the continuous rubber to carry the pull. The source is about rubber without cork and does not say how much elongation is left with cork.",
        },
        refs: ["B08"],
      },
    ],
  },
  {
    id: "C9",
    colour: "#6d63b8",
    name: { bg: "TPU (стопилка)", en: "TPU (melt)" },
    title: { bg: "Термопластичен полиуретан", en: "Thermoplastic polyurethane" },
    stages: [
      {
        name: { bg: "Стопяване", en: "Melting" },
        mark: { bg: "стопилка", en: "melt" },
        note: {
          bg: "Стопилката обгръща гранулите. Времето при висока температура трябва да е кратко, за да не се разгради коркът.",
          en: "The melt surrounds the granules. The time at high temperature must be short, or the cork degrades.",
        },
        refs: ["P5", "P11"],
      },
      {
        name: { bg: "Охлаждане", en: "Cooling" },
        mark: { bg: "твърд домейн", en: "hard domain" },
        note: {
          bg: "Няма химично втвърдяване. Твърдите части на веригите се подреждат и държат материала. При ново нагряване той пак се топи.",
          en: "There is no chemical cure. The hard parts of the chains line up and hold the material. Heated again, it melts again.",
        },
        refs: [],
      },
      {
        name: { bg: "Опън", en: "Pull" },
        mark: { bg: "непрекъсната фаза", en: "continuous phase" },
        note: {
          bg: "Печатаните слоеве изглеждат слабото място. Пресована плоча може да го избегне.",
          en: "The printed layers look like the weak point. A pressed sheet may avoid it.",
        },
        refs: ["B02", "B03"],
      },
    ],
  },
];

const WORDS = {
  bg: { family: "Свързващо вещество", scheme: "Схема, не е в мащаб", granule: "коркова гранула", play: "Пусни", pause: "Пауза", model: "МОДЕЛ" },
  en: { family: "Binder", scheme: "Diagram, not to scale", granule: "cork granule", play: "Play", pause: "Pause", model: "MODEL" },
};

const clamp = (v, low = 0, high = 1) => Math.min(high, Math.max(low, v));
const ease = (v) => clamp(v) ** 2 * (3 - 2 * clamp(v));

function svg(tag, attributes, parent) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [name, v] of Object.entries(attributes)) node.setAttribute(name, v);
  parent?.append(node);
  return node;
}

/** The same picture at every start: granules, the pairs that touch, and points in the matrix between them. */
function layout() {
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const granules = [];
  for (let row = 0; row < 3; row++) {
    for (let column = 0; column < 6 - (row % 2); column++) {
      const corners = Array.from({ length: 9 }, (_, i) => {
        const angle = (i / 9) * Math.PI * 2 + random() * 0.28;
        const radius = (43 + random() * 8) * 0.8;
        return [Math.cos(angle) * radius, Math.sin(angle) * radius];
      });
      granules.push({ x: 85 + column * 94 + (row % 2) * 47, y: 70 + row * 83, corners });
    }
  }
  const far = (p, q) => Math.hypot(p.x - q.x, p.y - q.y);
  const pairs = granules.flatMap((p, i) => granules.slice(i + 1).filter((q) => far(p, q) < 104).map((q) => [p, q]));
  const points = [];
  for (let i = 0; i < 900 && points.length < 46; i++) {
    const p = { x: 46 + random() * 548, y: 34 + random() * 226, turn: random() * 180 };
    if (granules.every((g) => far(g, p) > 41) && points.every((q) => far(p, q) > 15)) points.push(p);
  }
  const bubbles = points.filter((p) => p.y > 60 && p.y < 236 && granules.every((g) => Math.hypot(0.86 * (g.x - p.x), g.y - p.y) > 45));
  return { granules, pairs, points, bubbles };
}

const SCENE = layout();
const broken = (n) => n % 4 === 1;
const nearest = (list, x, y) => list.reduce((best, p) => (Math.hypot(p.x - x, p.y - y) < Math.hypot(best.x - x, best.y - y) ? p : best));

export class CorkFigure {
  /** `el` builds elements, `source` gives the element that shows one stored source. */
  constructor({ el, arrows, source }) {
    Object.assign(this, { el, arrows, source });
    this.mechanism = MECHANISMS[0];
    this.stage = 0;
    this.time = 0.31;
    this.playing = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.running = false;
  }

  /** A new element in this language; the figure keeps its place. */
  render(lang) {
    const { el } = this;
    this.lang = lang;
    const words = WORDS[lang];
    this.title = el("span", {});
    this.mechanisms = el(
      "div",
      { class: "cork-segments", role: "radiogroup", "aria-label": words.family },
      ...MECHANISMS.map((m) => el("button", { type: "button", role: "radio", "data-mech": m.id, onclick: () => this.choose(m) }, m.name[lang]))
    );
    this.arrows(this.mechanisms);
    this.drawing = svg("svg", { viewBox: `0 0 ${WIDTH} 330`, role: "img" });
    const cells = svg("pattern", { id: "cork-cells", width: 11, height: 11, patternUnits: "userSpaceOnUse" }, svg("defs", {}, this.drawing));
    svg("rect", { width: 11, height: 11, fill: "#c89562" }, cells);
    svg("path", { d: "M0 3 L5.5 0 L11 3 M5.5 11 V7 M0 3 V7 L5.5 10 M11 3 V7 L5.5 10", fill: "none", stroke: "#7d5632", "stroke-width": 0.9 }, cells);
    this.layer = svg("g", {}, this.drawing);
    this.stages = el(
      "div",
      { class: "cork-stages" },
      ...[0, 1, 2].map((i) => el("button", { type: "button", "data-stage": i, onclick: () => this.show(i) }))
    );
    // The next stage replaces the note, so it waits while somebody uses a source in it.
    this.note = el("div", { class: "cork-note", onfocusin: () => this.play(false) });
    this.button = el("button", { type: "button", class: "btn btn-secondary cork-play", onclick: () => this.play(!this.playing) });
    this.root = el(
      "section",
      { class: "card cork-figure" },
      el("div", { class: "card-head" }, el("h3", {}, this.title)),
      this.mechanisms,
      this.drawing,
      this.stages,
      this.note,
      el("div", { class: "cork-row" }, el("span", { class: "muted" }, words.scheme), this.button)
    );
    this.play(this.playing);
    this.update();
    return this.root;
  }

  choose(mechanism) {
    this.mechanism = mechanism;
    if (this.playing) this.time = 0;
    this.update();
  }

  show(stage) {
    this.play(false);
    this.time = (stage + 0.93) / 3;
    this.update();
  }

  play(on) {
    this.playing = on;
    this.button.textContent = WORDS[this.lang][on ? "pause" : "play"];
    this.note.setAttribute("aria-live", on ? "off" : "polite");
    if (on) this.start();
  }

  /** Runs while the figure is on screen; the tab calls this again when it opens. */
  start() {
    if (this.running || !this.playing) return;
    this.running = true;
    let last = performance.now();
    const step = (now) => {
      if (!this.playing || !this.root.offsetParent) {
        this.running = false;
        return;
      }
      if (now - last >= FRAME_MS) {
        this.time = (this.time + Math.min(now - last, 100) / LOOP_MS) % 1;
        last = now;
        this.stageAt() === this.stage ? this.draw() : this.update();
      }
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  stageAt() {
    return Math.min(2, Math.floor(this.time * 3));
  }

  update() {
    const { el, lang, mechanism } = this;
    this.stage = this.stageAt();
    const stage = mechanism.stages[this.stage];
    this.title.textContent = `${mechanism.id} · ${mechanism.title[lang]}`;
    this.drawing.setAttribute("aria-label", `${mechanism.title[lang]}. ${stage.name[lang]}. ${stage.note[lang]}`);
    for (const b of this.mechanisms.children) {
      const on = b.dataset.mech === mechanism.id;
      b.setAttribute("aria-checked", on);
      b.tabIndex = on ? 0 : -1;
    }
    [...this.stages.children].forEach((b, i) => {
      b.textContent = `${i + 1}. ${mechanism.stages[i].name[lang]}`;
      b.setAttribute("aria-current", i === this.stage ? "step" : "false");
    });
    this.note.replaceChildren(
      el("p", { class: "cork-model" }, el("span", { class: "ep-badge ep-illustrative" }, WORDS[lang].model), " ", stage.note[lang]),
      ...stage.refs.map((id) => el("p", {}, this.source(id)))
    );
    this.draw();
  }

  draw() {
    const { layer, time, stage, lang, mechanism } = this;
    const { granules, pairs, points, bubbles } = SCENE;
    const bridges = mechanism.id === "C1";
    const [one, two, three] = [0, 1, 2].map((i) => ease(time * 3 - i));
    const stretch = bridges ? 0.86 + 0.18 * three : 0.93 + 0.11 * three;
    const cracked = bridges && three > 0.45;
    const at = (x) => WIDTH / 2 + (x - WIDTH / 2) * stretch;
    layer.replaceChildren();

    if (bridges) {
      const height = 12 * one + 8 * two;
      pairs.forEach(([p, q], n) => {
        const turn = (Math.atan2(q.y - p.y, q.x - p.x) * 180) / Math.PI;
        const g = svg("g", { transform: `translate(${at((p.x + q.x) / 2)} ${(p.y + q.y) / 2}) rotate(${turn})`, opacity: 0.35 + 0.65 * two }, layer);
        if (cracked && broken(n)) {
          const gap = 2 + 7 * three;
          for (const x of [-22 - gap / 2, gap / 2]) svg("rect", { x, y: -height / 2, width: 22, height, rx: 3, fill: mechanism.colour }, g);
          svg("path", { d: `M0 ${-height / 2 - 4} L2.5 -3 L-2.5 3 L0 ${height / 2 + 4}`, stroke: "#fb7185", "stroke-width": 2.4, fill: "none" }, g);
        } else {
          svg("rect", { x: -24, y: -height / 2, width: 48, height, rx: 5, fill: mechanism.colour }, g);
        }
      });
    } else {
      svg("rect", { x: at(34), y: 22, width: at(606) - at(34), height: 250, rx: 10, fill: mechanism.colour, opacity: 0.2 + 0.62 * one }, layer);
    }

    for (const g of granules) {
      const d = `M${g.corners.map(([x, y]) => `${at(g.x) + x} ${g.y + y}`).join("L")}Z`;
      svg(
        "path",
        { d, fill: "url(#cork-cells)", stroke: bridges ? mechanism.colour : "#7d5632", "stroke-width": bridges ? 1 + 4 * one : 1, "stroke-linejoin": "round" },
        layer
      );
    }

    if (bridges) {
      const opacity = clamp(time * 9 - 3) * (1 - three);
      if (opacity > 0.02) {
        for (const p of bubbles) {
          svg("circle", { cx: at(p.x), cy: p.y + 6 - 8 * two, r: 2 + 4 * two, fill: "#0c121c", stroke: "#f59e0b", "stroke-width": 2, opacity }, layer);
        }
      }
    } else {
      points.forEach((p, i) => this.drawChain(p, at(p.x), i, one, two));
    }
    this.drawMarks(at, bridges, two, cracked);
    if (three > 0.05) {
      for (const [x, side] of [[at(34) - 4, -1], [at(606) + 4, 1]]) {
        const d = `M${x} 147 h${side * 14} m${-side * 6} -5 l${side * 6} 5 l${-side * 6} 5`;
        svg("path", { d, stroke: "#e6eef8", "stroke-width": 2, fill: "none", opacity: three }, layer);
      }
    }
    this.mark(at(granules[11].x), 258, 70, WORDS[lang].granule);
  }

  /** Rubber chains with sulfur bridges, or melt chains with hard domains. */
  drawChain(p, x, i, one, two) {
    const sulfur = this.mechanism.id === "C7";
    const d = sulfur ? `M${x - 13} ${p.y + 4 * Math.sin(i)} q6 -8 13 0 t13 0` : `M${x - 12} ${p.y + 6} q6 -7 12 0 t12 0`;
    svg("path", { d, stroke: sulfur ? "#c3d0e2" : "#b9b2f0", "stroke-width": 1.1, fill: "none", opacity: 0.2 + 0.5 * one }, this.layer);
    if (two <= 0.02) return;
    if (sulfur) svg("circle", { cx: x, cy: p.y, r: 3.6 * two, fill: "#facc15" }, this.layer);
    else svg("rect", { x: x - 6 * two, y: p.y - 2.6, width: 12 * two, height: 5.2, rx: 1.5, fill: "#e0dcff", transform: `rotate(${p.turn} ${x} ${p.y})` }, this.layer);
  }

  drawMarks(at, bridges, two, cracked) {
    const { granules, pairs, points, bubbles } = SCENE;
    const text = this.mechanism.stages[this.stage].mark[this.lang];
    let p = { x: 420, y: 264 };
    if (bridges && this.stage === 2) {
      if (!cracked) return;
      const [a, b] = pairs.filter(([a, b], n) => broken(n) && a.y > 200 && b.y > 200).pop();
      p = { x: (a.x + b.x) / 2, y: 246 };
    } else if (bridges && this.stage === 1) {
      const bubble = nearest(bubbles, 420, 225);
      p = { x: bubble.x, y: bubble.y + 10 - 8 * two };
    } else if (bridges) {
      const { x, y, corners } = granules[14];
      return this.mark(at(x) + corners[1][0], y + corners[1][1], 430, text);
    } else if (this.stage === 1) {
      p = nearest(points, 420, 262);
    }
    this.mark(at(p.x), p.y, 430, text);
  }

  mark(x, y, textX, text) {
    for (const [stroke, width] of [["#090d14", 3], ["#93a7c0", 1.2]]) {
      svg("path", { d: `M${x} ${y} L${textX} 304`, stroke, "stroke-width": width, fill: "none" }, this.layer);
    }
    svg("text", { x: textX + 5, y: 308 }, this.layer).textContent = text;
  }
}
