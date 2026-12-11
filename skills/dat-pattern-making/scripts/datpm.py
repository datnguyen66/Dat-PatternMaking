#!/usr/bin/env python3
"""Dat-PatternMaking command line: check production patterns against a customer spec and grade them.

  datpm.py review   pattern.dxf --spec s.xlsx [--map m.json]   FIRST STEP: inspect + spec + points + check,
                                                     one report (Vietnamese) + a fix proposal NOT applied
  datpm.py inspect  pattern.dxf                      what is in the file (pieces, sizes, layers, units)
  datpm.py points   pattern.dxf --piece FRONT        numbered points of a piece, to name landmarks
  datpm.py spec     spec.xlsx                        read and sanity-check the customer spec
  datpm.py check    pattern.dxf --map m.json --spec spec.xlsx    full QA report (POM, grading, seams, integrity)
  datpm.py grade    base.dxf --rules g.json --spec spec.xlsx     clean the base, grade it, fit every size
                                                     to the spec (default), export DXF/RUL, re-check
  datpm.py expand   base.dxf --rul file.rul          build all sizes from a base DXF + RUL table
  datpm.py rules    graded.dxf                       extract grade rules from a graded nest + nest checks
  datpm.py adjust   pattern.dxf --map m.json --moves fix.json [--spec s.xlsx]   correct points, re-check
  datpm.py repair   pattern.dxf                      clean duplicate points, spikes, small loops, stray notches
  datpm.py fix      pattern.dxf --map m.json --spec s.xlsx [--rules g.json]   move grade points of every size
                                                     until each POM equals the spec and each seam walks
  datpm.py export   pieces.json --format dxf|svg     write pieces again (AAMA DXF, SVG)
  datpm.py selftest                                  run the built-in test

Python 3.9+, standard library only. Exit code 1 when a check is NOT READY.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import checks  # noqa: E402
import dxfio  # noqa: E402
import geom  # noqa: E402
import grade  # noqa: E402
import measure  # noqa: E402
import names  # noqa: E402
import repair  # noqa: E402
import report  # noqa: E402
import solve  # noqa: E402
import spec as specmod  # noqa: E402
from model import PatternSet, fmt, from_mm, norm_unit  # noqa: E402


def load_pattern(path, a):
    lm = None
    if getattr(a, "layer_map", None):
        with open(a.layer_map, encoding="utf-8") as f:
            lm = json.load(f)
    sizes = [s.strip() for s in a.sizes.split(",")] if getattr(a, "sizes", None) else None
    if str(path).lower().endswith(".json"):
        ps = PatternSet.load(path)
        ps.meta.setdefault("file", path)
        if sizes:
            ps.order_sizes(sizes)
        return ps
    if getattr(a, "no_rul", False):
        ps = dxfio.read_pattern(path, layer_map=lm, units=getattr(a, "units", None), size_list=sizes,
                                encoding=getattr(a, "encoding", None))
    else:
        ps = dxfio.read_graded(path, rul=getattr(a, "rul", None), layer_map=lm, units=getattr(a, "units", None),
                               size_list=sizes, encoding=getattr(a, "encoding", None))
        if ps.meta.get("rul"):
            print("Base size + grade rule table %s: sizes %s rebuilt from the rules" % (os.path.basename(ps.meta["rul"]), ", ".join(ps.sizes)))
    if any(ord(ch) > 127 for p in ps.pieces for ch in p.name):
        print("Text encoding of the DXF: %s (%s)" % (ps.meta.get("encoding"), ps.meta.get("encoding_how")))
    if not getattr(a, "keep_names", False):
        mapping, notes = names.rename_pieces(ps, names.load_glossary(getattr(a, "name_map", None)))
        if mapping:
            ps.meta["renamed"] = mapping
            print("Piece names in Vietnamese (no accents): %s" % ", ".join(
                "%s -> %s" % (names.rescue_mojibake(o), n) for o, n in mapping.items()))
        for n in notes:
            print("  ! " + n)
    return ps


def outdir(a, default):
    d = a.out or default
    os.makedirs(d, exist_ok=True)
    return d


# ---------------------------------------------------------------- inspect
def cmd_inspect(a):
    ps = load_pattern(a.file, a)
    u = norm_unit(a.unit or "cm")
    print("File: %s" % a.file)
    print("DXF unit: %s (%s)" % (ps.source_unit, ps.units_note))
    print("Style: %s | sample size: %s | grade table: %s" % (ps.style or "-", ps.sample_size or "-", ps.grade_table or "-"))
    print("Layers: %s" % ", ".join("%s%s" % (l, "=" + dxfio.LAYER_NAMES[int(l)] if l.isdigit() and int(l) in dxfio.LAYER_NAMES else "") for l in ps.meta.get("layers", [])))
    print("Sizes (%d): %s" % (len(ps.sizes), ", ".join(ps.sizes)))
    print("Pieces (%d names, %d piece-sizes)" % (len(ps.piece_names()), len(ps.pieces)))
    print()
    head = ["Piece", "Size", "Qty", "Mat", "Pts", "Turn", "Notch", "Grade#", "Sew", "Grain", "Perim " + u, "Area cm2", "W x H " + u]
    rows = []
    for nm in ps.piece_names():
        for p in sorted(ps.by_name(nm), key=lambda p: ps.sizes.index(p.size) if p.size in ps.sizes else 0):
            fb = p.framed_boundary()
            bb = geom.bbox(fb)
            rows.append([p.name, p.size, p.qty or "-", p.material or "-", len(p.boundary), len(p.turn), len(p.notches),
                         len(p.grade), len(p.sew), "yes" if p.grain else "NO", fmt(p.perimeter(), u),
                         "%.1f" % (p.area() / 100), "%s x %s" % (fmt(bb[2] - bb[0], u), fmt(bb[3] - bb[1], u))])
    widths = [max(len(str(r[i])) for r in rows + [head]) for i in range(len(head))]
    print("  ".join(str(h).ljust(w) for h, w in zip(head, widths)))
    for r in rows:
        print("  ".join(str(c).ljust(w) for c, w in zip(r, widths)))
    if ps.warnings:
        print("\nWarnings:")
        for w in ps.warnings:
            print("  ! " + w)
    if ps.rules:
        print("\nRUL table loaded: %d rules" % len(ps.rules))
    d = outdir(a, "out_inspect")
    ps.save(os.path.join(d, "pieces.json"))
    for nm in ps.piece_names():
        pcs = sorted(ps.by_name(nm), key=lambda p: ps.sizes.index(p.size) if p.size in ps.sizes else 0)
        report.svg_overlay(os.path.join(d, "nest_%s.svg" % safe(nm)), pcs, title="%s: %s" % (nm, ", ".join(p.size for p in pcs)))
    print("\nWritten: %s/pieces.json and one nest_<piece>.svg per piece (1:1, grain vertical)" % d)
    return 0


def safe(s):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in str(s))


# ---------------------------------------------------------------- points
def cmd_points(a):
    ps = load_pattern(a.file, a)
    u = norm_unit(a.unit or "cm")
    names = [a.piece] if a.piece else ps.piece_names()
    size = a.size or ps.sample_size or (ps.sizes[len(ps.sizes) // 2] if ps.sizes else "")
    d = outdir(a, "out_points")
    for nm in names:
        R = measure.Resolver(ps, {"unit": u, "points": {}, "poms": {}, "base_size": size})
        try:
            f = R.framed(nm, size)
        except measure.MapError as e:
            print("!! %s" % e)
            continue
        p = f["piece"]
        pts = f["pts"]
        cum = geom.cumulative(pts)
        print("\n== %s size %s (%d points, frame: %s; coordinates in %s, Y = grain direction)" % (p.name, p.size, len(pts), f["frame"], u))
        print("  idx  type   x         y         arc       angle  rule")
        for i, q in enumerate(pts):
            ty = "TURN" if i in p.turn else "curve"
            if a.turns_only and ty != "TURN":
                continue
            print("  %-4d %-6s %-9s %-9s %-9s %-6.0f %s" % (i, ty, fmt(q[0], u), fmt(q[1], u), fmt(cum[i], u), geom.angle_at(pts, i), p.grade.get(i, "")))
        for i, n in enumerate(f["notches"]):
            print("  notch %-3d at (%s, %s) arc %s rule %s" % (i, fmt(n["pt"][0], u), fmt(n["pt"][1], u), fmt(n["s"], u), n.get("rule") or "-"))
        ex = {}
        for k, v in measure.DIRECTIONS.items():
            n = (v[0] ** 2 + v[1] ** 2) ** 0.5
            ex[k] = max(range(len(pts)), key=lambda i: pts[i][0] * v[0] / n + pts[i][1] * v[1] / n)
        print("  extremes: " + ", ".join("%s=%d" % (k, v) for k, v in ex.items()))
        report.svg_overlay(os.path.join(d, "points_%s_%s.svg" % (safe(p.name), safe(p.size))), [p], show_index=True,
                           title="%s %s: point numbers (black = turn point)" % (p.name, p.size))
    print("\nSVG with numbered points written to %s/" % d)
    return 0


# ---------------------------------------------------------------- spec
def cmd_spec(a):
    sp = specmod.load(a.file, unit=a.unit, sizes=a.sizes, sheet=a.sheet, header_row=a.header_row)
    specmod.check(sp)
    d = outdir(a, "out_spec")
    specmod.save(sp, os.path.join(d, "spec.json"))
    md = specmod.to_markdown(sp)
    with open(os.path.join(d, "spec_check.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print(md)
    print("Written: %s/spec.json, %s/spec_check.md" % (d, d))
    return 1 if any(i["level"] == "FAIL" for i in sp["issues"]) else 0


def load_spec(a):
    if not getattr(a, "spec", None):
        return None
    sp = specmod.load(a.spec, unit=getattr(a, "spec_unit", None), sizes=getattr(a, "spec_sizes", None),
                      sheet=getattr(a, "sheet", None), header_row=getattr(a, "header_row", None))
    specmod.check(sp)
    return sp


# ---------------------------------------------------------------- check
LAST = {}   # results of the last run_check (used by review)


def run_check(ps, pmap, sp, a, d, title="Pattern check", extra_issues=None, extra_md=""):
    u = norm_unit(a.unit or (sp["unit"] if sp else pmap.get("unit", "cm")))
    sizes = ps.sizes
    if sp:
        missing = [s for s in sp["sizes"] if s not in ps.sizes]
        extra = [s for s in ps.sizes if s not in sp["sizes"]]
        if missing:
            print("! sizes in the spec but not in the pattern: %s" % ", ".join(missing))
        if extra:
            print("! sizes in the pattern but not in the spec: %s" % ", ".join(extra))
        order = [s for s in sp["sizes"] if s in ps.sizes] + [s for s in ps.sizes if s not in sp["sizes"]]
        ps.sizes = order
        sizes = order
    res = measure.run(ps, pmap, sp, sizes, default_tol=a.default_tol) if pmap else None
    issues = [] if a.no_integrity else checks.run(ps)
    issues += list(extra_issues or [])
    if sp:
        for i in sp.get("issues", []):
            if i["level"] in ("FAIL", "WARN"):
                issues.append({"level": "WARN" if i["level"] == "WARN" else "FAIL", "piece": "SPEC " + i["code"], "size": "", "msg": i["msg"]})
    if a.nest and len(ps.sizes) > 1:
        for i in grade.nest_checks(ps):
            issues.append({"level": i["level"], "piece": i["piece"], "size": "", "msg": i["msg"]})
    md = report.markdown(ps, res or {"rows": [], "grade": [], "seams": [], "notes": [], "errors": [], "base": ps.sample_size, "ptol_mm": 0},
                         issues, sp, u, title, extra_md)
    with open(os.path.join(d, "report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    sheets = []
    if res:
        sheets.append(("Summary", *report.pivot(res, u, sizes)))
        sheets.append(("POM detail", *report.pom_table(res, u)))
        sheets.append(("Grading", *report.grade_table(res, u)))
        if res["seams"]:
            sheets.append(("Seam walk", *report.seam_table(res, u)))
        report.write_csv(os.path.join(d, "measurements.csv"), *report.pom_table(res, u))
        report.write_csv(os.path.join(d, "grading.csv"), *report.grade_table(res, u))
        if res["seams"]:
            report.write_csv(os.path.join(d, "seams.csv"), *report.seam_table(res, u))
    sheets.append(("Issues", *report.issue_table(issues)))
    report.write_csv(os.path.join(d, "issues.csv"), *report.issue_table(issues))
    report.write_xlsx(os.path.join(d, "report.xlsx"), sheets)
    for nm in ps.piece_names():
        pcs = sorted(ps.by_name(nm), key=lambda p: sizes.index(p.size) if p.size in sizes else 0)
        pts = {}
        if res and pmap:
            R = res["resolver"]
            for alias, defs in pmap.get("points", {}).items():
                try:
                    if R.piece_name(alias) != nm:
                        continue
                    for pn in defs:
                        try:
                            pts[pn] = R.point(alias, pn, R.base)["pt"]
                        except Exception:
                            pass
                except measure.MapError:
                    pass
        base_first = sorted(pcs, key=lambda p: 0 if res and p.size == res["base"] else 1)
        report.svg_overlay(os.path.join(d, "nest_%s.svg" % safe(nm)), base_first, points=pts,
                           title="%s: %s (named points on base %s)" % (nm, ", ".join(p.size for p in base_first), res["base"] if res else ""))
    print(md)
    print("Written to %s/: report.md, report.xlsx, measurements.csv, grading.csv, seams.csv, issues.csv, nest_<piece>.svg" % d)
    LAST.clear()
    LAST.update({"res": res, "issues": issues, "md": md, "sizes": sizes, "unit": u})
    return 0 if "**Verdict: PASS**" in md else 1


def cmd_check(a):
    ps = load_pattern(a.file, a)
    if a.rul or ps.rules:
        sizes = [s.strip() for s in a.sizes.split(",")] if a.sizes else None
        info = dxfio.read_rul(a.rul, ps.source_unit) if a.rul else None
        if info:
            sizes = sizes or info["sizes"]
            ps = grade.expand_rul(ps, info["rules_mm"], sizes, info["sample"] or ps.sample_size)
            ps.meta = {"file": a.file + " + " + a.rul}
            ps.source_unit = info["unit"]
            ps.units_note = "from RUL"
    pmap = measure.load_map(a.map) if a.map else None
    sp = load_spec(a)
    d = outdir(a, "out_check")
    return run_check(ps, pmap, sp, a, d)


# ---------------------------------------------------------------- grade
def repair_step(ps, pmap, a, base=None):
    """Clean the pattern, only when the user asked for it (--repair). Returns (ps, pmap, issue rows)."""
    if not getattr(a, "repair", False):
        return ps, pmap, []
    fixed, maps, rows = repair.repair_set(ps)
    notes = []
    if pmap:
        pmap, notes = repair.remap_map(pmap, maps, ps, base or ps.sample_size or (ps.sizes[0] if ps.sizes else ""))
    nfix = sum(1 for r in rows if r["level"] == "FIXED")
    nfail = sum(1 for r in rows if r["level"] == "FAIL")
    print("Cleaning: %d fix(es) made, %d fault(s) to fix in the CAD system" % (nfix, nfail))
    for r in rows:
        if r["level"] != "FIXED":
            print("  %s %s %s: %s" % (r["level"], r["piece"], r["size"], r["msg"]))
    for n in notes:
        print("  map: " + n)
    return fixed, pmap, rows


def save_pattern(ps, d, stem, ou, a, base=None):
    """Write the pattern file. Several sizes are ALWAYS kept nested: base size + a grade rule on every
    point + <stem>.rul (the CAD system reads one piece with all its sizes, as in the original file).
    Sizes are written as separate pieces only when the user asked for it (--split-sizes).
    Returns (files written, issue rows)."""
    path = os.path.join(d, stem + ".dxf")
    rul, fails = dxfio.write_graded(ps, path, unit=ou, base=base)
    files = [path] + ([rul] if rul else [])
    rows = [{"level": "FAIL" if "cannot" in m or "not written" in m else "WARN", "piece": m.split(":")[0], "size": "",
             "msg": "DXF output: " + m.split(":", 1)[1].strip()} for m in fails]
    for r in rows:
        print("  %s %s: %s" % (r["level"], r["piece"], r["msg"]))
    if getattr(a, "split_sizes", False) and len(ps.sizes) > 1:
        sp = os.path.join(d, stem + "_tach_size.dxf")
        dxfio.write_pattern(ps, sp, unit=ou)
        files.append(sp)
    return files, rows


def rules_from_geometry(out):
    """Grade rule table (file axes, mm, relative to the base) read back from the final pieces."""
    rules = {}
    for name in out.piece_names():
        b = out.get(name, out.sample_size)
        if b is None:
            continue
        for s in out.sizes:
            p = out.get(name, s)
            if p is None or len(p.boundary) != len(b.boundary):
                continue
            for k, rid in b.grade.items():
                rules.setdefault(rid, {})[s] = (p.boundary[k][0] - b.boundary[k][0], p.boundary[k][1] - b.boundary[k][1])
    return rules


def fit_step(ps, pmap, sp, a, movable=None, protect=None, apply=True):
    """Fit the sizes to the spec. Sizes in protect are never changed (proposals only).
    Returns (ps, markdown, issue rows, infos)."""
    u = norm_unit(a.unit or (sp["unit"] if sp else pmap.get("unit", "cm")))
    opts = {"goal": getattr(a, "fit_goal", 0.25), "max_move_mm": getattr(a, "max_move", 4.0) * 10.0,
            "time_limit": getattr(a, "time_limit", None)}
    out, infos = solve.fit(ps, pmap, sp, ps.sizes, movable, opts, protect)
    md = solve.summary_md(infos, u)
    rows = []
    for inf in infos:
        if inf.get("protected"):
            print("  fit %s (base size, protected): %s, %d move(s) proposed, NOT applied" % (inf["size"], inf["status"], len(inf["moves"])))
            if inf["moves"]:
                rows.append({"level": "FAIL", "piece": "BASE", "size": inf["size"],
                             "msg": "the base size is off the spec and was NOT changed (it is changed only on request: --fix-base)"})
            continue
        print("  fit %s: %s, %d point move(s), %d iteration(s)" % (inf["size"], inf["status"], len(inf["moves"]), inf["iterations"]))
        if not apply:
            continue
        for t in inf["unreachable"]:
            rows.append({"level": "FAIL", "piece": "FIT", "size": inf["size"], "msg": "cannot be corrected automatically: " + t})
        for m in inf["moves"]:
            rows.append({"level": "FIXED", "piece": m["piece"], "size": inf["size"],
                         "msg": "%s moved %+.2f %s along %s to meet the spec" % (m["point"], from_mm(m["mm"], u), u, m["axis"])})
    return out, md, rows, infos


def cmd_grade(a):
    ps = load_pattern(a.file, a)
    g = grade.load_rules(a.rules)
    sp = load_spec(a)
    pmap = measure.load_map(a.map) if a.map else None
    sizes = [s.strip() for s in a.grade_sizes.split(",")] if a.grade_sizes else None
    base = str(a.base or g.get("base") or ps.sample_size or "")
    ps, pmap, extra = repair_step(ps, pmap, a, base)
    out, rep = grade.apply(ps, g, pmap, sp, sizes, a.base)
    for p in rep["pieces"]:
        if rep["pieces"][p]["unruled_turns"]:
            extra.append({"level": "FAIL", "piece": p, "size": "",
                          "msg": "turn points %s have no grade rule: they were interpolated, the corner shape is not controlled. "
                                 "Give each a rule (0,0 if it does not move)" % ", ".join(map(str, rep["pieces"][p]["unruled_turns"][:20]))})
    d = outdir(a, "out_grade")
    fit_md = ""
    if a.fit:
        if not (pmap and sp):
            raise ValueError("--fit needs --map and --spec")
        mv = solve.movable_from_rules(g, sp, out.sizes, out.sample_size)
        protect = set() if a.fix_base else {out.sample_size}
        print("Fitting the graded sizes to the spec%s..." % ("" if a.fix_base else " (base size %s protected)" % out.sample_size))
        out, fit_md, rows, _ = fit_step(out, pmap, sp, a, mv, protect)
        extra += rows
    elif pmap and sp:
        print("Increments only: no point was moved. Read the report; to correct the graded sizes to the spec, run again with --fit "
              "(the base size is changed only with --fix-base).")
    ou = norm_unit(a.dxf_unit or ("in" if ps.source_unit == "in" else "mm"))
    out.meta = {"file": os.path.join(d, "graded.dxf")}
    out.source_unit = ou
    out.units_note = "written by datpm"
    out.save(os.path.join(d, "graded_pieces.json"))
    files, wrows = save_pattern(out, d, "graded", ou, a, out.sample_size)
    extra += wrows
    with open(os.path.join(d, "grade_report.json"), "w", encoding="utf-8") as f:
        json.dump({"warnings": rep["warnings"], "pieces": rep["pieces"],
                   "per_break": {k: v for k, v in rep["per_break"].items()}}, f, ensure_ascii=False, indent=1)
    print("Graded %d pieces into sizes %s (base %s)" % (len(out.piece_names()), ", ".join(out.sizes), out.sample_size))
    for w in rep["warnings"]:
        print("  ! " + w)
    print("Written to %s/: %s (sizes nested: base size + grade rule table, one piece per pattern in the CAD), "
          "graded_pieces.json, grade_report.json" % (d, ", ".join(os.path.basename(f) for f in files)))
    if pmap or sp:
        a.nest = True
        return run_check(out, pmap, sp, a, d, "Graded pattern check", extra, fit_md)
    return 1 if any(r["level"] == "FAIL" for r in extra) else 0


def cmd_repair(a):
    ps = load_pattern(a.file, a)
    fixed, maps, rows = repair.repair_set(ps)
    d = outdir(a, "out_repair")
    fixed.meta = dict(ps.meta, file=os.path.join(d, "repaired.dxf"))
    fixed.save(os.path.join(d, "repaired_pieces.json"))
    ou = norm_unit(a.dxf_unit or ("in" if ps.source_unit == "in" else "mm"))
    files, wrows = save_pattern(fixed, d, "repaired", ou, a)
    rows += wrows
    report.write_csv(os.path.join(d, "repair_log.csv"), *report.issue_table(rows))
    if a.map:
        pmap = measure.load_map(a.map)
        pm2, notes = repair.remap_map(pmap, maps, ps, ps.sample_size or ps.sizes[0])
        with open(os.path.join(d, "pom_map_repaired.json"), "w", encoding="utf-8") as f:
            json.dump(pm2, f, ensure_ascii=False, indent=1)
        for n in notes:
            print("  map: " + n)
    print(report.md_table(*report.issue_table(rows)) if rows else "Nothing to clean.")
    print("Written %s/: %s, repaired_pieces.json, repair_log.csv%s (the original file is unchanged)"
          % (d, ", ".join(os.path.basename(f) for f in files), ", pom_map_repaired.json" if a.map else ""))
    return 1 if any(r["level"] == "FAIL" for r in rows) else 0


def cmd_fix(a):
    """Correct sizes to the spec. Without --confirm: proposal only, nothing is written."""
    ps = load_pattern(a.file, a)
    pmap = measure.load_map(a.map)
    sp = load_spec(a)
    if not sp:
        raise ValueError("fix needs the customer spec (--spec)")
    g = grade.load_rules(a.rules) if a.rules else None
    base = str(a.base or (g or {}).get("base") or ps.sample_size or "")
    if not base and not a.fix_base and len(ps.sizes) > 1:
        raise ValueError("the base size is unknown: give --base M (it is protected unless --fix-base)")
    if len(ps.sizes) == 1 and not a.fix_base:
        raise ValueError("this file holds only one size (%s): it is the base size, changed only with --fix-base" % ps.sizes[0])
    ps, pmap, extra = repair_step(ps, pmap, a, base)
    order = [s for s in sp["sizes"] if s in ps.sizes] + [s for s in ps.sizes if s not in sp["sizes"]]
    ps.sizes = order
    mv = None
    if g:
        mv = solve.movable_from_rules(g, sp, [s for s in g.get("sizes", ps.sizes) if s in ps.sizes] or ps.sizes, base)
    keep = [s.strip() for s in a.sizes_only.split(",")] if a.sizes_only else None
    protect = set() if a.fix_base else {base}
    if keep:
        protect |= {s for s in ps.sizes if s not in keep}
    print("Sizes protected (not changed): %s" % (", ".join(sorted(protect)) or "none"))
    work, fit_md, rows, infos = fit_step(ps, pmap, sp, a, mv, protect, apply=a.confirm)
    d = outdir(a, "out_fix")
    u = norm_unit(a.unit or sp["unit"])
    if not a.confirm:
        with open(os.path.join(d, "fix_proposal.md"), "w", encoding="utf-8") as f:
            f.write("# Fix proposal (NOT applied)\n\n" + fit_md)
        print(fit_md)
        print("PROPOSAL ONLY: nothing was changed and no pattern file was written (%s/fix_proposal.md)." % d)
        print("Apply it only after the user agrees: same command + --confirm (the base size also needs --fix-base).")
        return 1 if any(i["moves"] or i["unreachable"] for i in infos if not i.get("protected")) else 0
    extra += rows
    ou = norm_unit(a.dxf_unit or ("in" if ps.source_unit == "in" else "mm"))
    work.meta = dict(ps.meta, file=os.path.join(d, "fixed.dxf"))
    work.save(os.path.join(d, "fixed_pieces.json"))
    files, wrows = save_pattern(work, d, "fixed", ou, a, base or None)
    extra += wrows
    print("Written %s/: %s and fixed_pieces.json (sizes nested as in the original; the original file is unchanged)"
          % (d, ", ".join(os.path.basename(f) for f in files)))
    a.nest = a.nest or len(work.sizes) > 1
    return run_check(work, pmap, sp, a, d, "Corrected pattern check", extra, fit_md)


def cmd_review(a):
    """First look at a job: inspect + spec + points + check, one report in Vietnamese, and a
    proposal of corrections that is NOT applied. Nothing in the pattern is changed."""
    import contextlib
    import io
    d = outdir(a, "out_review")
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        ps = load_pattern(a.file, a)
    u = norm_unit(a.unit or "cm")
    base = str(a.base or ps.sample_size or (ps.sizes[len(ps.sizes) // 2] if ps.sizes else ""))
    L = []
    issues_all = []
    # ---- 1. inspect
    ps.save(os.path.join(d, "pieces.json"))
    rows = []
    for nm in ps.piece_names():
        for p in sorted(ps.by_name(nm), key=lambda p: ps.sizes.index(p.size) if p.size in ps.sizes else 0):
            rows.append([p.name, p.extra.get("original_name", "") or "-", p.size, p.qty or "-", len(p.boundary), len(p.turn),
                         len(p.notches), "có" if p.sew else "KHÔNG", "có" if p.grain else "KHÔNG", fmt(p.perimeter(), u)])
    # ---- 2. spec
    sp = None
    spec_md = "Chưa có bảng thông số (thêm `--spec thongso.xlsx`).\n"
    if a.spec:
        sp = load_spec(a)
        specmod.save(sp, os.path.join(d, "spec.json"))
        with open(os.path.join(d, "spec_check.md"), "w", encoding="utf-8") as f:
            f.write(specmod.to_markdown(sp))
        sfail = [i for i in sp.get("issues", []) if i["level"] in ("FAIL", "WARN")]
        spec_md = "- File: `%s`, đơn vị **%s**, size: %s, %d POM\n" % (a.spec, sp["unit"], ", ".join(sp["sizes"]), len(sp["poms"]))
        if sfail:
            spec_md += "- **Bảng thông số có %d điểm cần xem** (bước nhảy lạ, thiếu giá trị, đổi dấu):\n" % len(sfail)
            spec_md += "".join("  - %s `%s`: %s\n" % (i["level"], i["code"], i["msg"]) for i in sfail[:30])
        else:
            spec_md += "- Không thấy lỗi trong bảng thông số.\n"
    # ---- 3. points (base size, every piece)
    pdir = os.path.join(d, "points")
    os.makedirs(pdir, exist_ok=True)
    pfiles = []
    for nm in ps.piece_names():
        p = ps.get(nm, base) or ps.by_name(nm)[0]
        R0 = measure.Resolver(ps, {"unit": u, "points": {}, "poms": {}, "base_size": p.size})
        f = R0.framed(nm, p.size)
        report.svg_overlay(os.path.join(pdir, "points_%s_%s.svg" % (safe(p.name), safe(p.size))), [p], show_index=True,
                           title="%s %s: point numbers (black = turn point)" % (p.name, p.size))
        report.write_csv(os.path.join(pdir, "points_%s_%s.csv" % (safe(p.name), safe(p.size))),
                         ["idx", "type", "x " + u, "y " + u, "rule"],
                         [[i, "TURN" if i in p.turn else "curve", fmt(q[0], u), fmt(q[1], u), p.grade.get(i, "")]
                          for i, q in enumerate(f["pts"])])
        pfiles.append("points_%s_%s.svg/.csv" % (safe(p.name), safe(p.size)))
    # ---- 4. check
    pmap = measure.load_map(a.map) if a.map else None
    res = None
    verdict = None
    if pmap and sp:
        cdir = os.path.join(d, "check")
        os.makedirs(cdir, exist_ok=True)
        a.nest = True
        a.no_integrity = False
        with contextlib.redirect_stdout(io.StringIO()):
            code = run_check(ps, pmap, sp, a, cdir, "Pattern check")
        res, issues_all, u = LAST["res"], LAST["issues"], LAST["unit"]
        verdict = code == 0
    else:
        with contextlib.redirect_stdout(io.StringIO()):
            issues_all = checks.run(ps)
    # ---- 5. proposal (dry run, nothing applied)
    infos = []
    if res and not a.no_proposal:
        bad = [r for r in res["rows"] if r.get("status") in ("WARN", "FAIL")] + [r for r in res["seams"] if r.get("status") == "FAIL"]
        if bad:
            print("Computing the fix proposal (nothing is changed; add --no-proposal to skip this step)...", file=sys.stderr)
            a2 = argparse.Namespace(unit=u, fit_goal=0.25, max_move=4.0, time_limit=a.time_limit)
            with contextlib.redirect_stdout(io.StringIO()):
                _, _, _, infos = fit_step(ps, pmap, sp, a2, None, protect=set(ps.sizes), apply=False)
    # ---- report
    title = "Báo cáo kiểm tra rập: %s" % os.path.basename(a.file)
    if verdict is None:
        concl = "CHƯA KIỂM TRA THÔNG SỐ (thiếu %s)" % (" và ".join(x for x, ok in (("bảng thông số --spec", sp), ("map đo --map", pmap)) if not ok))
    else:
        concl = "ĐẠT: rập đúng thông số" if verdict else "CHƯA ĐẠT: thông số đang lệch"
    L += ["# " + title, "", "**Kết luận: %s**" % concl, "",
          "> Báo cáo này **chỉ kiểm tra, không sửa gì**. File rập gốc giữ nguyên. Size gốc: **%s**." % base, ""]
    L += ["## 1. File rập", "",
          "- File: `%s`" % a.file,
          "- Đơn vị DXF: **%s** (%s)%s" % (ps.source_unit, ps.units_note, "  ⚠ cần xác nhận" if "CHECK" in str(ps.units_note).upper() else ""),
          "- Size trong file: %s; size gốc: %s" % (", ".join(ps.sizes), base)]
    if ps.meta.get("renamed"):
        L.append("- Tên chi tiết đã đổi sang tiếng Việt không dấu: " + ", ".join(
            "%s → %s" % (names.rescue_mojibake(o), n) for o, n in ps.meta["renamed"].items()))
    L += ["", report.md_table(["Chi tiết", "Tên gốc", "Size", "SL", "Điểm", "Góc", "Bấm", "Đường may", "Canh sợi", "Chu vi " + u], rows), ""]
    if ps.warnings:
        L += ["Cảnh báo khi đọc file:", ""] + ["- %s" % w for w in ps.warnings] + [""]
    L += ["## 2. Bảng thông số", "", spec_md]
    L += ["## 3. Điểm rập (để viết map đo)", "",
          "Đã xuất số thứ tự điểm của từng chi tiết ở size %s trong thư mục `points/`: %s." % (base, ", ".join(pfiles)), ""]
    L += ["## 4. Kiểm tra theo thông số", ""]
    if res:
        c, g, sm, ii = report.summary_counts(res, issues_all)
        L += ["| Hạng mục | Đạt | Cảnh báo | Lỗi |", "|---|---|---|---|",
              "| POM so với thông số | %d | %d | %d (+%d không đo được) |" % (c["OK"], c["WARN"], c["FAIL"], c["ERR"]),
              "| Bước nhảy giữa các size | %d | %d | %d |" % (g["OK"], g["WARN"], g["FAIL"]),
              "| Đi đường may | %d | - | %d (+%d không đo được) |" % (sm["OK"], sm["FAIL"], sm["ERR"]),
              "| Chi tiết, bảng thông số, bộ nhảy | - | %d | %d |" % (ii["WARN"], ii["FAIL"]), ""]
        badp = [r for r in res["rows"] if r.get("status") in ("WARN", "FAIL", "ERR")]
        if badp:
            L += ["### POM đang lệch", "", report.md_table(["Size", "POM", "Mô tả", "Đo trên rập", "Thông số", "Lệch", "Trạng thái"],
                  [[r["size"], r["code"], r.get("desc", ""), fmt(r.get("measured_mm"), u), fmt(r.get("expected_mm"), u),
                    ("%+.2f" % from_mm(r["diff_mm"], u)) if r.get("diff_mm") is not None else "-",
                    {"WARN": "Cảnh báo", "FAIL": "LỖI", "ERR": "Không đo được"}[r["status"]] + (" (size gốc)" if r["size"] == base else "")]
                   for r in badp]), ""]
        badg = [r for r in res["grade"] if r["status"] in ("WARN", "FAIL")]
        if badg:
            L += ["### Bước nhảy lệch so với bảng thông số", "", report.md_table(["POM", "Từ size", "Sang size", "Bước nhảy rập", "Bước nhảy thông số", "Lệch", "Trạng thái"],
                  [[r["code"], r["from"], r["to"], "%+.2f" % from_mm(r["measured_inc_mm"], u), "%+.2f" % from_mm(r["spec_inc_mm"], u),
                    "%+.2f" % from_mm(r["diff_mm"], u), "LỖI" if r["status"] == "FAIL" else "Cảnh báo"] for r in badg]), ""]
        bads = [r for r in res["seams"] if r.get("status") != "OK"]
        if bads:
            L += ["### Đường may không khớp", "", report.md_table(["Size", "Đường may", "Cạnh A", "Cạnh B", "Lệch (sau cử động)"],
                  [[r["size"], r["name"], fmt(r.get("a_mm"), u), fmt(r.get("b_mm"), u),
                    ("%+.2f" % from_mm(r["diff_mm"], u)) if r.get("diff_mm") is not None else r.get("error", "")] for r in bads]), ""]
        bi = [i for i in issues_all if i["level"] == "FAIL"]
        if bi:
            L += ["### Lỗi chi tiết / bộ nhảy", ""] + ["- %s %s: %s" % (i.get("piece", ""), i.get("size", ""), i["msg"]) for i in bi] + [""]
        L += ["Báo cáo chi tiết (tiếng Anh): `check/report.md`, `check/report.xlsx`; hình chồng size: `check/nest_<chi tiết>.svg`.", ""]
    else:
        L += ["Chưa đo POM: cần bảng thông số (`--spec`) và map đo (`--map pom_map.json`, viết theo các điểm ở mục 3, mẫu trong `templates/`).", ""]
        fl = [i for i in issues_all if i["level"] == "FAIL"]
        if fl:
            L += ["Lỗi chi tiết thấy được khi chưa có map:", ""] + ["- %s %s: %s" % (i["piece"], i["size"], i["msg"]) for i in fl] + [""]
    L += ["## 5. Đề xuất sửa (CHƯA áp dụng)", ""]
    moved = [(i, m) for i in infos for m in i["moves"]]
    if not res:
        L += ["Chưa có, vì chưa đo được thông số.", ""]
    elif not moved and verdict:
        L += ["Không cần sửa.", ""]
    elif not moved:
        L += ["Không tìm được cách dời điểm để sửa tự động (xem các dòng lỗi ở trên; có thể map đo sai hoặc cần sửa trong CAD).", ""]
    else:
        L += ["Máy tính thử (không ghi file) cần dời những điểm sau để mọi POM đúng thông số và mọi đường may khớp:", "",
              report.md_table(["Size", "Chi tiết", "Điểm", "Số điểm", "Trục", "Dời (%s)" % u],
                              [[i["size"] + (" (SIZE GỐC)" if i["size"] == base else ""), m["piece"], m["point"], m["vertex"],
                                m["axis"], "%+.2f" % from_mm(m["mm"], u)] for i, m in moved]), ""]
        for i in infos:
            for t in i["unreachable"]:
                L.append("- Size %s: không sửa tự động được: %s" % (i["size"], t))
        L.append("")
    L += ["## 6. Bạn có muốn sửa không?", ""]
    if verdict:
        L += ["Rập đạt thông số. Không cần sửa. Có thể chuyển sang nhảy size hoặc giao sản xuất.", ""]
    elif res:
        base_bad = any(i["size"] == base and i["moves"] for i in infos)
        others = sorted({i["size"] for i in infos if i["size"] != base and i["moves"]}, key=lambda x: ps.sizes.index(x) if x in ps.sizes else 0)
        cmd = "python scripts/datpm.py fix %s --spec %s --map %s --base %s --out out/fix" % (a.file, a.spec, a.map, base)
        L += ["Thông số đang lệch. **Chưa có gì bị sửa.** Hãy chọn:", ""]
        opts = []
        if others:
            opts.append("**Sửa các size %s, giữ nguyên size gốc %s**:  `%s --confirm`" % (", ".join(others), base, cmd))
        if base_bad:
            opts.append("**Sửa cả size gốc %s** (chỉ khi bạn đồng ý sửa size gốc):  `%s --confirm --fix-base`" % (base, cmd))
        opts += ["Sửa bằng tay từng điểm (lệnh `adjust`), hoặc sửa trong CAD rồi kiểm tra lại.",
                 "Không sửa: giữ báo cáo này để gửi khách / kỹ thuật xác nhận."]
        L += ["%d. %s" % (k + 1, o) for k, o in enumerate(opts)]
        L += ["", "Trả lời bằng số lựa chọn. Lệnh sửa chỉ chạy khi bạn đồng ý.", ""]
    else:
        L += ["Chưa thể kết luận đúng/sai thông số. Bước tiếp theo: xác nhận đơn vị và cách đo, viết map đo theo các điểm ở mục 3, "
              "rồi chạy lại `review` kèm `--map pom_map.json`. Chưa có gì bị sửa.", ""]
    md = "\n".join(L) + "\n"
    with open(os.path.join(d, "BAO_CAO_KIEM_TRA.md"), "w", encoding="utf-8") as f:
        f.write(md)
    sheets = []
    if res:
        sheets += [("Tong hop", *report.pivot(res, u, LAST["sizes"])), ("POM", *report.pom_table(res, u)),
                   ("Buoc nhay", *report.grade_table(res, u))]
        if res["seams"]:
            sheets.append(("Duong may", *report.seam_table(res, u)))
    if moved:
        sheets.append(("De xuat sua", ["Size", "Chi tiet", "Diem", "So diem", "Truc", "Doi (%s)" % u],
                       [[i["size"] + (" (SIZE GOC)" if i["size"] == base else ""), m["piece"], m["point"], m["vertex"], m["axis"],
                         round(from_mm(m["mm"], u), 3)] for i, m in moved]))
    sheets.append(("Loi", *report.issue_table(issues_all)))
    report.write_xlsx(os.path.join(d, "BAO_CAO_KIEM_TRA.xlsx"), sheets)
    print(md)
    print("Written: %s/BAO_CAO_KIEM_TRA.md, BAO_CAO_KIEM_TRA.xlsx, points/, %sspec_check.md, pieces.json. Nothing was changed." % (
        d, "check/, " if res else ""))
    return 0 if verdict else 1


def cmd_expand(a):
    a.no_rul = True
    ps = load_pattern(a.file, a)
    info = dxfio.read_rul(a.rul, a.units or ps.source_unit)
    for w in info.get("warnings", []):
        print("! " + w)
    sizes = [s.strip() for s in a.sizes.split(",")] if a.sizes else info["sizes"]
    out = grade.expand_rul(ps, info["rules_mm"], sizes, info["sample"] or ps.sample_size)
    d = outdir(a, "out_expand")
    out.save(os.path.join(d, "pieces.json"))
    dxfio.write_pattern(out, os.path.join(d, "expanded_nest.dxf"), unit="in" if info["unit"] == "in" else "mm")
    for w in out.warnings:
        print("! " + w)
    for nm in out.piece_names():
        report.svg_overlay(os.path.join(d, "nest_%s.svg" % safe(nm)), out.by_name(nm), title=nm)
    print("Expanded %d base pieces into %d sizes: %s/expanded_nest.dxf, pieces.json, nest_<piece>.svg" % (
        len(out.piece_names()), len(sizes), d))
    return 0


def cmd_rules(a):
    ps = load_pattern(a.file, a)
    base = a.base or ps.sample_size or ps.sizes[len(ps.sizes) // 2]
    ex = grade.extract_rules(ps, base)
    d = outdir(a, "out_rules")
    u = norm_unit(a.unit or "cm")
    rows = []
    rules_mm = {}
    rid = 0
    for nm, r in ex.items():
        if not r["ok"]:
            print("! %s: %s" % (nm, r["msg"]))
            continue
        bp = ps.get(nm, base)
        for k in sorted(r["vertex_deltas"]):
            rid += 1
            rules_mm[str(rid)] = r["vertex_deltas"][k]
            if k in bp.turn or a.all_points:
                rows.append([nm, k, "TURN" if k in bp.turn else "curve", rid] +
                            ["%s,%s" % (fmt(r["vertex_deltas"][k][s][0], u), fmt(r["vertex_deltas"][k][s][1], u)) if s in r["vertex_deltas"][k] else "" for s in ps.sizes])
    report.write_csv(os.path.join(d, "grade_rules.csv"), ["Piece", "Vertex", "Type", "Rule"] + ["%s dx,dy (%s)" % (s, u) for s in ps.sizes], rows)
    dxfio.write_rul(os.path.join(d, "extracted.rul"), ps.sizes, base, rules_mm, "in" if ps.source_unit == "in" else "mm")
    issues = grade.nest_checks(ps, base)
    print("Grade rules relative to base %s (file axes, %s), turn points:" % (base, u))
    print(report.md_table(["Piece", "Vertex", "Type", "Rule"] + ps.sizes, rows[:200]))
    print("\nNest checks:")
    for i in issues:
        print("  %s %s: %s" % (i["level"], i["piece"], i["msg"]))
    if not issues:
        print("  none")
    print("\nWritten: %s/grade_rules.csv, %s/extracted.rul" % (d, d))
    return 0


def cmd_adjust(a):
    ps = load_pattern(a.file, a)
    pmap = measure.load_map(a.map)
    with open(a.moves, encoding="utf-8") as f:
        adj = json.load(f)
    out, log = grade.adjust(ps, adj, pmap)
    d = outdir(a, "out_adjust")
    for l in log:
        print("  " + l)
    ou = norm_unit(a.dxf_unit or ("in" if ps.source_unit == "in" else "mm"))
    out.save(os.path.join(d, "adjusted_pieces.json"))
    files, _ = save_pattern(out, d, "adjusted", ou, a)
    print("Written %s/: %s and adjusted_pieces.json (the original file is unchanged)" % (d, ", ".join(os.path.basename(f) for f in files)))
    if a.spec:
        out.meta["file"] = os.path.join(d, "adjusted.dxf")
        return run_check(out, pmap, load_spec(a), a, d, "Adjusted pattern check")
    return 0


def cmd_export(a):
    ps = load_pattern(a.file, a)
    d = outdir(a, "out_export")
    if a.format == "dxf":
        files, _ = save_pattern(ps, d, "pattern", norm_unit(a.dxf_unit or "mm"), a)
        print("Written %s" % ", ".join(files))
    else:
        for nm in ps.piece_names():
            report.svg_overlay(os.path.join(d, "%s.svg" % safe(nm)), ps.by_name(nm), title=nm)
        print("Written one SVG per piece in %s" % d)
    return 0


def cmd_selftest(a):
    test = os.path.join(HERE, "..", "tests", "test_datpm.py")
    if not os.path.exists(test):
        print("!! tests/test_datpm.py not found next to scripts/")
        return 2
    import subprocess
    return subprocess.call([sys.executable, test])


def _utf8_console():
    """Windows: when Claude Code runs the script, stdout is a pipe in the ANSI code page (cp1252) and
    Vietnamese or Chinese text would stop the script with UnicodeEncodeError. Write UTF-8 instead."""
    for st in (sys.stdout, sys.stderr):
        try:
            if (st.encoding or "").lower().replace("-", "") != "utf8":
                st.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv=None):
    _utf8_console()
    ap = argparse.ArgumentParser(prog="datpm", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, pattern=True):
        if pattern:
            p.add_argument("file")
            p.add_argument("--units", help="unit of the DXF coordinates if not detected: mm, cm, in")
            p.add_argument("--layer-map", help="JSON {layer name: ASTM layer number} for named layers")
            p.add_argument("--sizes", help="size order, comma separated (also used to read sizes from block names)")
            p.add_argument("--rul", help="RUL grade rule table that goes with the DXF (default: <name>.rul next to it)")
            p.add_argument("--no-rul", action="store_true", help="read only the sizes drawn in the DXF, ignore a .rul next to it")
            p.add_argument("--encoding", help="text encoding of the DXF if names read wrong: gbk, big5, cp1258, cp1252, utf-8")
            p.add_argument("--keep-names", action="store_true",
                           help="keep Chinese/Vietnamese piece names as they are (default: Vietnamese, no accents, upper case: THANTRUOC)")
            p.add_argument("--name-map", help="JSON glossary for piece names, e.g. {\"领座\": \"Chân cổ\"}")
        p.add_argument("--out", help="output folder")
        p.add_argument("--unit", help="unit for reports: cm, mm, in")

    p = sub.add_parser("inspect")
    common(p)
    p.set_defaults(fn=cmd_inspect)
    p = sub.add_parser("points")
    common(p)
    p.add_argument("--piece")
    p.add_argument("--size")
    p.add_argument("--turns-only", action="store_true")
    p.set_defaults(fn=cmd_points)
    p = sub.add_parser("spec")
    p.add_argument("file")
    p.add_argument("--unit", help="unit of the spec values if the sheet does not say: cm or in")
    p.add_argument("--sizes", help="size column labels, comma separated, if not detected")
    p.add_argument("--sheet", help="sheet name or number (xlsx)")
    p.add_argument("--header-row", type=int, help="row number of the size header")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_spec)

    def specargs(p):
        p.add_argument("--spec", help="customer spec: xlsx, csv or spec.json")
        p.add_argument("--spec-unit", help="unit of the spec if the sheet does not say")
        p.add_argument("--spec-sizes", help="size labels of the spec if not detected")
        p.add_argument("--sheet")
        p.add_argument("--header-row", type=int)
        p.add_argument("--map", help="POM map JSON: how each POM is measured on the pattern")
        p.add_argument("--default-tol", type=float, help="tolerance for POMs without one (spec unit)")
        p.add_argument("--no-integrity", action="store_true", help="skip piece integrity checks")
        p.add_argument("--nest", action="store_true", help="also check the graded nest (increments, crossings)")

    def fitargs(p):
        p.add_argument("--repair", action="store_true", help="clean the pattern first (duplicate points, spikes, loops, stray notches)")
        p.add_argument("--no-repair", action="store_true", help=argparse.SUPPRESS)
        p.add_argument("--fix-base", action="store_true",
                       help="also change the base (sample) size; without it the base size is never modified")
        p.add_argument("--fit-goal", type=float, default=0.25,
                       help="fit each POM/seam to this fraction of its tolerance (default 0.25)")
        p.add_argument("--max-move", type=float, default=4.0,
                       help="largest move of one point, in cm (default 4)")
        p.add_argument("--time-limit", type=float, default=None,
                       help="seconds the fit may take before it stops with a partial result (default: no limit)")

    p = sub.add_parser("check")
    common(p)
    specargs(p)
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser("review")
    common(p)
    specargs(p)
    p.add_argument("--base", help="base (sample) size")
    p.add_argument("--no-proposal", action="store_true", help="skip the fix proposal (faster on large patterns)")
    p.add_argument("--time-limit", type=float, default=120.0,
                   help="seconds the fix proposal may take before it stops with a partial result (default 120)")
    p.set_defaults(fn=cmd_review)
    p = sub.add_parser("measure")
    common(p)
    specargs(p)
    p.set_defaults(fn=lambda a: (setattr(a, "no_integrity", True), cmd_check(a))[1])
    p = sub.add_parser("grade")
    p.add_argument("--split-sizes", action="store_true",
                   help="ALSO write <name>_tach_size.dxf with every size as its own piece; only when the user asks for it")
    common(p)
    specargs(p)
    p.add_argument("--rules", required=True, help="grade rules JSON")
    p.add_argument("--base", help="base (sample) size")
    p.add_argument("--grade-sizes", help="sizes to produce, comma separated (default: rules or spec sizes)")
    p.add_argument("--dxf-unit", help="unit of the written DXF/RUL: mm (default) or in")
    fitargs(p)
    p.add_argument("--fit", action="store_true", help="after grading, correct the graded sizes to the spec (only when the user asked)")
    p.add_argument("--no-fit", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(fn=cmd_grade)
    p = sub.add_parser("repair")
    p.add_argument("--split-sizes", action="store_true",
                   help="ALSO write <name>_tach_size.dxf with every size as its own piece; only when the user asks for it")
    common(p)
    p.add_argument("--map", help="POM map: written again with the new vertex numbers")
    p.add_argument("--dxf-unit")
    p.set_defaults(fn=cmd_repair)
    p = sub.add_parser("fix")
    p.add_argument("--split-sizes", action="store_true",
                   help="ALSO write <name>_tach_size.dxf with every size as its own piece; only when the user asks for it")
    common(p)
    specargs(p)
    fitargs(p)
    p.add_argument("--rules", help="grade rules JSON: only ruled points move, along the axes they grade")
    p.add_argument("--base")
    p.add_argument("--sizes-only", help="correct only these sizes, comma separated")
    p.add_argument("--confirm", action="store_true",
                   help="apply the correction and write fixed.dxf; without it fix only shows the proposal")
    p.add_argument("--dxf-unit")
    p.set_defaults(fn=cmd_fix)
    p = sub.add_parser("expand")
    common(p)
    p.set_defaults(fn=cmd_expand)
    p = sub.add_parser("rules")
    common(p)
    p.add_argument("--base")
    p.add_argument("--all-points", action="store_true", help="list curve points too")
    p.set_defaults(fn=cmd_rules)
    p = sub.add_parser("adjust")
    p.add_argument("--split-sizes", action="store_true",
                   help="ALSO write <name>_tach_size.dxf with every size as its own piece; only when the user asks for it")
    common(p)
    specargs(p)
    p.add_argument("--moves", required=True, help="JSON of point moves (see references/pom-map-format.md)")
    p.add_argument("--dxf-unit")
    p.set_defaults(fn=cmd_adjust)
    p = sub.add_parser("export")
    p.add_argument("--split-sizes", action="store_true",
                   help="ALSO write <name>_tach_size.dxf with every size as its own piece; only when the user asks for it")
    common(p)
    p.add_argument("--format", choices=["dxf", "svg"], default="dxf")
    p.add_argument("--dxf-unit")
    p.set_defaults(fn=cmd_export)
    p = sub.add_parser("selftest")
    p.set_defaults(fn=cmd_selftest)
    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except (ValueError, measure.MapError, FileNotFoundError, KeyError) as e:
        print("!! %s: %s" % (type(e).__name__, e))
        return 2


if __name__ == "__main__":
    sys.exit(main())
