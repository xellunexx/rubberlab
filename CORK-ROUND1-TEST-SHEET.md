# Cork round 1: test sheet

This sheet goes with `CORK-FIRST-RECIPES.md`, which says what to make and how much to load into
the mould. Write every number into `CORK-ROUND1-DATA.xlsx`; it calculates density, the true cork
share and the pass / fail for each plate.

**Read first.**
- **Use:** floor / playground surface. **Pass rule (round 1):** a plate at **38 % true cork or more**
  reaches **≥150 % stretch and ≥3 MPa** (median of at least 3 valid pieces). Tear (≥15 kN/m),
  Shore A (50–70), compression set (≤25 %), squeeze stiffness, spring-back and shock recovery (≥90 %)
  are measured and used to **rank**; they do not decide pass or fail. A plate that cracks in the bend
  check **cannot be the winner**. All targets are **assumptions** and live on the
  workbook's `Targets` tab.
- Every standard below was checked against its scope: what it tests, specimen size, speed and
  conditions. **The edition and exact wording must still be confirmed by the test lab** (section 8).
- **Book the test-lab slot before you press.** As far as we know, ISO 23529 allows at most four weeks
  between curing and testing (the lab confirms). The waits below already use about 17–22 days for R1
  and R3.
- Only a person enters results. Nothing here has been measured yet.

---

## 0. Plates: 14, all 500 × 500 × 2.0 mm

| Recipe | Plate IDs | What changes between plates |
|---|---|---|
| Benchmark (bought cork + natural-rubber sheet, ~700 kg/m³, 2.0 mm) | BM | (reference; its cork share is unknown) |
| R1 natural rubber + cork | R1-00, R1-35, R1-40, R1-45 | whole cork at 0 / 35 / 40 / 45 % |
| R2 two-part PU + cork | R2-00, R2-35, R2-40, R2-45 | the same |
| R3 natural-rubber latex + cork | R3-00, R3-35, R3-40, R3-45 | the same |
| R3 side trial | R3P-40 | 40 % cork; same mix and charge as R3-40, but the latex is set onto the cork before pressing. Its 0-cork reference is R3-00 |

The `-00` plate of each recipe has **no cork**: it is the density reference. Every plate is pressed
onto **2.0 mm stops** with its **weighed charge** from the recipe sheet. One plate gives every core
specimen below, with spares. All plates use the same fine 0.2–0.5 mm cork.

**Two times matter:**
1. **Weigh and measure (section 1) right after the plate cools** (R2: after its post-cure), while
   the dried cork has not taken up water yet. Water picked up later would count as binder and make
   the cork share look too low.
2. **Mechanical tests:** R1 and R3 wait 15–20 days after pressing, R2 at least 7 days after casting.
   Then hold every plate at **23 ± 2 °C and 50 ± 5 % RH** (ISO 23529) for **at least 40 h, and until
   it changes less than 0.1 % in mass over 24 h**, whichever is later. The 40 h is our rule, taken
   from ASTM D618 Procedure A.

---

## 1. FIRST, on every plate: density, true cork share and voids

Do this before you cut any test piece. It tells you what you actually made.

1. Record the **charge** that went in and **weigh the flash** that came out. Look at the flash under
   a 10–20× magnifier: if it has **no cork grains**, it is binder only: enter `Y`. If it holds cork,
   enter `N`. The workbook starts R2 at `Y` and the R1 and R3 cork plates at `N`, because their cork is
   already bound into the sheet before pressing. What you see decides, not the default.
   - R1: the "cork actually loaded" is the cork added **minus the cork swept from the mill tray**,
     shared out over the portion. The workbook needs the charge split into binder and cork:
     cork in charge = charge × cork that stayed ÷ (portion + cork that stayed).
   - R3: work out the split from the dry mix ratio of that portion.
2. Weigh the whole plate (to 0.1 g). Measure its thickness at 9 points (a 3 × 3 grid) and its length
   and width at 3 points each (ISO 23529). Measure the thickness again on the test day: it shows
   whether the cork springs back.
