# Dat-PatternMaking

[🇻🇳 Tiếng Việt](README.md) | **🇬🇧 English**

👤 **Author:** [Quang Đạt](https://quangdat-pattern.netlify.app/)

A skill for AI agents (Claude Code and any agent that reads skills) that **checks production patterns against the customer's spec sheet** and **grades them from the spec**, then exports the patterns for production.

Give the agent the customer's DXF pattern and the spec sheet (Excel/CSV). The agent will:
- measure **every point of measure (POM) in every size**;
- compare each value with the spec, taking **tolerance** and **fabric shrinkage** into account;
- **walk the seams** (ease and notches);
- report **what is wrong, in which size, by how much, and which point to move**;
- **grade** from the base size using the exact increments of the spec;
- export **AAMA/ASTM DXF + RUL** and an **Excel report** for production.

Every number comes from the Python engine. The agent never estimates a measurement. The engine is plain Python 3.9+ and **needs no extra library**.

```bash
python skills/dat-pattern-making/scripts/datpm.py check pattern.dxf --spec spec.xlsx --map pom_map.json --nest --out result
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
| **First step when the skill is called**: runs inspect → spec → points → check, **changes nothing**, proposes corrections and asks the user whether to apply them | `review` | `BAO_CAO_KIEM_TRA.md` + `.xlsx` (Vietnamese report), `points/`, `check/` |
| Inspect a pattern file: pieces, sizes, unit, layers, grain lines, notches, sew lines | `inspect` | summary table, `pieces.json`, 1:1 SVG with the sizes stacked |
| Read and **sanity-check** the spec sheet (increments that change sign, irregular jumps, missing sizes, inch fractions) | `spec` | `spec.json`, `spec_check.md` |
| Number the points of a piece to name the landmarks (HPS, underarm, crotch…) | `points` | point list + numbered SVG |
| **Check the pattern against the spec** in every size: POM, increments, seam walking, piece integrity, graded nest | `check` | `report.md`, `report.xlsx` (colour coded), CSV, SVG |
| **Clean a faulty pattern**: duplicate points, spikes, small self-crossing loops, stray or doubled notches; the POM map is renumbered | `repair` | `repaired.dxf` + `.rul`, `repair_log.csv` |
| **Correct the pattern to the spec automatically** (only when the user agrees): move the points of the faulty sizes until every POM meets the spec and every seam walks; finds which piece is off. Without `--confirm` it only proposes; **the base size is locked**, changed only with `--fix-base` | `fix` | `fixed.dxf` + `.rul` + table of moved points + report |
| **Correct the pattern by hand**: move points per size, curves and sew lines follow, then re-check | `adjust` | `adjusted.dxf` + `.rul` + report |
| **Grade** the base size with the spec increments, then re-check; options `--repair` (clean), `--fit` (fit the graded sizes to the spec), `--fix-base` (also correct the base size) | `grade` | `graded.dxf` + `graded.rul`, report |
| Build every size from a base size + the customer's RUL file | `expand`, `check --rul` | graded nest + report |
| Extract grade rules from an already graded pattern and check their regularity | `rules` | `grade_rules.csv`, `extracted.rul` |
| Write DXF/SVG again | `export` | AAMA DXF, SVG |
| Test the engine | `selftest` | 23 tests |

### Reads
- **AAMA / ASTM D6673 DXF** (Gerber AccuMark, Lectra Modaris, Optitex, Tukatech, Browzwear, CLO3D, Valentina/Seamly2D), and plain DXF (AutoCAD, Illustrator) with named layers.
- POLYLINE, LWPOLYLINE (bulge arcs included), LINE, ARC, CIRCLE, SPLINE, TEXT, MTEXT, INSERT/BLOCK.
- `Piece Name / Size / Quantity / Material` texts, `# n` grade points, **.RUL** files.
- mm / cm / inch units (detected or given).
- Chinese piece names (GBK, Big5…, even when garbled as `Ç°Æ¬`) and Vietnamese names with accents are **renamed to Vietnamese without accents, upper case, in one word**: 前片 → `THANTRUOC` (front), 后片 → `THANSAU` (back), 袖子 → `TAY` (sleeve), 领座 → `CHANCO` (collar stand), `Thân Trước` → `THANTRUOC`. The glossary of 150+ garment terms can be extended with `--name-map`; `--keep-names` keeps the original names.
- Spec sheets in **.xlsx, .csv, .tsv, .json**: inch fractions (`12 1/2`, `12½`), decimal commas, tolerances like `±1/2` or `+1/-0.5`, separate Tol columns.

### Checks
- **POM against the spec**: each POM is a formula measured on the pieces (along a curve, straight, horizontal/vertical along the grain, width at a level…), on the **sew line**, converted to the **finished garment**, with **warp/weft shrinkage**. Result: OK / WARN (beyond the pattern tolerance) / FAIL (beyond the customer tolerance).
- **Increments** of the pattern against the spec increments, for each pair of neighbouring sizes.
- **Seam walking**: side seams, shoulders, sleeve cap vs armhole with ease per size, inseam, waistband, plus notch count and position.
- **Pieces**: name, size, quantity, material, grain line, self-crossing outlines, spikes, sew line outside the cut line, seam allowance per edge, drill holes, fold lines.
- **Graded nest**: every piece and every notch in every size, regular increments, points "going backwards", crossing outlines, area growing with size.

### Grading
- Rules use the **POM codes of the spec**, e.g. `"UA": {"dx": "CHEST/2", "dy": "LENGTH - AD"}`. Uneven increments (size breaks) are handled automatically.
- Axes follow the grain line; the zero point is your choice. Curve points are interpolated along the outline; sew lines, notches, grain lines and drill holes follow.
- Exports **AAMA DXF** with every size, and **base size + ASTM RUL** (every vertex has a rule, so the CAD system rebuilds each size exactly).
- **A faulty base still gives a correct pattern, but only when you allow it**: by default `grade` only adds the increments and reports. With `--repair --fit` the base is cleaned and each size is fitted (only ruled points move, along the axes they grade) until every POM equals the spec and every seam walks. The base size is changed only with `--fix-base`.
- The graded pattern is checked again automatically; a turn point without a rule is a FAIL.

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

`skills/dat-pattern-making/examples/basic-tee/` is a 4-size T-shirt (S–XL, base M): front and back cut on the fold, and a sleeve, with sew lines, notches and grain lines. It comes with a spec sheet, a POM map and grade rules.

```bash
cd skills/dat-pattern-making
python scripts/datpm.py review examples/basic-tee/tee_graded.dxf --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --out out/review
python scripts/datpm.py inspect examples/basic-tee/tee_graded.dxf --out out/inspect
python scripts/datpm.py spec examples/basic-tee/spec.csv --out out/spec
python scripts/datpm.py points examples/basic-tee/tee_graded.dxf --piece FRONT --size M --out out/points
python scripts/datpm.py check examples/basic-tee/tee_graded.dxf --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --nest --out out/check
python scripts/datpm.py grade examples/basic-tee/tee_base_M.dxf --rules examples/basic-tee/grade_rules.json --spec examples/basic-tee/spec.csv --map examples/basic-tee/pom_map.json --out out/grade
```

With an agent, just ask, for example:
- "Check `ST1234.dxf` against the spec `ST1234_spec.xlsx`, shrinkage 3% warp and 2% weft."
- "Grade this shirt from size M to XS–XXL following the spec, export a DXF for Gerber."
- "Size L 1/2 chest is 0.6 cm too big, fix it and walk the seams again."

The agent always starts with `review` (inspect + spec + points + check), writes the report `BAO_CAO_KIEM_TRA.md/.xlsx`, asks for what is missing (units, how to measure, seam allowances, shrinkage), then **asks you whether to correct the measurements that are off**. On large patterns the proposal step stops after 2 minutes (`--time-limit`), or is skipped with `--no-proposal`. It never corrects the pattern on its own, and never changes the base size unless you say so.

The skill's working documents (`SKILL.md`, `references/`) are written in Vietnamese with the English trade terms in brackets. Agents read them in any language and answer in the user's language. `references/glossary.md` is a Vietnamese–English glossary of pattern-making terms.

## Structure

```
.claude-plugin/              plugin.json, marketplace.json (install with Claude Code)
skills/dat-pattern-making/
  SKILL.md                   read first by the agent: rules, workflow, how to report
  scripts/
    datpm.py                 command line
    dxfio.py                 read/write AAMA/ASTM DXF, read/write RUL
    spec.py                  read spec sheets (xlsx/csv/json), sanity checks
    measure.py               named points, measurements, POM, spec comparison, seam walking
    grade.py                 grading, RUL, rule extraction, nest checks, point correction
    repair.py                clean faulty patterns, renumber the map
    names.py                 piece names to Vietnamese without accents (前片 → THANTRUOC)
    solve.py                 fit every size to the spec and the seams
    checks.py                piece integrity checks
    report.py                Markdown, CSV, XLSX, 1:1 SVG
    geom.py, model.py        geometry, data model
  references/                workflow, map/rules formats, measuring POMs, grading,
                             AAMA/ASTM DXF, spec sheets, tolerances & shrinkage,
                             seam walking, automatic cleaning & correction,
                             production checklist, troubleshooting, glossary
  templates/                 POM maps for tops/pants, grade rules for tops/pants, layer map, moves file, spec template, piece-name glossary
  examples/basic-tee/        complete worked example
  tests/                     test_datpm.py (23 tests), make_example.py
```

## Reliability and limits

- The engine is covered by tests. It reads back the patterns it writes. It reads DXF created by the ezdxf library (R2018: LWPOLYLINE with bulges, MTEXT, SPLINE, INSERT). The DXF and XLSX files it writes open without errors in ezdxf and openpyxl. It catches errors planted in a pattern (underarm off by 15 mm, side seam 10 mm too long). Grading from the base size matches a size-by-size draft exactly at every turn point. A RUL round trip (write → read → rebuild) matches within 0.02 mm. A base planted with heavy faults (chest +0.8 cm, length −0.5 cm, shoulder, front/back side seams 6 mm apart, sleeve cap +7 mm, a spike and a doubled point) graded the old way is NOT READY (12 POM FAIL, 12 seams off); graded with cleaning and fitting it is PASS (40/40 POM, 12/12 seams) in under a second. On a graded set with faults in sizes S and L, `fix` finds the faulty piece and leaves the correct sizes untouched.
- Written patterns always keep **the sizes nested on one piece**, as in the original (base-size `.dxf` + `.rul` of the same name; read back within 0.05 mm at every point and notch). Sizes are split into separate pieces only on request (`--split-sizes`).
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
