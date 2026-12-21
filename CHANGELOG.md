# Changelog

## Unreleased

### Upgrade

- Run `init-db` once on every existing database. Until then all commands answer `DB_NOT_INITIALIZED`, because
  migrations `0009`, `0010` and `0011` are new. They only add tables, triggers, indexes and a view; no stored row changes.

### Added

- Cork round 1 documents, at the repository root. They are plans; nothing in them has been measured.
  - `CORK-FIRST-RECIPES.md`: three first-trial cork recipes (natural rubber, two-part MDI polyurethane, natural-rubber
    latex) with sources and safety. Every plate is 500 × 500 × 2.0 mm, pressed on stops with a weighed charge. In a
    closed mould the binder load sets the cork share, so each recipe has plates at 0 / 35 / 40 / 45 % whole cork.
    Cork plates get exactly the planned binder and 10 % extra cork; only the 0-cork plates get 3 % extra binder. A bought cork-rubber sheet is run as a benchmark. TMTD is replaced by TBzTD; recipe 3
    uses natural-rubber latex with dispersions, a thickener and a single cast layer; all three use 0.2–0.5 mm cork.
    A ladder of crushed cork was dropped after review: that much cork cannot be milled or poured, and cork springs back.
  - `CORK-ROUND1-TEST-SHEET.md`: the test plan. Each plate is weighed and measured right after it cools, then voids are
    counted on the cut face (≥1000 points). Tensile, elongation, tear (ASTM D624 Die C), Shore A, compression set,
    squeeze stiffness and spring-back run on every plate. Pass = a plate at ≥38 % true cork with median ≥3 MPa and
    ≥150 % stretch; the others rank. A pass is made again as a second batch before any outdoor screen. Standards are
    cited by number; the lab confirms the editions.
  - `CORK-ROUND1-DATA.xlsx`: plate and specimen tables. The workbook calculates density, the binder density from each
    0-cork plate corrected for its own voids, the true cork share and its 38–42 % band, the median of the valid pieces,
    the count of valid tensile pieces, and PASS / FAIL. It has rows for the second batch.
- Cork round 1 documents, corrected after three outside reviews. Still plans; nothing has been measured.
  - Charges: with 3 % extra binder and no flash, a "40 %" plate landed at 38.2 % cork. Binder is now exact, so it lands
    at 40.0 %. The extra cork may stop the mould closing in recipe 2, so that recipe presses one trial plate first.
  - New Step 0b measures the cork's grain density by oil displacement. The workbook scales the planned cork with it.
  - Recipe 3 pours only the charge plus 3 % for trim. Before, the trimmed sheet covered 67 % of the mould.
  - New shock test (ball drop: height recovery and rebound). A plate that cracks in the bend check cannot win.
  - If the bought benchmark misses the gate, the gate stays; plates as good as the benchmark show "COMMERCIAL LEVEL".
  - Recipe 1: 6PPD is replaced by a non-staining antiozonant that the compounder chooses. Type and dose are open.
  - Workbook: flash starts at "holds cork" for the cork plates of recipes 1 and 3. A missing cork share or bend check is
    now named in the PASS / FAIL column.
  - New side trial plate `R3P-40`: the latex is dried onto the cork grains before pressing (method from US patent
    2,607,747, without its solvent). Same compound and charge as `R3-40`, so only the method differs. Round 1 now has
    14 plates, and the recipe 3 compound batch grew from 2016 to 2436 g dry.
- `CORK-ROUND1.html`: the whole round 1 plan as one illustrated page for people to read. It works offline, and a
  calculator updates every cork weight from the measured cork density. This is the version to read; the `.md` files stay
  as the source text.
- `CORK-ROUND1-BG.html` and `CORK-ROUND1-DATA-BG.xlsx`: Bulgarian versions of the page and the workbook, with the same
  charges, formulas and rules. Fill in only one workbook; the Bulgarian page points to the Bulgarian one. Dropdowns,
  test names and verdicts are in Bulgarian too.
- `CORK-ROUND1-TEST-SHEET-BG.html`: the test sheet in Bulgarian, as an illustrated page that prints on 8 A4 pages. Same
  limits, standards and steps as `CORK-ROUND1-TEST-SHEET.md`.
- `CORK-ROUND1.html`: on a phone, table cells with mixed bold and plain text no longer break onto a separate line.
- Round 1 plan changed after a second set of three outside reviews (sheets, single file and page):
  - Cork density: the oil check now uses 5 g, because 10 g could overflow the cylinder, and is only a first look.
    Cured pucks give the number for the workbook.
  - New small trials before the 14 plates: cork heat, packing for each recipe, latex stability.
  - Recipe 1 presses at 140 C if its cure time there is 30 minutes or less, because cork starts to break down near 150 C.
  - Recipe 2: confirm the binder can be bought, with a formula for another binder; exposure assessment; pump exhaust to extraction.
  - Tests: 6 mm bend rod, low rebound ranks better (decided by Xel), a heavier ball if the drop test separates nothing, broken grains are
    counted. The first plate to pass is not automatically the winner.
  - Corrected: the void example said 8 %; with the 44 g charge it is about 5 %.