3. Optional cross-check only: the density of a 50 × 50 mm offcut by immersion (ISO 2781). The
   workbook shows how far it is from the whole-plate density but **does not use it**, because cut
   cork edges take up water.
4. The workbook calculates the **cork + void share**:

   **1 − f × plate density ÷ binder density**

   **f** = the binder part of what stayed in the plate (the flash is taken off the binder when it is
   binder only). **Binder density** = the 0-cork plate's density corrected for its own voids, so
   **every `-00` plate needs its void count too** (step 5). Until it has one, the share stays blank.

   Worked example (R1-40): charge 309.9 g masterbatch + 44.0 g cork, flash 4.0 g **with cork in it**
   (`N`), so the flash does not change the mix: f = 309.9 ÷ 353.9 = 0.876. The plate weighs 349.9 g, a
   density of 0.700. Against a void-free R1-00 density of 1.033 that gives
   1 − 0.876 × 0.700 ÷ 1.033 = **40.7 %** cork + voids. With 1.0 % voids counted, the true cork share
   is **39.7 %**.
5. **Voids are counted, not guessed.** Density alone cannot tell cork from air. This follows from
   the formula above (a calculation, not a test): it gives cork and voids as one number.
   Cut the plate in two places with a **fresh razor blade on a chilled piece**. Under a 10–20×
   magnifier, lay a 10 × 10 point grid over **at least 10 fields** across both cut faces
   (≥1000 points). Count a point as a hole only if it lands on an **empty cavity with a smooth wall,
   larger than a cork cell**; a grain torn out by the blade has a rough wall and is not a hole.
   Enter the points and the hits; the workbook gives the void %, its ± range, and the **true cork
   share = cork + void share − void %**. This is our method, not a standard.
6. On the same cut faces, look at the cork in the **top, middle and bottom third** of the thickness.
   If the cork has floated into one layer (stratified), the plate is **invalid**: mark it in the
   workbook. For R3, also bend an offcut: if it splits into layers, the plate is invalid.
7. The workbook marks a plate **"at 40 %"** if its true cork share is **38–42 %** (our tolerance),
   **"above"** if more and **"below"** if less.

**Limit:** the formula assumes the binder in a cork plate is as dense as in its 0-cork plate, so
make the 0-cork plate with the **same fillers** (R2: the same fumed silica).

---

## 2. Core tests: on EVERY plate, whatever the result

Cut **the Count in the table plus 2 spares** for each test. Every stacked piece uses the **same build
on every plate, the benchmark included**: 3 layers of the 2.0 mm plate, no glue. ISO 815-1 allows at
most 3 laminated discs and says results from different builds should not be compared. **Cut all
tensile and tear pieces along the same direction** (R1 and the benchmark: along the marked mill or
calender direction) and write the direction in the workbook.

