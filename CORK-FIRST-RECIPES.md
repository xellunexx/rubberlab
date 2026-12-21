# Cork rubber — three first recipes to try (round 1)

**Read this first.** No published recipe proves a sheet that is 40 % cork by volume *and*
stretches 150 % *and* is 3 MPa strong *and* lasts outdoors, all at once. These are **first trial
recipes**, not proven ones. Every number below is from a published source, calculated from one, or
marked as our own choice.
Nothing here has been pressed or tested by us ("not measured").

How to test the plates: `CORK-ROUND1-TEST-SHEET.md`. Where to write the results: `CORK-ROUND1-DATA.xlsx`.

**Use:** floor / playground surface. **Round-1 pass rule:** a plate at 38–42 % true cork reaches
**≥150 % stretch and ≥3 MPa strength** (median of the valid pieces). A plate above 42 % that
reaches it also passes, because more cork is the harder case. Tear, hardness, compression set,
squeeze stiffness and spring-back are measured and used to rank the recipes; they do not decide pass
or fail in round 1. Shock (ball drop) is measured and ranked too, and a plate that cracks in the bend
check cannot be the winner. All targets are assumptions.

---

## Step 0: buy a benchmark before you mix anything

Buy a ready-made **cork + natural-rubber sheet, ~700 kg/m³ grade** (sold as vibration or gasket
sheet; its maker's figures are >200 % stretch, >2.0 MPa, set <15 %), **2.0 mm thick**. It runs
through exactly the same tests as our plates (plate `BM` in the workbook). If only another thickness
exists, write down the build you used; its hardness and set are then not directly comparable.

Why: it is a **strength and stretch reference** for a commercial cork-rubber. Its cork share is
**not known**: there is no 0-cork reference for it, and its density alone puts it anywhere from
about 37 % to 47 % cork, and that range holds only if the maker did not crush the cork (crushed cork
is denser, so the share would be higher). So it tells us what a maker reaches, not exactly what 40 %
reaches.

**If the benchmark itself misses the gate** (decided now, before any test): the gate stays at 3 MPa
and 150 %. A recipe that misses the gate but does at least as well as the bought sheet is labelled
**"commercial level", not "pass"**. The exact rule is in the test sheet, section 2.

## Step 0b: measure the cork before you weigh any charge

Every cork charge below assumes that one whole grain weighs **0.20 g per cm³**. If your grains are
heavier, the charge does not fill its space and the plate has holes: at 0.25 g/cm³, the 44 g charge of
a 40 % plate leaves about 5 % voids. If they are lighter, there is too much cork and the mould must crush
it to close. Use your own dried, sieved cork. There are three checks, and **the third one decides**:

1. **Poured weight, 5 minutes.** Pour cork loosely to 100 ml and weigh it. Loose grains normally fill at
   least about half the space, so one whole grain should weigh no more than about **twice** the poured figure.
2. **Oil, 30 minutes: a first look only.** Pour about 150 ml of light mineral oil into a 250 ml measuring
   cylinder, with a disc of wire mesh on a rod already in the oil. Read the level (**V1**). Lift the mesh, add
   **5.00 g** of the dried cork, push it under with the mesh, and tap until no more bubbles rise. Read the
   new level (**V2**) within a few minutes. **Grain density = 5.00 ÷ (V2 − V1)**. Do it three times with
   fresh cork and take the middle value. Oil also enters cut-open cells, so this can read too high.
3. **Cured puck: this gives the number for the workbook.** It measures the space the cork takes up inside
   a cured binder, which is what fills the mould.
   - Mix recipe 2 binder (A, B and silica in the R2 ratio). Cast one puck **without cork**, and two pucks
     from **33 g of binder + 4.0 g of cork**. Degas them like a plate and let them cure without pressing. Recipe 2's
     safety set-up must be in place first. Until then, a two-part casting silicone that cures at room
     temperature can stand in: the calculation is the same.
   - Weigh each puck (**m**). For its volume (**V**), put a beaker of water on the scale, press zero, and push
     the puck just under the water with a thin wire. The grams shown are the puck's cm³.
   - Binder density **d** = m ÷ V of the puck without cork.
   - **Cork density = (m × 4 ÷ 37) ÷ (V − m × 33 ÷ 37 ÷ d).** Example: m = 35.0 g, V = 60.0 cm³ and
     d = 1.094 give 0.120 g/cm³.
   - Cut the pucks open. If there are bubbles, make them again: trapped air makes the cork look too light.
   - If the two cork pucks agree within 10 %, use their average. If not, make two more. If they still
     disagree, stop and ask a lab to measure the grains by micro-CT.

Type the puck value into the workbook (`Targets` tab, "cork grain density"): the planned cork grams change
by themselves. By hand: **cork g = table value × your density ÷ 0.20**. Scale the "cork per 100 g"
columns the same way. The binder grams do not change. **Weigh no plate charge before this number exists.**
These are our methods, not standards. Milled rubber may fill the cut cells differently from a liquid, so
the first R1 plate also checks itself.

## Step 0c: small trials before the 14 plates

| Trial | How | Go on if |
|---|---|---|
| **Heat** | Put 5 g of dried cork in a covered dish at 150 °C for the planned press time, and 5 g at 140 °C. Weigh before and after, and compare the colour with fresh cork | it loses less than 1 % and does not darken. If 150 °C fails and 140 °C does not, press at 140 °C |
| **Packing, R1 and R3** | Before milling or stirring cork into the real portions, take 100 g of cork-free compound (R1: from the spare of the R1-00 portion, which may mean two mill visits; R3: 100 g dry, from the trial batch below), add cork at the 40 % rate, and press a small piece, **150 × 150 × 2.0 mm** (9 % of the R1-40 or R3-40 charge) | the mould touches its stops all round, and the cut face shows whole grains and no holes |
| **Packing, R2** | One full-size throwaway plate with the R2-40 charge | the same, at light pressure, and everything fits inside the pot life |
| **Latex, R3** | Mix a separate trial batch of about 500 g wet, enough for this and the packing trial; it is not in the amounts of recipe 3. Put 100 g in a jar, and 100 g more with cork at the 40 % rate. Write down pH and how long it takes to run through a funnel, at the start and after the hours a plate needs. Then pour it through a fine sieve | no lumps, no layers, and the pH falls by no more than 0.5 |

**If a packing trial does not close, or the grains are crushed:** cut the extra cork from 10 % to 5 %, then to
0 %, and try again. Cork is elastic only up to about 5–7 % squeeze, and 10 % extra asks for about 9 %.
Change R1 and R3 together, because the workbook has one setting for both. The limits in this table are our choice.

---

## How round 1 controls the cork share: the binder load sets it

Every plate is pressed in the 500 × 500 mm mould **closed on 2.0 mm stops**, so the space inside is
fixed at **500 cm³**. The binder cannot be squeezed smaller; the cork can, and fills what is left.
So **the binder you load sets the cork share**: a plate with 300 cm³ of binder is 40 % cork, as long
as there is enough cork to fill the other 200 cm³.

- The cork is loaded at the mass that fills its space whole, from the grain density (0.20 g/cm³ until
  you measure yours, Step 0b), **plus 10 % extra cork**. The extra is squeezed a little when the mould
  closes. It does not change the share, because the binder sets that, and it covers grains up to 10 %
  heavier than measured. The void count catches any holes that are left.
- Each recipe makes plates at **35 %, 40 % and 45 % cork**, plus a **no-cork plate (`-00`)**. The
  `-00` plate is the density reference for the share calculation. The 35 % and 45 % plates show the
  trend and catch a near miss.
- **Cork plates get exactly the planned binder, with no extra.** With 3 % extra binder and no flash, a
  "40 %" plate would land at 38.2 %, at the edge of our 38–42 % window. Only the **`-00` plates** keep
  3 % extra binder, because nothing else in them can fill the mould. If a cork plate still loses 3 % of
  its binder as flash, it lands at 41.8 %, inside the window. **Weigh the flash of every plate.**
- 2.0 mm also suits the tests: one layer is the tensile piece, and 3 layers make the 6.0 mm the
  hardness and compression-set standards need.
- **Mould release:** use a release agent the binder supplier approves (PU sticks hard to bare steel).
  If you use release film instead, raise the stops by the film thickness: two 0.1 mm films make a
  2.0 mm gap into 1.8 mm and spoil every charge.
- **Why not crushed cork?** We first planned half- and fully-crushed plates. With that much cork
  (61–71 % of the volume before pressing), a mill mix crumbles and a latex mix cannot be poured, and
  cork springs back after the mould opens. Crushed or pre-densified cork is a round-2 question.

**Densities used** (our calculation from ingredient densities): R1 masterbatch 1.033, R2 binder
(A + B + silica) 1.094, R3 dry compound 0.932 g/cm³; whole dried cork 0.20 g/cm³ (assumed until
you measure it, Step 0b).
The 0-cork plates measure the binder densities for real, and the share is worked out from those.

---

## RECIPE 1 — Natural rubber + fine cork (best evidence; needs a hired rubber mill)

The only route where real cork was measured with stretch, strength, tear and hardness all inside
target in one study: about 5–7 MPa, ~577 % stretch, tear ~26–28 kN/m and hardness 60–64, read off
that paper's graphs. The catch: that study hides its cork dose, and our press (~4.8 MPa) is below
the ~15 MPa it mostly used.

**Masterbatch (no cork). Enough for the 4 plates, with 50 % spare for mill losses:**

| Ingredient | phr | grams | Source |
|---|---|---|---|
| Natural rubber (SVR CV grade) | 100 | 1573 | tyre-crumb NR study |
| Carbon black N330 | 20 | 315 | study used 30; 20 keeps it softer |
| Zinc oxide | 5 | 79 | study |
| Stearic acid | 3 | 47 | study |
| Sulfur | 2 | 31 | study |
| Accelerator TBBS | 1.5 | 24 | study |
| Accelerator **TBzTD** (replaces the study's 0.25 phr TMTD) | 0.57 | 9 | TMTD forms a carcinogenic nitrosamine; TBzTD is the usual safe swap. 0.57 = the same number of molecules (our calculation): **the compounder confirms the dose** |
| Antioxidant TMQ (*our addition, for outdoors*) | 1 | 16 | published dose 0.5–2 |
| Antiozonant, **non-staining, not 6PPD** (*our addition*) | 2 (placeholder) | 31 | **the compounder picks the type and the dose**. 6PPD stains, breaks down into a product that is toxic in water, and is on the EU list of planned restrictions (not a ban yet) |
| Protective wax (*our addition*) | 2 | 31 | published dose 1–2 |
| Process oil (*our addition, softener*) | 5 | 79 | published up to 6 |
| **Total** | **142.07** | **2234** | |

**Plates (2.0 mm; cork = dried, fine, 0.2–0.5 mm, dust sieved out):**

| Plate | Cork share | Masterbatch portion g | Cork per 100 g masterbatch | Charge: masterbatch g | Charge: cork g | **Charge total g** | Planned density g/cm³ |
|---|---|---|---|---|---|---|---|
| R1-00 | none | 798 | 0 | 532.0 | 0 | **532.0** | 1.033 |
| R1-35 | 35 % | 504 | 11.47 g | 335.7 | 38.5 | **374.2** | 0.748 |
| R1-40 | 40 % | 465 | 14.20 g | 309.9 | 44.0 | **353.9** | 0.708 |
| R1-45 | 45 % | 426 | 17.42 g | 284.1 | 49.5 | **333.6** | 0.667 |

**Steps**
1. Dry the cork at 103 °C to steady weight and keep it in a sealed container until used; water turns
   to steam blisters in the press.
2. At the hired mill, mix the masterbatch. Split it into the **portion sizes in the table** (they are
   in proportion to each plate's charge, so every portion has the same 50 % spare).
3. Weigh each portion. Mill in its cork (**cork per 100 g masterbatch** × portion g ÷ 100). Add the
   cork **last, with a wide gap and as few passes as possible**, because milling breaks the grains.
   **Sweep up and weigh the cork that falls into the tray**, and take it off the cork added: the
   workbook needs the cork that really went in.
4. **Ask the mill to run a rheometer (t90 at 140 °C and at 150 °C) on each cork portion**, plus the
   masterbatch. **Press at 140 °C if its t90 is 30 minutes or less**; otherwise at 150 °C, if the cork
   passed the heat trial (Step 0c). Use one temperature for all four plates.
5. Rest overnight. Mark the mill direction on each sheet. Cut each plate's **charge** from its portion
   and weigh it to the gram. If cork fell into the tray, do not cut the table's total, because that
   would add binder. Cut **charge = table masterbatch g × (portion + cork that stayed) ÷ portion**.
   Sheet the charge out close to the size of the mould: a mix this full of cork flows poorly.
6. Press at the **temperature chosen in step 4, onto the 2.0 mm stops**, for t90 plus a few minutes. Bump the press open 2–3
   times to let steam out.
7. **Weigh and measure the plate right after it cools**, while the cork is still dry (test sheet,
   section 1). Then wait 15–20 days before the mechanical tests.

**Main risks:** 40 % cork in natural rubber is not proven. **Cork starts to break down in air at about
150 °C**; the study behind this recipe did cure cork in natural rubber at 140–180 °C, so this is a reason
to prefer 140 °C, not to stop. Natural rubber cracks in sun and ozone;
the antiozonant and the wax fight this. Non-staining antiozonants usually protect less than 6PPD, so
the ozone screen decides. Carbon black makes this sheet **black**, not cork-coloured.

---

## RECIPE 2 — Two-part polyurethane + dried cork (fits YOUR shop, no mill)

Closest to what you already do with liquid binder: mixer, mould, oven, press, nothing hired.
The liquid wets the cork at low pressure, so the grains stay whole. The catch: **nobody has
published strength numbers for cast PU with cork**; this is the biggest bet of the three. The binder
alone is very strong (10 MPa, 600 % stretch, tear 35 kN/m).

**Binder:** a 60 Shore A two-component casting urethane, **MDI or hydrogenated-MDI type (NOT TDI, NOT MOCA)**.
The reference system is Sika TCC-5000A/5060B (hydrogenated MDI + DETDA curative; its Part A
safety sheet lists CAS 5124-30-1, classed **H330, fatal if inhaled**), mixed **100 A : 55 B by weight**. A stronger EU-sold option is Huntsman TECNOTHANE MPT-109
(65–70 Shore A, tear 30–80 kN/m). Avoid WEICON Urethane 60: its tear (10 kN/m) is too low.
**First confirm that you can buy the binder where you are.** Every gram in the table below belongs to this
product. For another one, work it out again: **binder g = 500 × (1 − cork share) × its density**, split by
its own mixing ratio.

**Cork: the same fine 0.2–0.5 mm cork as R1 and R3.** Coarser grains (up to 1 mm) in a 2 mm plate
leave only 2–4 grains through the thickness and tear notches into the dumbbell edges; one cork for
all three also keeps the recipes comparable. Fine cork thickens the mix, so degas well.

**Plates (2.0 mm). The grams are what goes INTO the mould. Mix 10 % more in the same ratio**, because
some always stays in the cup, on the stirrer and in the degassing pot:

| Plate | Cork share | Part A g | Part B g | Fumed silica g | Cork g | **Charge total g** | Planned density g/cm³ |
|---|---|---|---|---|---|---|---|
| R2-00 | none | 361.2 | 198.6 | 3.6 | 0 | **563.4** | 1.094 |
| R2-35 | 35 % | 227.9 | 125.3 | 2.3 | 38.5 | **394.0** | 0.788 |
| R2-40 | 40 % | 210.4 | 115.7 | 2.1 | 44.0 | **372.2** | 0.744 |
| R2-45 | 45 % | 192.9 | 106.1 | 1.9 | 49.5 | **350.4** | 0.701 |

**Steps**
1. **Dry the cork** at 103 °C to steady weight. Cool it in a **sealed container** and use it within
   30 minutes: 1 % of water regained on 40 g of cork makes about half a litre of CO₂ with MDI.
2. Use **dried or hydrophobic fumed silica**, and ask the supplier which part it goes into
   (it stops the light cork floating).
3. Check on a small trial that mixing, degassing and spreading fit inside the pot life (15–20 min).
   Then press **one trial plate with the R2-40 charge** (not one of the 14) and check that the mould
   **touches the 2.0 mm stops all round** at light pressure. The extra cork makes it harder to close.
   If it does not touch, cut the extra cork from 10 % to 5 % for all R2 cork plates (workbook,
   `Targets` tab) and try again. Do not simply press harder: cork collapses.
4. Weigh and mix A + B, fold in the cork, vacuum-degas. **Lead the pump's exhaust into the extraction.**
5. Put the release-coated mould **open** on a scale. Pour until the scale shows the charge, and
   **spread it evenly over the whole 500 × 500 mm with a notched trowel within 5 minutes**. Then
   close the mould **onto the 2.0 mm stops** at light pressure only (cork collapses above ~0.3 MPa).
   Write down the grams actually poured. **Weigh the flash.**
6. Cure 16–20 h at room temperature, then ≥6 h at 71 °C. Weigh and measure the plate after the
   post-cure. Test after 7 days.

**Main risks:** no cork strength data exists for this binder; CO₂ bubbles from damp cork; hardness
may go above 70. **Safety: the isocyanate (Part A) needs the mandatory EU diisocyanate training (Reg. 2020/1149),
a written exposure assessment, extraction, gloves and the breathing protection the safety sheet asks for.
Training alone does not make a badly ventilated room safe.**

---

## RECIPE 3 — Natural-rubber latex + cork (no mill, water-based)

Also fits your shop (mixer, tray, press; no mill). Water-based, no isocyanate. The closest published
analogue (natural latex + a light granule) reached **2.6 MPa at 33 parts filler**. The catch: the only
real latex + cork sheet stretched only 60 % (it was overloaded with cork), so **stretch is the
worry here**.

**Natural-rubber latex for round 1**, because it is the only latex with a published recipe with
numbers. Chloroprene (CR) latex weathers better and causes no latex allergy, but it cures differently
(mainly zinc oxide); it is a round-2 option if R3 passes on strength but fails outdoors.

**Compound. DRY grams, enough for the 4 plates and the side trial, with 50 % spare.** Buy every powder as a **ready
water dispersion** and the oil as an **emulsion**: dry powders stirred into latex will not
disperse. Wet grams of each = dry grams ÷ its solids fraction on the supplier's sheet.

| Ingredient | phr (dry) | grams (dry) | Source |
|---|---|---|---|
| Natural-rubber latex, dry rubber | 100 | 2241 | coffee-ground latex paper |
| Sulfur (dispersion) | 1.2 | 26.9 | same |
| Zinc oxide (dispersion) | 0.5 | 11.2 | same |
| Accelerator **ZBEC** (dispersion), the nitrosamine-safe swap for the paper's ZDEC | 1.0 | 22.4 | our dose; **the latex supplier confirms it** |
| Antioxidant (dispersion) | 1.0 | 22.4 | same paper / LANXESS |
| Light mineral oil (emulsion, softener) | 5 | 112.1 | our addition |
| **Total** | **108.7** | **2436** | |
| Antiozonant / wax (dispersion) | supplier's dose | — | natural rubber needs ozone protection outdoors; **no sourced dose for latex**, so use the supplier's |
| Thickener | supplier's dose | — | **keeps the light cork from floating** while the layer dries |

**Plates (2.0 mm; cork = the same fine 0.2–0.5 mm cork):**

| Plate | Cork share | Dry compound portion g | Cork per 100 g DRY compound | Charge: dry compound g | Charge: cork g | **Charge total g (dry)** | Planned density g/cm³ |
|---|---|---|---|---|---|---|---|
| R3-00 | none | 720 | 0 | 480.0 | 0 | **480.0** | 0.932 |
| R3-35 | 35 % | 454 | 12.71 g | 302.9 | 38.5 | **341.4** | 0.683 |
| R3-40 | 40 % | 419 | 15.74 g | 279.6 | 44.0 | **323.6** | 0.647 |
| R3-45 | 45 % | 384 | 19.31 g | 256.3 | 49.5 | **305.8** | 0.612 |

**Steps**
1. Stir the dispersions, the emulsion and the thickener into the latex, 10 min.
2. **Measure the compound's solids:** dry a 10 g sample at 105 °C to steady weight;
   solids fraction = dry g ÷ wet g.
3. For each plate, weigh a wet portion and stir in its cork:
   **cork g = wet portion g × solids fraction × cork per 100 g dry ÷ 100.**
   (Wet grams of portion = dry portion g in the table ÷ solids fraction.)
4. **Pour only the charge plus 3 % for edge trim, not the whole portion**:
   **wet mix to pour = dry charge total × 1.03 × (wet portion g + cork g) ÷ (wet portion g × solids
   fraction + cork g).** The spare in the portion is for the cup and the solids sample. If you poured
   the whole portion, the sheet would dry about 3 mm thick, and the piece trimmed to the charge would
   cover only two-thirds of the mould; dried latex does not flow to fill the rest.
   **Cast each plate as ONE layer** in a release-coated 500 × 500 mm tray, not as stacked thin
   layers, so there are no layers to fuse. Dry at room temperature, then **finish at about 50 °C to
   steady weight**: leftover water counts as binder in the share calculation and turns to steam in
   the press. Press within the same number of days for every plate, because the compound slowly
   pre-cures as it sits.
5. **Ask for a rheometer on a dried film** of the compound at the press temperature you pick
   (120–150 °C) and press for its t90 plus a few minutes.
6. Weigh the dried sheet and **trim a thin strip evenly off all four edges** until it weighs the
   plate's dry charge. If it is already lighter, do not patch it: write down the real grams. Press **onto the 2.0 mm stops**,
   vent the steam several times and cool under pressure.
7. Weigh and measure the plate right after it cools. Wait 15–20 days (the same as R1) before the
   mechanical tests.

### Side trial: one extra plate, `R3P-40` (latex set onto the cork first)

Same compound, same cork and same charge as `R3-40`; **only the method changes**. Instead of casting a
wet sheet, the latex is dried onto the cork grains while stirring, and the damp crumbs are pressed. The
idea is from US patent 2,607,747 (Armstrong Cork, 1952). **Why try it:** cork that is already coated
cannot float, and there is no wet sheet to dry and trim. **What the patent does not show:** its two
measured samples had far more cork than ours and stretched only 50 % and 60 % (about 2.2 and 2.9 MPa),
and both used a solvent, which we leave out. So this plate tests the method, not a proven recipe.

1. Take a fifth portion of the same compound: **419 g dry** (wet grams = 419 ÷ solids fraction).
2. Pour it over **66.0 g of dried cork** (15.74 g per 100 g dry compound; scale it with your measured
   grain density, like the other plates) and stir 5–20 min, until every grain is coated.
   Then spread a spoonful on white paper and look at **100 grains** at 10–20×. If fewer than 95 are coated,
   stir longer. Write the count down: it tells a bad coating from a bad idea.
3. **Keep stirring under a fan, at 50 °C at most**, until the latex sets and the mix is damp crumbs with
   **6–10 % water**. Hotter drying could start the cure. Judge it by weight: the dry content is 485 g, so
   stop when the mix weighs **516–539 g** (527 g = 8 % water).
4. Close it in a sealed container. Dry a 10 g sample at 105 °C to steady weight:
   **water fraction = (wet g − dry g) ÷ wet g**.
5. Load **323.6 ÷ (1 − water fraction)** grams (351.7 g at 8 % water). Spread the crumbs evenly over
   the whole mould, corners included. Loose crumbs stand several millimetres high, so set a loose
   **filling frame** on the mould, press them flat cold, and take the frame off. Press the same day.
6. Press onto the **2.0 mm stops** at the same temperature and time as `R3-40`. **Vent more often**: there
   is about 28 g of water in the charge, so expect more steam. Cool under pressure.
7. **Dry the pressed plate at 50 °C to steady weight before you weigh and measure it.** Water left in it
   would count as binder. Then wait and test it exactly like `R3-40`.

**Do not add toluene or another solvent**, although the patent does: the vapour is harmful and can catch
fire. **Watch for** weak seams between crumbs (bend check) and holes (void count).

**How to read it (decided before testing):** compare it with `R3-40` only. If both its median strength
and its median stretch are higher, this method replaces casting for recipe 3 in the next round. If it
passes the gate it counts like any other plate, and needs its own second batch made the same way.

**Main risks:** low stretch; cork floating to the top of the layer (check the cut face); steam
blisters; compression set was poor (43–69 %) in the analogue. Natural-rubber latex can cause protein
allergy. The lye wash of the cork, which doubled strength in the closest analogue mix (2.6 to 5.1 MPa), is left for round 2, so
that round 1 tests one thing at a time.

---

## Round 1 in one line

Measure the cork's grain density first (Step 0b), then run the small trials (Step 0c). Then **14 plates** (12 of ours, the side
trial `R3P-40` and the bought benchmark), all 2.0 mm, each loaded to its weighed charge.
Weigh and measure first, then the tests in `CORK-ROUND1-TEST-SHEET.md`. A recipe **passes** if a
plate at 38 % true cork or more reaches ≥150 % stretch and ≥3 MPa. A pass is then **made again as a
second, independent batch**, and must pass again before any outdoor test. If nothing passes, the
next knobs are: finer cork, the lye wash, CR latex, or a cork-rich core under a weather-proof rubber skin.

*Sources: every amount traces to a cited paper, patent or supplier data sheet in the research
pack, except those marked "our addition", "our calculation", "our dose" or "assumed". The charges
are our calculation and are checked by recomputing the share from each charge. Nothing here has
been pressed or tested by us.*
