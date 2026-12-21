# Elastic cork, round 1: goal, recipes, test sheets and sources

One file with everything. Version of 20 December 2026. **Nothing here has been mixed, pressed or tested
yet.** These are first trial recipes, not proven ones.

- **Part 1:** goal and open points
- **Part 2:** recipes
- **Part 3:** test sheet
- **Part 4:** the workbook: settings, plates, formulas
- **Part 5:** sources

# Part 1: Goal and open points

## The goal

> Еластичен, издръжлив на огъване, късане, шокорезистентен - КОРК.

Rubber-like cork that is elastic and resists **bending, tearing, shock and the weather**, each as far as
possible. It is for a floor or playground surface. This is a serious business project. Every family of
binder and structure gets a chance, natural or synthetic, and only real databases and sources are used.

**How round 1 checks the goal**

| Goal | Test | Target (assumed, not proven) | Role |
|---|---|---|---|
| Elastic | stretch at break | ≥150 % | **pass or fail** |
| Strong | tensile strength | ≥3 MPa | **pass or fail** |
| Enough cork | true cork share | 38 % or more (aim: 40 %) | **pass or fail** |
| Bending | 180° bend | no crack, no split | a plate that cracks cannot win |
| Shock | ball drop, height recovery | ≥90 % | ranks |
| Tearing | tear strength | ≥15 kN/m | ranks |
| Keeps its shape | compression set | ≤25 % | ranks |
| Weather | water, UV, heat, cold, ozone | limits to be agreed with the lab | only for the winner |

**The three routes:** R1 natural rubber (best evidence, needs a hired mill), R2 two-part polyurethane
(fits the shop, no published strength with cork), R3 natural-rubber latex (no mill, stretch is the
worry). `R3P-40` is a side trial of another way to make R3.

## Open points: settle these before the 14 plates

1. **The cork density is the biggest unknown.** Every cork charge assumes 0.20 g/cm³ for a whole grain.
   A 2026 paper used cork of exactly our size (0.2–0.5 mm) and gives two very different numbers:
   55–65 kg/m³ poured, and 0.74 g/cm³ by gas pycnometer, which also enters cut-open cells [S19]. If
   loose grains fill 50–60 % of the space, whole grains would be only about **0.09–0.13 g/cm³** (our
   calculation). Then 44 g of cork would need about 340–490 cm³ in a 200 cm³ space, and the mould would
   close only by crushing the cork. **The cured puck in Step 0b decides.**
2. **10 % extra cork may be too much.** Cork is elastic only up to about 5–7 % squeeze [S21], and 10 %
   extra asks for about 9 %. The packing trials in Step 0c settle it for each recipe. The "0.3 MPa"
   collapse limit in recipe 2 is our cautious figure, not a sourced one.
3. **Recipe 2's binder may not be for sale where you are.** The data sheet is from Sika's US site, and the
   EU alternative is a weak source [S8]. Another product means new binder grams.
4. **Recipe 2, Part A is dangerous.** Its safety sheet lists hydrogenated MDI, 7–13 %, classed H330, fatal
   if inhaled [S7]. It needs an exposure assessment, training, extraction and breathing protection.
5. **The replacement for 6PPD is not chosen.** Ask for a real **antiozonant**, not only a non-staining
   antioxidant: in one ozone test a phenolic antioxidant did no better than no protection [S12].
6. **The cork-in-rubber evidence is thin.** The study behind recipe 1 hides its cork dose, and its
   values were read off graphs [S1]. Recipe 2 has no published strength with cork.
7. **The lab still has to confirm** the standards' editions and the points in Part 3, section 8.

---

# Part 2: Recipes

**Read this first.** No published recipe proves a sheet that is 40 % cork by volume *and*
stretches 150 % *and* is 3 MPa strong *and* lasts outdoors, all at once. These are **first trial
recipes**, not proven ones. Every number below is from a published source, calculated from one, or
marked as our own choice.
Nothing here has been pressed or tested by us ("not measured").

How to test the plates: Part 3. Where to write the results: `CORK-ROUND1-DATA.xlsx` (Part 4).

**Use:** floor / playground surface. **Round-1 pass rule:** a plate at 38–42 % true cork reaches
**≥150 % stretch and ≥3 MPa strength** (median of the valid pieces). A plate above 42 % that
reaches it also passes, because more cork is the harder case. Tear, hardness, compression set,
squeeze stiffness and spring-back are measured and used to rank the recipes; they do not decide pass
or fail in round 1. Shock (ball drop) is measured and ranked too, and a plate that cracks in the bend
check cannot be the winner. All targets are assumptions.