| Property | Standard | Test piece | Count | Condition | Role |
|---|---|---|---|---|---|
| Tensile strength + elongation at break | ASTM D412 Method A, or ISO 37 | Dumbbell, **ASTM Die C** (the wider one), one 2.0 mm layer | 5 | 23 °C, 500 mm/min; stretch read from gauge marks, not crosshead travel | **GATE: ≥3 MPa and ≥150 %** |
| Tear strength | **ASTM D624 Die C** (angle piece), fixed for all plates | Die C, one layer; measure thickness at the tear line | 5 | 23 °C, **500 mm/min**; force ÷ thickness | rank (≥15 kN/m) |
| Hardness, Shore A | ASTM D2240 Type A, or ISO 48-4 | 3 layers = 6.0 mm; readings ≥12 mm from any edge, ≥6 mm apart | 5 readings | 23 °C; record the dwell time and use the same one for every plate | rank (50–70) |
| Compression set | ASTM D395 Method B, or ISO 815-1 | Disc 13.0 mm across × 6.0 mm (D395 Type 2), built from 3 layers | 5 | **25 % squeeze with the 4.5 mm spacer**, 22 h at 70 °C (a common condition; confirm), 30 min recovery, then measure | rank (≤25 %) |
| **Squeeze stiffness** (floor use) | ISO 7743 method (lubricated plates), on a **non-standard** 3-layer 6.0 mm × 29 mm disc (the standard piece is 12.5 mm high) | Disc 29 mm across, 3 layers | 3 | 23 °C. Run the ISO 7743 cycles to 25 % and record the stress at 10 % and 25 %. **Then one extra loading to 50 %** at the same rate: record the stress at 50 % and unload | rank; comparable within this round only |
| **Spring-back** (floor use) | none (our method) | the same discs, after the 50 % loading | 3 | 30 min after unloading: recovered thickness ÷ original thickness, in % | rank |
| **Shock: ball drop** | none (our method, see below) | Square 50 × 50 mm, 3 layers | 3 | 23 °C, steel ball 20 mm across (about 33 g), dropped from 500 mm | rank: height recovery must be ≥90 %; then rebound, **lower is better** (see below) |
| Quick bend check | none (in-house) | Strip 25 × 150 mm | 3 | Bend 180° around a **6 mm rod** at 23 °C (our choice: three times the thickness, so the outside stretches about 25 %) | no cracks, no layers splitting. **A plate that cracks or splits cannot be the winner** |
| Look at the broken ends | none (in-house) | the broken tensile pieces | all | 10–20× magnifier, same magnification every time: count 50 grains on each of 3 pieces as **torn through** (the binder stuck) or **pulled out clean** (it did not). Write the % torn through and keep a photo | record only; guides round 2 |

**Stack height:** measure every 3-layer stack. If it is outside **6.0 ± 0.2 mm** (for example because
a plate came out thicker), the 4.5 mm spacer no longer gives 25 %: use a spacer of 0.75 × the stack
height and mark the result **non-standard** in the notes.

**Ball drop, step by step** (in-house; it compares our plates with each other and with the benchmark):
1. Lay the stack on a thick, level steel or stone plate. Hold it only with tape at two corners, so it can
   still spread. Measure its height at the centre (**H1**). **Weigh the ball** and write it down.
2. Drop the ball from 500 mm (bottom of the ball to the top of the stack) onto the centre, through a
   loose clear tube or from a release clip. Do 3 drops that do not count, then 5 that do.
3. Film against a ruler, with the camera fixed level with it, and read how high the bottom of the ball comes back. **Rebound % = rebound
   height ÷ 500 × 100.** Enter the middle value of the 5 (test name `rebound`). High rebound means springy; **low rebound
   means it soaks up the shock**, which is what a playground floor is for, so lower ranks better (decided by Xel, 20 December 2026).
4. Wait 30 min and measure the height at the same spot (**H2**). **Height recovery % = H2 ÷ H1 × 100**
   (test name `impactrecovery`). Enter a crack in the notes.
5. This is a gentle hit (about 0.16 J). **If every plate recovers more than 98 %, the test has not told them
   apart:** repeat it on all plates with the same heavier ball and note its weight.

The 90 % is the project's assumed shock target. The published 82.7 % for agglomerated cork came from a
different impact method, so do not compare the two directly. A lab can run a standard rebound test instead (ASTM D2632 or
ISO 4662); ask which thickness it needs. This is also **not** the EN 1177
playground test.

**The workbook uses the median** of the valid pieces, as ISO 37 and ASTM D412 report. If the lab
sends only its own report, enter its individual piece values.

**Throw out a piece (mark it invalid, use a spare)** if it breaks in or at the grip, slips, breaks
at a visible hole or flaw, the tear runs off its path, a hardness reading lands near an edge or
hole, or a disc cracks or slides.

### How to read pass / fail