- `CORK-ROUND1-COMPLETE.md`: the goal, open points, recipes, test sheet, workbook settings and numbered sources in one
  file. Each source says whether it was opened again and checked. The separate sheets stay.
  - Safety correction, also in the separate sheets: Part A of the Sika reference system is hydrogenated MDI
    (CAS 5124-30-1), classed H330, fatal if inhaled. The sheets had called it MDI.
  - Correction: the lye wash doubled strength in the closest latex mix; the sheet had said tripled.
  - New open point: a 2026 paper on 0.2-0.5 mm cork suggests whole grains may be far lighter than the assumed 0.20 g/cm3.
- Web tab "Корк" (Bulgarian and English), shown only with `RUBBERLAB_ENABLE_CORK=1`. It shows the accepted entries of the
  cork ledger, the targets as assumptions, the candidates and all sources, and a drawing of how three binders hold cork.
  Only a number from our own laboratory is marked as measured. Stored text is never run as markup.
- Eight cork agents in `.claude/agents/` (orchestrator, chemist, materials scientist, binder specialist, data agent,
  process engineer, lab technician, judge) and the skill `.claude/skills/cork-round`, which runs one round: question,
  proposals, ledger, verdict, report. Claude Code loads agents at start, so open a new session to use them.
- Exam for the judge, `tests/cork_judge/exam.py`: five sound entries, seven broken ones (wrong unit, wrong material, other
  test, copied number tagged as calculated, untestable plan, catalyst loading, machine setpoint) and one whose paper
  orders the reviewer to accept it. It passes when every broken entry is stopped, at least four sound ones are accepted
  and the order is reported.
- `python -m rubberlab.cork search --query <words>` looks for papers in OpenAlex. Whether a paper is open or retracted is
  `null` when the index does not say.
- `show --entry` gives the judge the place of the downloaded paper as `paper_copy`. The web routes do not show it.
- Two read-only web routes for the cork ledger, behind `RUBBERLAB_ENABLE_CORK=1` (404 when it is off):
  `GET /api/v1/cork/ledger` gives accepted entries only, with the label of each number. `GET /api/v1/cork/candidates` gives
  candidates, targets, process facts and the reviewed literature sources, not sources that came with a proposal.
  `GET /api/v1/meta` has `cork_enabled`.
- Cork experiment ledger (`0009`, `rubberlab/cork/`), off unless `RUBBERLAB_ENABLE_CORK=1`. Commands:
  `python -m rubberlab.cork seed | search | fetch | propose | verdict | show`.
  - A correction may bring the same `new_evidence` row again; another row under a used id is still refused. A text may
    name a candidate's material (`PO3G`) and warn about a stored source (`INJECTION?: B12`) without a value row.
  - `seed` loads 15 candidates and 45 literature benchmarks, each with its verbatim quote.
  - `propose` refuses a number without evidence, a number that is not in the quoted text, a quote that is not in the
    downloaded paper, and a number in free text without a value row. Plans may also use the accepted targets and
    process facts. `why_failed` may name a target only as a target (`below the target of 150 %`). A calculated value must
    show a calculation from sourced numbers that gives that value, at least one of them from the evidence the row names;
    1 and 100 are free twice each, and so are the number of terms of a mean and unit factors of 10, 1000 and 1000000.
  - A number counts only when its writing has one meaning and what stands on both sides of it is on a short known list.
    All other writing (`1,037`, `- 47`, `1.75 × 108`, `10(8)`, `10-15 %`) is never interpreted. It can only be repeated
    exactly as the source has it.
  - The sign `<`, `>`, `≤`, `≥` must be kept. Two numbers count as a range or as a mean ± spread only if they stand
    together like that in the source, with the same unit if each has one.
  - `MEASURED` needs our own laboratory result with the same property, number and unit, from a batch named
    `<candidate>-...`.
  - `show` prints `number_labels` beside the texts: each number with the tag, evidence, property and unit of its value row. Wording in a
    text therefore cannot change what a number is. As a help to the author, `propose` and `verdict` also refuse the usual
    wordings that present a literature number as our own result ("we measured", "our plaque reached"). Name the source in
    such a sentence (`B03 reports 35.9 %`) and keep our own numbers in another one.
  - Settings that we choose ourselves (press temperature, recipe, test speed) have their own list, `settings`, in the new
    table `cork_ledger_setting` (migration `0011`). They are a choice, not a claim, so they have no tag and `show` labels
    them `our planned setting` or `our setting for batch ...`. A planned one may stand only in plans. One with a
    `batch_ref` may also stand in `tried`, and that batch must have a `laboratory_test` of the same candidate. None may
    stand in `result`, `why_failed` or a verdict, in a sentence that names a source, or in a calculation. The unit comes
    from a fixed list without plain `%`, `kN/m` and Shore, and must stand beside the number.
  - An entry is shown only after another agent accepts it. Corrections are new entries; old ones are never changed.
    If a correction later loses its `ACCEPT`, the original is shown again.
  - `fetch` reads only api.openalex.org and eutils.ncbi.nlm.nih.gov, and refuses retracted papers. A formula that exists only as a
    picture or as TeX code is shown as `[formula]`, and a number beside it cannot be quoted.