---

### Step 0: buy a benchmark before you mix anything

Buy a ready-made **cork + natural-rubber sheet, ~700 kg/m³ grade** (sold as vibration or gasket
sheet; its maker's figures are >200 % stretch, >2.0 MPa, set <15 %) [S5], **2.0 mm thick**. It runs
through exactly the same tests as our plates (plate `BM` in the workbook). If only another thickness
exists, write down the build you used; its hardness and set are then not directly comparable.

Why: it is a **strength and stretch reference** for a commercial cork-rubber. Its cork share is
**not known**: there is no 0-cork reference for it, and its density alone puts it anywhere from
about 37 % to 47 % cork, and that range holds only if the maker did not crush the cork (crushed cork
is denser, so the share would be higher). So it tells us what a maker reaches, not exactly what 40 %
reaches.

**If the benchmark itself misses the gate** (decided now, before any test): the gate stays at 3 MPa
and 150 %. A recipe that misses the gate but does at least as well as the bought sheet is labelled
**"commercial level", not "pass"**. The exact rule is in Part 3, section 2.

### Step 0b: measure the cork before you weigh any charge

Every cork charge below assumes that one whole grain weighs **0.20 g per cm³** (cork is usually given as 0.12–0.24 [S20], but see Part 1, open points 1 and 2). If your grains are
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

### Step 0c: small trials before the 14 plates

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

### How round 1 controls the cork share: the binder load sets it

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

### RECIPE 1 — Natural rubber + fine cork (best evidence; needs a hired rubber mill)

The only route where real cork was measured with stretch, strength, tear and hardness all inside
target in one study: about 5–7 MPa, ~577 % stretch, tear ~26–28 kN/m and hardness 60–64, read off
that paper's graphs [S1]; the tear unit is our reading of the axis. The catch: that study hides its cork dose, and our press (~4.8 MPa) is below
the ~15 MPa it mostly used.

**Masterbatch (no cork). Enough for the 4 plates, with 50 % spare for mill losses:**

| Ingredient | phr | grams | Source |
|---|---|---|---|
| Natural rubber (SVR CV grade) | 100 | 1573 | tyre-crumb NR study [S2] |
| Carbon black N330 | 20 | 315 | [S2] used 30; 20 keeps it softer |
| Zinc oxide | 5 | 79 | [S2] |
| Stearic acid | 3 | 47 | [S2] |
| Sulfur | 2 | 31 | [S2] |
| Accelerator TBBS | 1.5 | 24 | [S2] |
| Accelerator **TBzTD** (replaces the study's 0.25 phr TMTD) | 0.57 | 9 | TMTD forms a carcinogenic nitrosamine [S15]; TBzTD is the usual safe swap [S16]. 0.57 = the same number of molecules (our calculation): **the compounder confirms the dose** |
| Antioxidant TMQ (*our addition, for outdoors*) | 1 | 16 | published dose 0.5–2 [S11] |
| Antiozonant, **non-staining, not 6PPD** (*our addition*) | 2 (placeholder) | 31 | **the compounder picks the type and the dose**. 6PPD stains, breaks down into a product that is toxic in water, and is on the EU list of planned restrictions (not a ban yet) [S24] |
| Protective wax (*our addition*) | 2 | 31 | published doses 1 and 1.5 [S12, S13]; 2 is our choice |
| Process oil (*our addition, softener*) | 5 | 79 | published up to 6 [S14] |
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
   to steam blisters in the press [S22].
2. At the hired mill, mix the masterbatch. Split it into the **portion sizes in the table** (they are
   in proportion to each plate's charge, so every portion has the same 50 % spare).
3. Weigh each portion. Mill in its cork (**cork per 100 g masterbatch** × portion g ÷ 100). Add the
   cork **last, with a wide gap and as few passes as possible**, because milling breaks the grains [S25].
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
7. **Weigh and measure the plate right after it cools**, while the cork is still dry (Part 3,
   section 1). Then wait 15–20 days before the mechanical tests.

**Main risks:** 40 % cork in natural rubber is not proven. **Cork starts to break down in air at about
150 °C**; the study behind this recipe did cure cork in natural rubber at 140–180 °C, so this is a reason
to prefer 140 °C, not to stop. Natural rubber cracks in sun and ozone;
the antiozonant and the wax fight this. Non-staining antiozonants usually protect less than 6PPD, so
the ozone screen decides. Carbon black makes this sheet **black**, not cork-coloured.

---

### RECIPE 2 — Two-part polyurethane + dried cork (fits YOUR shop, no mill)

Closest to what you already do with liquid binder: mixer, mould, oven, press, nothing hired.
The liquid wets the cork at low pressure, so the grains stay whole. The catch: **nobody has
published strength numbers for cast PU with cork**; this is the biggest bet of the three. The binder
alone is very strong (10 MPa, 600 % stretch, tear 35 kN/m).

**Binder:** a 60 Shore A two-component casting urethane, **MDI or hydrogenated-MDI type (NOT TDI, NOT MOCA)**.
The reference system is Sika TCC-5000A/5060B (hydrogenated MDI + DETDA curative [S6, S7]; its Part A
safety sheet lists CAS 5124-30-1, classed **H330, fatal if inhaled**), mixed **100 A : 55 B by weight**. A stronger EU-sold option is Huntsman TECNOTHANE MPT-109 [S8]
(65–70 Shore A, tear 30–80 kN/m). Avoid WEICON Urethane 60 [S9]: its tear (10 kN/m) is too low.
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
   (it stops the light cork floating [S10]).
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
may go above 70. **Safety: the isocyanate (Part A) needs the mandatory EU diisocyanate training (Reg. 2020/1149 [S23]),
a written exposure assessment, extraction, gloves and the breathing protection the safety sheet asks for.
Training alone does not make a badly ventilated room safe.**

---

### RECIPE 3 — Natural-rubber latex + cork (no mill, water-based)

Also fits your shop (mixer, tray, press; no mill). Water-based, no isocyanate. The closest published
analogue (natural latex + a light granule) reached **2.6 MPa at 33 parts filler** [S3]. The catch: the only
real latex + cork sheet with measured figures stretched only 50–60 % [S4] (it was overloaded with cork), so **stretch is the
worry here**.

**Natural-rubber latex for round 1**, because it is the only latex with a published recipe with
numbers. Chloroprene (CR) latex weathers better and causes no latex allergy, but it cures differently
(mainly zinc oxide); it is a round-2 option if R3 passes on strength but fails outdoors.

**Compound. DRY grams, enough for the 4 plates and the side trial, with 50 % spare.** Buy every powder as a **ready
water dispersion** and the oil as an **emulsion**: dry powders stirred into latex will not
disperse. Wet grams of each = dry grams ÷ its solids fraction on the supplier's sheet.

| Ingredient | phr (dry) | grams (dry) | Source |
|---|---|---|---|
| Natural-rubber latex, dry rubber | 100 | 2241 | coffee-ground latex paper [S3] |
| Sulfur (dispersion) | 1.2 | 26.9 | [S3] |
| Zinc oxide (dispersion) | 0.5 | 11.2 | [S3] |
| Accelerator **ZBEC** (dispersion), the nitrosamine-safe swap for the paper's ZDEC | 1.0 | 22.4 | our dose ([S3] used 1.5 phr ZDEC; ZBEC as the safe swap: [S17, S18]); **the latex supplier confirms it** |
| Antioxidant (dispersion) | 1.0 | 22.4 | [S3] |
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

#### Side trial: one extra plate, `R3P-40` (latex set onto the cork first)

Same compound, same cork and same charge as `R3-40`; **only the method changes**. Instead of casting a
wet sheet, the latex is dried onto the cork grains while stirring, and the damp crumbs are pressed. The
idea is from US patent 2,607,747 (Armstrong Cork, 1952) [S4]. **Why try it:** cork that is already coated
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

### Round 1 in one line

Measure the cork's grain density first (Step 0b), then run the small trials (Step 0c). Then **14 plates** (12 of ours, the side
trial `R3P-40` and the bought benchmark), all 2.0 mm, each loaded to its weighed charge.
Weigh and measure first, then the tests in Part 3. A recipe **passes** if a
plate at 38 % true cork or more reaches ≥150 % stretch and ≥3 MPa. A pass is then **made again as a
second, independent batch**, and must pass again before any outdoor test. If nothing passes, the
next knobs are: finer cork, the lye wash, CR latex, or a cork-rich core under a weather-proof rubber skin.

*The numbers in square brackets are the sources in Part 5. Anything marked "our addition", "our
calculation", "our dose" or "assumed" has no outside source.*

---

# Part 3: Test sheet

This part goes with the recipes in Part 2, which say what to make and how much to load into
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

### 0. Plates: 14, all 500 × 500 × 2.0 mm

| Recipe | Plate IDs | What changes between plates |
|---|---|---|
| Benchmark (bought cork + natural-rubber sheet, ~700 kg/m³, 2.0 mm) | BM | (reference; its cork share is unknown) |
| R1 natural rubber + cork | R1-00, R1-35, R1-40, R1-45 | whole cork at 0 / 35 / 40 / 45 % |
| R2 two-part PU + cork | R2-00, R2-35, R2-40, R2-45 | the same |
| R3 natural-rubber latex + cork | R3-00, R3-35, R3-40, R3-45 | the same |
| R3 side trial | R3P-40 | 40 % cork; same mix and charge as R3-40, but the latex is set onto the cork before pressing. Its 0-cork reference is R3-00 |

The `-00` plate of each recipe has **no cork**: it is the density reference. Every plate is pressed
onto **2.0 mm stops** with its **weighed charge** from Part 2. One plate gives every core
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

### 1. FIRST, on every plate: density, true cork share and voids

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

### 2. Core tests: on EVERY plate, whatever the result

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

The 90 % is the project's assumed shock target. The published 82.7 % for agglomerated cork [S21] came from a
different impact method, so do not compare the two directly. A lab can run a standard rebound test instead (ASTM D2632 or
ISO 4662); ask which thickness it needs. This is also **not** the EN 1177
playground test.

**The workbook uses the median** of the valid pieces, as ISO 37 and ASTM D412 report. If the lab
sends only its own report, enter its individual piece values.

**Throw out a piece (mark it invalid, use a spare)** if it breaks in or at the grip, slips, breaks
at a visible hole or flaw, the tear runs off its path, a hardness reading lands near an edge or
hole, or a disc cracks or slides.

#### How to read pass / fail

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

### 3. Outdoor screens: only for the winner, after its second batch passes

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

### 4. Order

0. Before pressing: measure the cork's grain density (Part 2, Step 0b), run the small trials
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

### 5. Per recipe: what to watch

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

### 6. Safety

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

### 7. Who does what (likely)

- **In-house:** charge, tray-cork and flash weighing, plate size and density, the void count, the
  layer check, the bend check, the ball drop, the broken-end look (and hardness, if you own a Shore A durometer).
- **Test lab:** tensile, tear, hardness, compression set, squeeze stiffness, spring-back, and all
  outdoor screens.

---

### 8. Ask the test lab BEFORE starting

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

---

# Part 4: The workbook (`CORK-ROUND1-DATA.xlsx`)

The workbook is where results are typed in and where pass or fail is worked out. This part shows its
settings and its plate list, so this file can be read without it.

## Settings (`Targets` tab)

| Setting | Value | Role |
|---|---|---|
| Tensile strength, minimum (MPa) | 3 | GATE |
| Elongation at break, minimum (%) | 150 | GATE |
| Tear strength, minimum (kN/m) | 15 | rank |
| Hardness Shore A, minimum | 50 | rank |
| Hardness Shore A, maximum | 70 | rank |
| Compression set, maximum (%) | 25 | rank |
| Height recovery after ball drop, minimum (%) | 90 | rank |
| Plate is "at 40 %" if its true cork share is at least | 38% | rule |
| ... and at most | 42% | rule |
| Fewest valid tensile pieces for a gate decision | 3 | rule |
| Cork grain density (g/cm3): measure it, Part 2, Step 0b | 0.20 | charge |
| Extra cork in R1 and R3 cork plates | 10% | charge |
| Extra cork in R2 cork plates | 10% | charge |

## Plates (`Plates` tab)

Binder is everything except cork; R3 is in dry grams. Rows `W2-…` are for the winner's second batch.

| Plate | Recipe | Planned cork | Binder g | Cork g | 0-cork reference | Flash starts at |
|---|---|---|---|---|---|---|
| BM | Benchmark: bought cork + NR sheet |  |  |  |  |  |
| R1-00 | R1 natural rubber + cork | 0% | 532.0 | 0.0 | R1-00 | Y |
| R1-35 | R1 natural rubber + cork | 35% | 335.7 | 38.5 | R1-00 | N |
| R1-40 | R1 natural rubber + cork | 40% | 309.9 | 44.0 | R1-00 | N |
| R1-45 | R1 natural rubber + cork | 45% | 284.1 | 49.5 | R1-00 | N |
| R2-00 | R2 two-part PU + cork | 0% | 563.4 | 0.0 | R2-00 | Y |
| R2-35 | R2 two-part PU + cork | 35% | 355.5 | 38.5 | R2-00 | Y |
| R2-40 | R2 two-part PU + cork | 40% | 328.2 | 44.0 | R2-00 | Y |
| R2-45 | R2 two-part PU + cork | 45% | 300.9 | 49.5 | R2-00 | Y |
| R3-00 | R3 NR latex + cork | 0% | 480.0 | 0.0 | R3-00 | Y |
| R3-35 | R3 NR latex + cork | 35% | 302.9 | 38.5 | R3-00 | N |
| R3-40 | R3 NR latex + cork | 40% | 279.6 | 44.0 | R3-00 | N |
| R3-45 | R3 NR latex + cork | 45% | 256.3 | 49.5 | R3-00 | N |
| R3P-40 | R3 side trial: latex set on cork | 40% | 279.6 | 44.0 | R3-00 | N |

## What it calculates

| Result | Formula |
|---|---|
| Planned cork g | 500 cm³ × cork share × grain density × (1 + extra cork) |
| f, binder share of the plate's mass | flash is binder only: (binder − flash) ÷ (binder + cork − flash); otherwise binder ÷ (binder + cork) |
| Plate density | plate mass ÷ (length × width × mean thickness) |
| Binder density | density of the 0-cork plate ÷ (1 − its void share) |
| Cork + void share | 1 − f × plate density ÷ binder density |
| True cork share | cork + void share − counted void share |
| Each property | the median of the valid pieces |

## What to write down

- **Per plate:** date, press temperature and time, t90, binder and cork really loaded, flash and whether
  it holds cork, plate mass, length, width, thickness (9 points), void points and hits, thickness on
  the test day, cork floated or layers split, bend check, how the cork broke, notes.
- **Per test piece:** date, operator, plate, test, standard and edition, piece ID and cut direction,
  thickness, width, gauge length, condition, instrument and its calibration date, result, stretch at
  break, invalid or not, and why.

---

# Part 5: Sources

**Checked** = opened again on 20 December 2026, and the figure was found in the text. **Earlier** = read in
our earlier research, not opened again. **Weak** = seen only as a search excerpt; confirm before relying on it.

## Recipes and materials

| No. | Source | What we take from it | Status |
|---|---|---|---|
| S1 | Lopes, Silva, Carvalho, Machado (2021). The Influence of Cork and Manufacturing Parameters on the Properties of Cork–Rubber Composites for Vibration Isolation Applications. *Sustainability* 13, 11240. [doi](https://doi.org/10.3390/su132011240) | Cork in natural rubber: about 5–7 MPa, 577 % stretch, tear 26–28, Shore A 60–64 in the two mixes with most cork. Mostly pressed at 15 MPa, cured at 140–180 °C for 10–45 min. Cork dose hidden | Pressure, temperature and hidden dose: checked. Strength values: earlier, **read off graphs** |
| S2 | Colom et al. (2024). Structural, Thermal and Mechanical Assessment of Green Compounds with Natural Rubber. *Macromol* 4, 566–581. [doi](https://doi.org/10.3390/macromol4030034) | Recipe 1 base: carbon black 30, ZnO 5, stearic acid 3, TBBS 1.5, TMTD 0.25, sulfur 2 phr; pressed at 160 °C and 4.9 MPa. **It contains no cork** | Checked |
| S3 | Mitsaichon et al. (2022). Preparation of spent coffee grounds-rubber composites using natural rubber latex as binder. *J. Met. Mater. Miner.* 32(4), 161–166. [doi](https://doi.org/10.55713/jmmm.v32i4.1543) | Recipe 3 base: sulfur 1.2, ZDEC 1.5, ZnO 0.5, antioxidant CPL 1.0 phr. 2.57 MPa and 515 % at 33 phr; 5.10 MPa after an alkali wash. **Coffee grounds, not cork** | Checked |
| S4 | Billmeyer, Armstrong Cork Co. (1952). US patent 2,607,747. [link](https://patents.google.com/patent/US2607747A/en) | Side trial method: latex set on the cork, 6–10 % water, then moulded. Two samples: 50 % stretch at 316 psi (2.2 MPa), 60 % at 425 psi (2.9 MPa), both with solvent | Checked |
| S5 | Amorim Cork Solutions. Acousticork VC1002 data sheet. [link](https://amorimcorksolutions.com/media/9587/acousticork_vc1002_acs.pdf) | Benchmark sheet: 700 kg/m³, >200 %, >2.0 MPa, Shore A 35–50, set <15 % (50 % squeeze, 23 °C, 70 h: **not our test condition**) | Checked |
| S6 | Sika. TCC-5000A/5060B technical data sheet. [link](https://usa.sika.com/dam/media/us/industry/resins/advanced-resins-sds-tds/casting-systems-polyurethanes-silicones/TDS%20-%20TCC%205000A-5060B-9-23-22.pdf) | Recipe 2: 100 A : 55 B, pot life 15–20 min, 10 MPa, 600 %, Die C tear 200 pli (35 kN/m) | Checked |
| S7 | Sika safety sheets: [Part A](https://usa.sika.com/dms/getdocument.get/5a028a49-8105-4f8f-a3a4-97f067c1ac14/TCC-5000-Resin-Part-A.pdf), [Part B](https://usa.sika.com/dam/media/us/industry/resins/advanced-resins-sds-tds/casting-systems-polyurethanes-silicones/SDS_TCC5060_Part_B_Polyol_-_US3EN.pdf) | Part A: hydrogenated MDI, CAS 5124-30-1, H330. Part B: DETDA, CAS 68479-98-1 | Checked |
| S8 | Huntsman. TECNOTHANE MPT-109. [link](https://products.huntsman.com/products/tecnothane-mpt109) | Alternative for recipe 2: 65–70 Shore A, tear 30–80 kN/m | **Weak**: the page came back empty |
| S9 | WEICON. Urethane 60 data sheet. [link](https://cdn.shopify.com/s/files/1/0561/0088/0535/files/urethane_60_TDS.pdf) | Why to avoid it: tear only 10 kN/m | Checked |
| S10 | Easy Composites. Fumed silica. [link](https://www.easycomposites.co.uk/fumed-silica-thixotropic-powder) | 0.7–1 % thickens a resin, to stop cork floating | Checked |
| S11 | Wang et al. (2026). Integrated risk prioritization of rubber additives. *Eco-Environment & Health*. [PMC13597201](https://pmc.ncbi.nlm.nih.gov/articles/PMC13597201) | Usual doses: TMQ 0.5–2.0, 6PPD 1.0–3.0 phr | Checked |
| S12 | ACE Laboratories. Test report A24-1325-001, Washington State. [link](https://www.ezview.wa.gov/Portals/_1962/images/6PPD%20Action%20Plan/ACE%20Test%20Report%20-%20A24-1325-001%20AO%20in%20Sidewall%20Mixing%20and%20Testing%202.pdf) | Wax 1.5 phr. Antioxidant 1076 did no better than the control in ozone | Checked |
| S13 | Gupta et al. (2025). Temperature Dependence of Strain-Induced Crystallization in Silica- and Carbon Black-Filled Natural Rubber Compounds. *Polymers* 17, 2266. [doi](https://doi.org/10.3390/polym17162266) | Wax 1 phr, TMQ 1 phr in natural rubber | Checked |
| S14 | Boonrasri et al. (2021). New Vegetable Oils with Different Fatty Acids on Natural Rubber Composite Properties. *Polymers* 13, 1108. [doi](https://doi.org/10.3390/polym13071108) | Strength rises with oil up to 6 phr | Checked |
| S15 | Eastman. TMTD product page. [link](https://www.eastman.com/en/products/product-detail/71103778/tmtd-tetramethylthiuram-disulfide-pdr) | TMTD can form N-nitrosodimethylamine | Checked |
| S16 | LANXESS. High-performance curing systems. [link](https://lanxess.com/-/media/Project/Lanxess/Corporate-Internet/Products-and-Solutions/Industries/Tire-and-Rubber/High-performance_curing_systems_A4_04-2017.pdf) | TMTD is marked as nitrosamine-forming; TBzTD is not | Checked |
| S17 | LANXESS. Latex Chemicals. [link](https://lanxess.com/-/media/Project/Lanxess/Corporate-Internet/Products-and-Solutions/Industries/Tire-and-Rubber/Latex_chemicals_A4_04-2017.pdf) | ZBEC brings nitrosamines down to a negligible level | Checked |
| S18 | Chang-In et al. (2026). Synergistic Effects of Nitrosamine-Safe Accelerators for Enhanced Natural Rubber Latex Balloon. *Polymers* 18, 438. [doi](https://doi.org/10.3390/polym18040438) | ZBEC works in natural latex, at 0.36 phr with TBzTD. Our 1.0 phr alone is our own dose | Earlier |
| S19 | Hejna et al. (2026). Valorization of Cork Waste in Particleboards Production with Innovative Binder. *Materials* 19, 630. [doi](https://doi.org/10.3390/ma19030630) | 0.2–0.5 mm cork: 55–65 kg/m³ poured, 0.74 g/cm³ by gas pycnometer | Checked |
| S20 | Gama et al. (2022). Modified cork/SEBS composites for 3D printed elastomers. *Polym. Adv. Technol.* 33, 1881–1891. [doi](https://doi.org/10.1002/pat.5644) | Cork density 120–240 kg/m³. Our 0.20 is an assumption inside this range | Earlier |
| S21 | Sergi et al. (2021). The Compressive Behavior and Crashworthiness of Cork: A Review. *Polymers* 14, 134. [doi](https://doi.org/10.3390/polym14010134) | Cork recovers for 15–20 days; starts to break down in air at 150 °C (**our recipe 1 press temperature**); elastic to 5–7 %; 82.7 % recovery after impact | Checked |
| S22 | ISO 2190:1972, preview. [link](https://cdn.standards.iteh.ai/samples/6989/d2230b123b0a4010ae9432424d69c6da/ISO-2190-1972.pdf) | Drying cork at 103 °C | Checked |
| S25 | US patent 2,491,715. [link](https://patents.google.com/patent/US2491715A/en) | Long milling breaks the cork grains | Checked |

## Rules

| No. | Source | What we take from it | Status |
|---|---|---|---|
| S23 | Regulation (EU) 2020/1149. [link](https://eur-lex.europa.eu/eli/reg/2020/1149/oj) | Training before using diisocyanates, renewed at least every five years | Checked ([UK copy of the annex](https://www.legislation.gov.uk/eur/2020/1149/annex?view=plain)) |
| S24 | ECHA. Registry of restriction intentions. [link](https://echa.europa.eu/registry-of-restriction-intentions) | Planned restriction on 6PPD and related substances, in tyres and possibly other rubber goods. Dossier expected 12 March 2027 | **Weak** |

## Test standards

The standards themselves are not free. We used these open pages; **the lab confirms the editions and details.**

| Standard | Used for | Page we used |
|---|---|---|
| ASTM D624, ISO 34-1 | tear speed and test piece | ZwickRoell: [D624](https://www.zwickroell.com/industries/rubber-elastomers/astm-d624-tear-growth-test/), [ISO 34](https://www.zwickroell.com/industries/rubber-elastomers/iso-34-tear-growth-test/) (earlier) |
| ASTM D395 | compression set, 4.5 mm spacer | [Universal Grip](https://www.universalgripco.com/astm-d395) (earlier) |
| ISO 815-1 | at most 3 stacked discs | [preview](https://cdn.standards.iteh.ai/samples/61761/88673dc0a04a448c9257e383bc288b52/ISO-815-1-2014.pdf) (earlier) |
| ASTM D2240 | Shore A, 6 mm stack | [copy](https://eng-workshop.neocities.org/EngineeringWorkshop/things/ASTM-D2240-Durometer-Hardness.pdf) (earlier) |
| ISO 7743 | squeeze stiffness | [2008 preview](https://cdn.standards.iteh.ai/samples/44120/b761b602f1ee4a708abc0d5eb59942a6/ISO-7743-2008.pdf) (earlier; the current edition is 2017) |
| ISO 132 | flex fatigue, moulded groove | [ISO page](https://www.iso.org/standard/72788.html) (groove: weak) |
| ISO 37, ASTM D412, ISO 23529, ISO 2781, ASTM D618, and the outdoor-screen standards | tensile, conditioning, density, weathering | no page kept; the lab confirms |

## Our own, with no outside source

The pass targets, the 38–42 % window, 10 % extra cork, the charges, the oil and puck density tests, the
small trials and their limits, the 6 mm bend rod, ranking low rebound as better (decided by Xel), the void count,
the ball-drop test, the bend rule, the "commercial level" rule, the 50 °C drying limit in the side trial,
and every amount marked "our addition" or "our dose".