- **PASS** = a plate at 38 % true cork or more (column "at 40 %?" = yes or above), with at least
  3 valid tensile pieces, median tensile ≥3 MPa and median elongation ≥150 %, and not marked invalid.
  A plate above 42 % that passes counts, because more cork is the harder case.
- **FAIL** = a plate at 38–42 % that misses the gate.
- **COMMERCIAL LEVEL** = decided before testing, for the case that the **bought benchmark itself misses
  the gate**. The gate does not move. A plate at 38 % or more that misses the gate gets this label if
  its median strength **and** its median stretch each reach the target or the benchmark's median,
  whichever is lower. It is **not a pass**: it gets no second batch unless Xel decides so.
- **A plate that cracks in the bend check cannot be the winner**, even if it passes. The workbook shows
  this next to PASS, and asks for the bend check if it is missing.
- A plate **above 42 % that fails**, or **below 38 %**, was not tested at 40 %: it is neither a pass
  nor a fail. If no plate of a recipe lands at 38 % or more, that recipe was not tested at 40 %.
- If several plates pass, rank them on shock (recovery, then low rebound), tear, set, squeeze stiffness
  and spring-back. **The first plate to pass is not automatically the winner.** Also write down, for each recipe,
  the material cost per m² and the press time per plate, and weigh them before choosing.
- **The winner is made again as a second, independent batch** (rows `W2-…` in the workbook) and must
  pass the core tests again before section 3.

---

## 3. Outdoor screens: only for the winner, after its second batch passes

These are slow and costly, so they run only on a winner. Test **one plate**, the winner's 40 % plate,
with its 0-cork plate as control. For each screen: 3 exposed pieces plus 3 unexposed pieces kept at
23 °C. Then retest tensile, elongation and hardness, and compare.

**Agree each pass limit with the lab and write it down BEFORE testing.** Our only target is
"usable outdoors", so we do not yet have a number for it.

| Screen | Standard | Condition (confirm with the lab) |
|---|---|---|
| Water soak | ASTM D471 / ISO 1817 | Distilled water, e.g. 168 h at 23 °C; record the mass and volume change |
| UV | **Fluorescent UV: ASTM G154 / ISO 4892-3**, or **xenon arc: ASTM G155 / ISO 4892-2** | The lab's standard cycle and hours |
| Heat ageing | ASTM D573 / ISO 188 | Air oven, e.g. 168 h at 70 °C |
| Cold | ASTM D2137 / ISO 812 (brittleness), plus freeze–thaw cycles (no standard) | e.g. cycles between −20 °C and 23 °C; agree the number |
| Ozone, **R1 and R3** (both natural rubber) | ASTM D1149 / ISO 1431-1 | The lab's standard ozone level, stretch and time |
| Flex fatigue (last) | ASTM D430 / ISO 132 (De Mattia), or ASTM D813 | The lab's cycles. **Needs its own moulded, grooved strips; they cannot be cut from the 2.0 mm plates.** Get the size from the lab and make the mould before the second batch |

**Later, for the finished floor product (not round 1):** wear (abrasion, e.g. ISO 4649), wet slip
resistance, and, for playground surfacing, impact attenuation per EN 1177. These need the final
product thickness and build, not 2 mm plates.

---

## 4. Order

0. Before pressing: measure the cork's grain density (recipe sheet, Step 0b), run the small trials
   (Step 0c) and book the lab slot.
