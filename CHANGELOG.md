# Changelog

## Unreleased

### Upgrade

- Run `init-db` once on every existing database. Until then all commands answer `DB_NOT_INITIALIZED`, because
  migrations `0009`, `0010` and `0011` are new. They only add tables, triggers, indexes and a view; no stored row changes.

### Added

- Cork experiment ledger (`0009`, `rubberlab/cork/`), off unless `RUBBERLAB_ENABLE_CORK=1`. Commands:
  `python -m rubberlab.cork seed | fetch | propose | verdict | show`.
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
- A setting is refused in a sentence with a known source word (`others`, `et al.`, `B03`), but a bare name (`Smith pressed
  at 165 °C`) is not recognised. `2026 г.` can be taken for 2026 grams if such a setting exists.
- A setting is what the author declares. The database checks that the batch exists, not that it was made that way, and
  `MPa` or `kg/m3` can be a setting or a result, so the judge has to compare the name of a setting with the sentence.
- A trial that gave no test at all (the plaque fell apart) needs a `laboratory_test` row before its settings can stand in
  `tried`.
- `propose` accepts literature and
  our own laboratory results as evidence, not yet supplier data sheets or simulations.