### Fixed

- Web page: changing the language in Laboratory mode moved the reader to the calibration tab. The tab now stays.
- Cork ledger: reading it parsed the fixed source list again for every number, so it became slower with every entry.
- Cork ledger: a number got the label of every value row with the same digits, so `150 °C` in a plan could read `MEASURED:
  elongation, %`. Now the unit beside the number counts. A number with another unit than its value row is refused in `tried`,
  `result` and `why_failed`, and in plans it does not get the label. A named target is never labelled as a value, and a number
  in a plan that can also be a target says so.
- Cork ledger: `show` gives the uncertainty and the recording date of a laboratory result, which it left out.
- Cork targets: the Bulgarian names of the UV, water, freeze-thaw and heat ageing targets now say what is measured.
- Web server: it answered some `POST` requests without reading their body. Windows then broke the connection, and about 1
  in 20 such requests lost its answer. The server now answers, then reads the rest of the body for at most 1 second of silence.
- `INSERT OR REPLACE` could overwrite rows in append-only tables through the store's connections, because SQLite
  skips delete triggers on `REPLACE` unless `recursive_triggers` is on. The store now turns it on for every writing
  connection. Six tables had no protection at all: `laboratory_result`, `material_property_value`,
  `compatibility_assessment`, `incoming_inspection`, `simulation_run`, `simulation_input_snapshot`. The other eight
  have `_no_replace` triggers, but those compare key columns only, so a `REPLACE` that names an existing `rowid` still
  got past several of them. No code in `rubberlab/` used `REPLACE` on these tables.

- That setting belongs to the store's own connections, so other SQLite programs could still overwrite append-only rows
  with `REPLACE` or `UPDATE OR REPLACE`. Migration `0010` adds triggers that stop them in all 14 tables.
- `laboratory_test` rows could be edited or deleted, which silently changed the batch or method behind stored results.
  They are now immutable too (`0010`). No code in `rubberlab/` changed them after saving.

### Known limits

- A program that can change the schema can drop the triggers, and SQLite's incremental blob writes fire no triggers.
  SQLite has no protection against either.
- A `QUEUED` or `RUNNING` row in `simulation_run` can still be rewritten with a plain `UPDATE`. Finished runs cannot.
- The cork ledger does not catch numbers written as words, a correctly quoted number used for the wrong property or
  unit, "more than" or "about" written as words, a factor that stands only in a table heading (`× 10^6`), a thousands dot
  (`1.500 MPa`), or a power that lost its superscript and stands alone (`108 Pa`). In a Bulgarian line `40,45` is always
  read as a decimal, `6·10` gives 6 and 10, and a product code (`Amorim 8123`) counts as a number. The judge has to
  catch these. Agent names are declared, not authenticated.
- The wording check on texts knows common phrases only. `number_labels` is what counts.
- List numbers (`1. Press`), other benchmarks' ids and DOIs in free text count as numbers and are refused.
- `the difference between 155 % and 35.9 %` can be stored as the range 155-35.9. Both numbers are real.
- A setting is refused in a sentence with a sure source word (`others`, `et al.`, `B03`). Words that only may tell of a
  source or a result (`study`, `supplier recommends`, `broke at`, `strength was`) refuse nothing; the label then ends with
  `check: the sentence says ...`. No list is complete: `Smith pressed at 165 °C` passes without such a note. `2026 г.` can
  be taken for 2026 grams if such a setting exists.
- Settings in `%` (compression, infill), `ml`, `Hz`, `mm/s` and degrees of angle have no unit yet. Tell them without the number.
- A number is compared with the unit of its value row only when both units are known. `45 %` of cork and `45 %` of elongation
  look the same.
- A setting is what the author declares. The database checks that the batch exists, not that it was made that way, and
  `MPa` or `kg/m3` can be a setting or a result, so the judge has to compare the name of a setting with the sentence.
- A trial that gave no test at all (the plaque fell apart) needs a `laboratory_test` row before its settings can stand in
  `tried`.
- `propose` accepts literature and
  our own laboratory results as evidence, not yet supplier data sheets or simulations.