1. Right after pressing: **weigh and measure** every plate (section 1, steps 1–2).
2. Void count, layer check and true cork share: every plate, the `-00` plates included.
3. Wait (each recipe's own wait), then condition.
4. Measure the thickness again; quick bend check.
5. Tensile and elongation, then tear, hardness, compression set, squeeze stiffness, spring-back
   and the ball drop: every plate, the benchmark included.
6. Decide pass / fail and rank.
7. Make the winner again (second batch), repeat steps 1–6 on it.
8. Outdoor screens on the winner only, with flex fatigue last.

---

## 5. Per recipe: what to watch

- **R1 natural rubber.** Record the rheometer t90 for each cork portion. Add the cork last on the
  mill with few passes, weigh the cork swept from the tray, and vent the press 2–3 times.
- **R2 polyurethane.** Press the trial plate first (Step 0c) and check that the mould closes onto its stops.
  **Bubbles void the result**: the void count matters most here. Make the
  0-cork plate with the same fumed silica. Record the grams poured and the flash. Test 7+ days after
  casting.
- **R3P-40 side trial.** Write down the water fraction of the crumbs. Dry the pressed plate at 50 °C to
  steady weight **before** you weigh and measure it. Look for seams between crumbs on the cut face and in
  the bend check. Compare it with R3-40 only.
- **R3 latex.** Pour only the charge plus 3 % for edge trim, not the whole portion. Cast each plate as one layer with thickener so the cork stays mixed; check the cut
  face for floating cork. Dry fully (finish at about 50 °C) before trimming to the charge, because
  leftover water counts as binder. Stretch and compression set are the likeliest failures.

---

## 6. Safety

- **R2 isocyanate (Part A).** The reference system's Part A is classed H330, fatal if inhaled: read the
  safety sheet of the product you buy. EU diisocyanate training (Regulation 2020/1149) **before** anyone mixes it.
  Make a written exposure assessment. Gloves, extraction and suitable breathing protection, especially for
  warm mixes; the vacuum pump's exhaust goes into the extraction. Keep it away from water.
- **Dry cork dust and fumed silica** can be breathed in, and cork dust burns: use extraction, keep it
  away from sparks, and watch the drying oven temperature.
- **R1:** the mill's nip point needs a trained operator and guards. Carbon black, antiozonant and wax
  dusts need extraction. Follow the antiozonant's safety sheet. If the compounder can only offer 6PPD,
  stop and ask Xel: it stains, and its breakdown product is toxic in water.
- **Hot press (R1, R3):** steam bursts out when you vent; wear heat-resistant gloves and a face shield.
- **R3:** natural-rubber latex can cause allergy; anyone sensitised should not handle it.
- Calibrate the press stops, micrometers, scales and test machine before the round.

---

## 7. Who does what (likely)

- **In-house:** charge, tray-cork and flash weighing, plate size and density, the void count, the
  layer check, the bend check, the ball drop, the broken-end look (and hardness, if you own a Shore A durometer).
- **Test lab:** tensile, tear, hardness, compression set, squeeze stiffness, spring-back, and all
  outdoor screens.

---

## 8. Ask the test lab BEFORE starting

- [ ] Which edition of each standard do they use? Write it in the workbook's `Standard + edition` column.
- [ ] Do they have an ASTM D624 **Die C** cutter and an ASTM **Die C** dumbbell cutter?
- [ ] Do they accept the **3-layer build** for hardness, compression set and the 29 mm squeeze disc?
- [ ] Do they have the **4.5 mm spacer** for D395 Type 2 discs, and can they shim it for a stack that
      is off 6.0 mm?
- [ ] Squeeze test: ISO 7743 cycles to 25 %, **then one extra loading to 50 %** and a 30 min
      recovery reading. Agreed?
- [ ] Does their ISO 7743 report at 10 % and 20 %? We ask for 10 % and 25 %. Can they give all three?
- [ ] Can they run a standard rebound test (ASTM D2632 or ISO 4662), and at what thickness?
- [ ] What hardness dwell time do they use?
- [ ] Compression set at 22 h and 70 °C: agreed?
- [ ] Can they send **each piece's value**, not only the median?
- [ ] Hours and temperatures for water, UV, heat, cold, ozone and flex, **and the pass limit for each**.
- [ ] Longest time allowed between curing and testing (ISO 23529; we believe four weeks). Can they
      start inside it for every plate?
- [ ] Flex fatigue: the size of the moulded, grooved strip, and who makes the mould?
- [ ] Price and turnaround for 14 plates × the core tests, plus one repeat batch.
