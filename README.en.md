# Dat-PatternMaking

[🇻🇳 Tiếng Việt](README.md) | **🇬🇧 English**

👤 **Author:** [Quang Đạt](https://quangdat-pattern.netlify.app/)

A skill for AI agents (Claude Code and any agent that reads skills) that **checks production patterns against the customer's spec sheet** and **grades them from the spec**, then exports the patterns for production.

Give the agent the customer's DXF pattern (with or without RUL) and the spec sheet (Excel/CSV). The agent will:
- **translate the whole spec sheet and the customer's comments into Vietnamese**, keeping the English/Chinese original, the translation in small letters under each line;
- **rename the pieces in Vietnamese without accents** (前片 → `THAN TRUOC`, `FRONT LINING` → `LOT TRUOC`);
- **measure every sewing line** of every piece and **match the seams** between pieces (side, shoulder, waistband, sleeve cap against armhole: by how much the cap is longer);
- measure **every point of measure (POM) in every size**;
- compare each value with the spec, taking **tolerance** and **fabric shrinkage** into account;
- **walk the seams** (ease and notches);
- report **what is wrong, in which size and by how much** (inch values stay as fractions: `20 1/2`, not 20.5);
- **grade** from the base size following the customer's spec, keeping the shape of the base size;
- build a **pattern measurement table** right under the customer's table, same positions, same order, every size, with the **grade steps**, mismatches coloured: `BANG_DO_<style>.xlsx` + `.pdf`;
- for an ungraded pattern: build the **grade table** by measuring position and grade the pattern from it;
- write **one single output pattern** (AAMA/ASTM DXF + RUL, sizes nested).

Every number comes from the Python engine. The agent never estimates a measurement. The engine is plain Python 3.9+; `openpyxl` (coloured Excel) and `fpdf2` (PDF) are optional: `pip install openpyxl fpdf2`.

```bash
python skills/dat-pattern-making/scripts/datpm.py grade pattern.dxf --spec spec.xlsx --map pom_map.json
```

```
**Verdict: PASS**
| Check              | OK | WARN | FAIL |
| POM vs spec        | 40 | 0    | 0    |
| Grading increments | 30 | 0    | 0    |
| Seam walking       | 12 | -    | 0    |
```

## What the skill does

| Task | Command | Output |
|---|---|---|
| **First step**: reads the pattern and the spec, numbers the points, measures every POM, checks the pattern before grading, **changes nothing**, then asks whether to grade | `review` | `BAO_CAO_KIEM_TRA.md` + `.xlsx`, `hinh/diem/` |
| **Grade from the customer's spec** (only when you agree). Base size + customer's RUL: **the RUL steps are kept**, only sizes that miss the spec are corrected, and the report shows which customer rules were wrong. No RUL: graded straight from the spec, keeping the base shape. The base size is never changed | `grade` | `<name>_DATPM.dxf` + `.rul`, report |
| **Measure** the working pattern (graded, renamed) against the spec: POM, increments, seam walking, shape | `check` | report |
| **Rename pieces** to Vietnamese without accents, or set any piece names / size labels (`--piece-names`, `--size-names`), in the working pattern itself | `rename` | `<name>_DATPM.dxf` + `.rul` |
| Inspect a pattern file: pieces, sizes, unit, layers, grain lines, notches, sew lines | `inspect` | summary, SVG |
| Number the points of a piece to write the POM map | `points` | point list + SVG |
| Read and sanity-check the spec sheet | `spec` | spec table, warnings |
| Test the engine | `selftest` | 42 tests |

### One folder, one pattern

Every command writes to **one folder** (`--out`, default `out` next to the pattern file):

```
out/
  <name>_DATPM.dxf + .rul    the single output pattern (base size + rules, sizes nested)
  BAO_CAO_KIEM_TRA.md/.xlsx  report of the last command
  NHAT_KY.md                 log: what was done, when
  hinh/                      point pictures, nested sizes
  datpm_state.json
```

`check` measures this pattern; `grade` grades this pattern; `rename` renames the graded pattern. `--new` starts again from the original file.

When the customer sends a base size + RUL, `<name>_DATPM.dxf/.rul` **is the customer's own file**: the DXF is unchanged byte for byte, the RUL keeps its header, rule numbers and number format; only the values of the rules that need a correction change. If Optitex, Gerber or Lectra reads the customer's file, it reads this one (every size nested on one piece, not just the base).

**The written pattern is exactly what the report shows, and light.** Only corners (and the few points that really need it) carry a grade rule; curve points, points along straight lines, notches and sew lines are left to the CAD's proportional grading, as a pattern maker grades in CAD. Points that move the same share one rule number. The skill never adds points to the pattern. After every write the skill reads the file back the way a CAD builds the sizes and compares **every point of every size** with the report; a mismatch is a FAIL. The skill **never removes the grading** to "fix" a shape: writing a graded pattern as one size is refused.

**Importing into a CAD system:** keep `.dxf` and `.rul` with the same name in one folder. Optitex: AAMA format, **"Don't build Sizes" unchecked** (checked, every size becomes a separate piece stacked on the others: not a graded pattern, and Lectra then shows the sizes as separate pieces). Without a customer RUL the skill writes **inches** (read the same way by every CAD); with one, it writes the customer's unit and layout. The report's **"Đối chiếu sau khi import vào CAD"** section gives rule values to compare in the CAD.

### Reads
- **AAMA / ASTM D6673 DXF** (Gerber AccuMark, Lectra Modaris, Optitex, Tukatech, Browzwear, CLO3D, Valentina/Seamly2D), and plain DXF (AutoCAD, Illustrator) with named layers.
- POLYLINE, LWPOLYLINE (bulge arcs included), LINE, ARC, CIRCLE, SPLINE, TEXT, MTEXT, INSERT/BLOCK.
- `Piece Name / Size / Quantity / Material` texts, `# n` grade points, **.RUL** files.
- mm / cm / inch units (detected or given).
- Chinese piece names (GBK, Big5…, even when garbled as `Ç°Æ¬`) and Vietnamese names with accents and English names are **renamed to Vietnamese without accents, upper case** when grading: 前片 → `THAN TRUOC` (front), 后腰 → `CAP SAU` (back waistband), 袖子 → `TAY` (sleeve), `FRONT LINING` → `LOT TRUOC`, `Thân Trước` → `THAN TRUOC`. A lining with the same name as the shell becomes `LOT …`. The glossary of 150+ garment terms can be extended with `--name-map`; `--keep-names` keeps the customer's names.
- Spec sheets in **.xlsx, .csv, .tsv, .json**: inch fractions (`12 1/2`, `12½`), decimal commas, tolerances like `±1/2` or `+1/-0.5`, separate Tol columns.

### Checks
- **POM against the spec**: each POM is a formula measured on the pieces (along a curve, straight, horizontal/vertical along the grain, width at a level…), on the **sew line**, converted to the **finished garment**, with **warp/weft shrinkage**. Result: OK / WARN (beyond the pattern tolerance) / FAIL (beyond the customer tolerance).
- **Increments** of the pattern against the spec increments, for each pair of neighbouring sizes.
- **Seam walking**: side seams, shoulders, sleeve cap vs armhole with ease per size, inseam, waistband, plus notch count and position.
- **Pieces**: name, size, quantity, material, grain line, self-crossing outlines, spikes, sew line outside the cut line, seam allowance per edge, drill holes, fold lines.
- **Graded nest**: every piece and every notch in every size, regular increments, points "going backwards", crossing outlines, area growing with size.
- **Excel report**, sheet `So sanh thong so`: every POM and size with Customer / Pattern / Deviation columns, in the spec's unit; inches as 1/16 fractions.

### Grading
- **With the customer's RUL**: sizes that meet the spec keep every RUL value. A size that misses it gets the fewest rule changes that bring every POM and seam back; when several corrections meet the spec, the one that matches the customer's steps in the other sizes wins. The report lists the **changed rules** (customer RUL → new). Spec sizes missing from the RUL are added to it. `--regrade` ignores the RUL and grades from the spec only.
- **No grade rules to write.** `grade` reads the spec, computes the target of every POM in every size (measured on the base + the customer's increment, with shrinkage) and of every seam, and moves the turn points to meet all targets together.
- **Repairs the base before grading**: doubled points, hooks (the line turns back by less than 0.6 mm, typical at pleat tops), tiny self-crossing loops, notches drawn on the sew line with no partner on the cut line. Graded, these grow into the "small pieces" and loops seen in Modaris/Optitex. No point moves more than 0.6 mm; every fix is in the report; `--no-fix` turns it off.
- **Pleated pieces** (pleated skirts, elastic waistbands): map `"method": {"FRONT": "affine"}` grows the whole piece evenly, a fan-shaped piece grows around its fan centre (`polar`); pleat lines follow the piece.
- **Keeps the file's structure**: every piece (a lining named like its shell piece too), the notes, turn/curve point types on pleat and sew lines, no notch slits the source does not have.
- **Thorough pre-grade check**: spikes, self-crossing loops, duplicate points, missing grain line, POMs that cannot be measured, base seams that do not walk, pieces with no POM, spec errors. Any FAIL stops the grading.
- **Keeps the base shape**: corner angles are kept, curves between turn points keep their shape (only scaled and rotated), increments stay regular, far sizes (XXS, 3XL) are not distorted. Notches, sew lines, grain lines and drill holes follow.
- **Shape check after grading**: angle change > 3° warns, > 8° fails; self-crossing outlines; rotated curves; points going backwards.
- The base size keeps its shape and measurements (only drawing faults are repaired). If the base is off the spec, the report says so and the other sizes carry the same deviation.
- Writes **base size + ASTM RUL** (every vertex has a rule) and measures every size from that very file.

## Installation

**Claude Code** (as a plugin):

```bash
claude plugin marketplace add datnguyen66/Dat-PatternMaking
```
```bash
claude plugin install dat-pattern-making@dat-pattern-making
```

**Any agent that reads skills** (Claude Code, Claude apps, Codex, Cursor…): copy the folder `skills/dat-pattern-making` into the agent's skills folder, for example `~/.claude/skills/` (personal) or `.claude/skills/` in a project.

**Agents without skill support**: give the agent `skills/dat-pattern-making/SKILL.md` as instructions.

Requirement: **Python 3.9+**, no external library. To check the install:

```bash
python skills/dat-pattern-making/scripts/datpm.py selftest
```

## Try the example

`skills/dat-pattern-making/examples/basic-tee/` is a 4-size T-shirt (S–XL, base M): front and back cut on the fold, and a sleeve, with sew lines, notches and grain lines. It comes with a spec sheet and a POM map.

```bash
cd skills/dat-pattern-making
python scripts/datpm.py review examples/basic-tee/tee_base_M.dxf --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --out out/tee
python scripts/datpm.py grade examples/basic-tee/tee_base_M.dxf --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --out out/tee
python scripts/datpm.py check examples/basic-tee/tee_base_M.dxf --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --out out/tee
python scripts/datpm.py rename examples/basic-tee/tee_base_M.dxf --out out/tee
```

With an agent, just ask, for example:
- "Check `ST1234.dxf` against the spec `ST1234_spec.xlsx`, shrinkage 3% warp and 2% weft."
- "Grade this shirt from size M to XS–XXL following the spec, export a DXF for Gerber."
- "Measure the graded pattern again, then rename the pieces in Vietnamese."

The agent always starts with `review`, writes the report `BAO_CAO_KIEM_TRA.md/.xlsx`, asks for what is missing (units, how to measure, seam allowances, shrinkage), then **asks you whether to grade**. The agent never grades, renames or changes the base size on its own.

The skill's working documents (`SKILL.md`, `references/`) are written in Vietnamese with the English trade terms in brackets. Agents read them in any language and answer in the user's language. `references/glossary.md` is a Vietnamese–English glossary of pattern-making terms.

## Structure

```
.claude-plugin/              plugin.json, marketplace.json (install with Claude Code)
skills/dat-pattern-making/
  SKILL.md                   read first by the agent: rules, workflow, how to report
  scripts/
    datpm.py                 command line
    dxfio.py                 read/write AAMA/ASTM DXF, read/write RUL, write in the customer's own format
    spec.py                  read spec sheets (xlsx/csv/json), sanity checks
    measure.py               named points, measurements, POM, spec comparison, seam walking
    specgrade.py             grading from the spec, checks before and after grading
    grade.py                 RUL, graded nest checks
    repair.py                finds spikes, loops, duplicate points (pre-grade check)
    names.py                 piece names to Vietnamese without accents (前片 → THAN TRUOC)
    translate.py             translation of the spec sheet (ban_dich.json, measuring glossary)
    seamauto.py              every sewing line measured, seams matched between pieces
    book.py                  measurement book BANG_DO_<style>.xlsx + .pdf
    checks.py                piece integrity checks
    report.py                Markdown, CSV, XLSX, 1:1 SVG
    geom.py, model.py        geometry, data model
  references/                workflow, map format, measuring POMs, grading,
                             AAMA/ASTM DXF, spec sheets, tolerances & shrinkage,
                             seam walking, production checklist, troubleshooting, glossary
  templates/                 POM maps for tops/pants, layer map, spec template, piece-name glossary
  examples/basic-tee/        complete worked example
  tests/                     test_datpm.py (33 tests), make_example.py
```

## Reliability and limits

- The engine is covered by tests. It reads back the patterns it writes. It reads DXF created by the ezdxf library (R2018: LWPOLYLINE with bulges, MTEXT, SPLINE, INSERT). The DXF and XLSX files it writes open without error in ezdxf/openpyxl. It finds errors planted in a pattern (armhole 15 mm off, side seam 10 mm long). RUL write → read → rebuild matches within 0.05 mm. Grading the T-shirt from M to S–XL from the spec: every POM within 0.7 mm, every seam walks, no shape warning, under 0.5 s. Grading to 8 sizes XXS–3XL: every POM passes, the largest angle change is 4.4° at 3XL, sizes nest evenly. A base with a spike: `grade` stops before grading. A customer RUL with one rule 5 mm wrong at L and XL: `grade` corrects that rule (back by 4.6–4.9 mm), the other rules move less than 0.6 mm, the output DXF is the customer's byte for byte; a RUL that meets the spec comes out identical to the customer's.
- Written patterns always keep **the sizes nested on one piece**, as in the original (base-size `.dxf` + `.rul` of the same name; read back within 0.05 mm at every point and notch). Sizes are never split into separate pieces.
- **Not yet tested on real exports from each CAD system.** The first time you use it with Gerber, Lectra, Optitex…, run `inspect` and open the exported DXF in the target CAD. If something differs, see `CONTRIBUTING.md`.
- Does not read binary DXF, native CAD files (.MDL, .PDS, .ZPRJ…), .xls or PDF.
- How a POM is measured depends on the customer's definition. The POM map is drafted by the agent and confirmed by the user; it is the part that needs the closest review.
- Reference values in `references/` (tolerances, ease, increments) are common trade practice, not standards. The customer's spec and rules always win.
- A pattern that passes the numeric checks still needs a sample before bulk cutting.

## Author

This skill and repository were created by **[Quang Đạt](https://quangdat-pattern.netlify.app/)**.
Website: [https://quangdat-pattern.netlify.app/](https://quangdat-pattern.netlify.app/)

## Licence and credits

MIT, see [LICENSE](LICENSE). Sources and credits: [CREDITS.md](CREDITS.md). Contributing: [CONTRIBUTING.md](CONTRIBUTING.md).

Gerber AccuMark, Lectra Modaris, Optitex, Tukatech, Browzwear, CLO3D and AutoCAD are trademarks of their respective owners. This project is not affiliated with them.
