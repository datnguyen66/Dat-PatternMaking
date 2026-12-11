"""Build the worked example 'basic-tee': a T-shirt (front and back on the fold, sleeve) in sizes
S, M, L, XL, drafted size by size from the spec, written as an AAMA DXF, plus the spec sheet,
the POM map and the grade rules. Run: python tests/make_example.py [out_folder]
"""
import csv
import json
import math
import os
import sys

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(SKILL, "scripts")
sys.path.insert(0, SCRIPTS)

import dxfio  # noqa: E402
import geom  # noqa: E402
from model import Piece, PatternSet  # noqa: E402

SIZES = ["S", "M", "L", "XL"]
# customer spec, cm (half measures where the name says 1/2)
SPEC = {
    "A": ("1/2 Chest at underarm", 1.0, [50, 52, 54, 57]),
    "B": ("Body length from HPS", 1.0, [68, 70, 72, 74]),
    "C": ("Across shoulder", 0.5, [44, 46, 48, 50.5]),
    "D": ("Neck width seam to seam", 0.5, [17.4, 18, 18.6, 19.2]),
    "E": ("Front neck drop from HPS", 0.3, [8.7, 9, 9.3, 9.6]),
    "F": ("1/2 Bottom opening", 1.0, [48, 50, 52, 55]),
    "G": ("Armhole along the curve (front + back)", 0.5, None),  # filled from the draft
    "H": ("Sleeve length from top of cap", 0.5, [19.5, 20, 20.5, 21]),
    "I": ("1/2 Bicep", 0.5, [17.5, 18, 18.5, 19.25]),
    "J": ("1/2 Sleeve opening", 0.5, [15.5, 16, 16.5, 17.25]),
}
AD = [23.5, 24, 24.5, 25.25]      # armhole depth from HPS (not in the spec, internal)
CH = [9.75, 10, 10.25, 10.6]     # sleeve cap height
SHOULDER_DROP = 4.0
BACK_NECK_DROP = 2.0
SA = 1.0
HEM = 2.0
N_CURVE = 10


def bezier(p0, p1, p2, p3, n=N_CURVE):
    out = []
    for k in range(1, n):
        t = k / n
        a = (1 - t) ** 3
        b = 3 * (1 - t) ** 2 * t
        c = 3 * (1 - t) * t ** 2
        d = t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def body(i, back=False):
    """Net (sew line) outline of a half front or back, cm, CF/CB on x=0, hem on y=0. Returns pts, landmarks."""
    A, B, C, D, E, F = (SPEC[k][2][i] for k in "ABCDEF")
    L = B
    ua = (A / 2, L - AD[i])
    sp = (C / 2, L - SHOULDER_DROP)
    snp = (D / 2, L)
    drop = BACK_NECK_DROP if back else E
    pts = [(0.0, 0.0), (F / 2, 0.0), ua]
    if back:
        pts += bezier(ua, (ua[0] - 2.2, ua[1] + 0.8), (sp[0] - 0.3, sp[1] - 7), sp)
    else:
        pts += bezier(ua, (ua[0] - 3.0, ua[1] + 0.5), (sp[0] - 0.8, sp[1] - 7), sp)
    pts += [sp, snp]
    for k in range(1, N_CURVE):
        t = math.radians(90 * k / N_CURVE)
        pts.append((snp[0] * math.cos(t), L - drop * math.sin(t)))
    pts.append((0.0, L - drop))
    marks = {"CF_HEM": 0, "SIDE_HEM": 1, "UA": 2, "SP": 3 + N_CURVE - 1, "SNP": 3 + N_CURVE, "CF_NECK": len(pts) - 1}
    # edge SA: 0 CF_HEM->SIDE_HEM hem, 1 side seam, armhole..., shoulder, neck..., last = fold
    sas = []
    for k in range(len(pts)):
        if k == 0:
            sas.append(HEM)
        elif k == len(pts) - 1:
            sas.append(0.0)  # fold
        else:
            sas.append(SA)
    return pts, marks, sas


def sleeve(i):
    H, I2, J2 = SPEC["H"][2][i], SPEC["I"][2][i], SPEC["J"][2][i]
    yu = H - CH[i]
    top = (0.0, H)
    ur, ul = (I2, yu), (-I2, yu)
    pts = [(-J2, 0.0), (J2, 0.0), ur]
    pts += bezier(ur, (I2 - 4.5, yu + 1.2), (I2 * 0.45, H), top)
    pts.append(top)
    pts += bezier(top, (-I2 * 0.45, H), (-I2 + 4.5, yu + 1.2), ul)
    pts.append(ul)
    marks = {"HEM_L": 0, "HEM_R": 1, "UA_R": 2, "CAP_TOP": 3 + N_CURVE - 1, "UA_L": len(pts) - 1}
    sas = [HEM] + [SA] * (len(pts) - 1)
    return pts, marks, sas


def cm(p):
    return (p[0] * 10.0, p[1] * 10.0)


def make_piece(name, size, net, sas, marks, qty, grain, fold, notches_net):
    netmm = [cm(p) for p in net]
    cut = geom.offset_polygon(netmm, [-s * 10 for s in sas])
    assert len(cut) == len(netmm), "bevel changed the vertex count"
    p = Piece(name, size, cut)
    p.turn = {marks[k] for k in marks}
    p.sew = [netmm]
    p.sew_closed = [True]
    p.qty = qty
    p.material = "SHELL"
    p.grain = (cm(grain[0]), cm(grain[1]))
    if fold:
        p.mirror = (cut[marks["CF_HEM"]], cut[marks["CF_NECK"]])
        p.annotations = ["Cut on fold"]
    for q in notches_net:
        s, on, d, _ = geom.project(cut, cm(q))
        p.notches.append({"pt": on, "type": "slit"})
    p.recompute_notch_params()
    return p


def build(sizes_idx=range(4)):
    ps = PatternSet()
    ps.style = "BASIC-TEE"
    ps.sample_size = "M"
    for i in sizes_idx:
        s = SIZES[i]
        for nm, back in (("FRONT", False), ("BACK", True)):
            net, marks, sas = body(i, back)
            # side seam notch at waist level (30 cm above hem), net point on the side seam
            ua = net[marks["UA"]]
            sh = net[marks["SIDE_HEM"]]
            t = 30.0 / ua[1]
            notch = (sh[0] + (ua[0] - sh[0]) * t, 30.0)
            ps.pieces.append(make_piece(nm, s, net, sas, marks, "1", ((10, 10), (10, 50)), True, [notch]))
        net, marks, sas = sleeve(i)
        ps.pieces.append(make_piece("SLEEVE", s, net, sas, marks, "2", ((0, 3), (0, SPEC["H"][2][i] - 4)), False,
                                    [net[marks["CAP_TOP"]]]))
    ps.order_sizes(SIZES)
    return ps


def armhole_spec():
    vals = []
    for i in range(4):
        tot = 0.0
        for back in (False, True):
            net, marks, _ = body(i, back)
            seg = net[marks["UA"]:marks["SP"] + 1]
            tot += geom.polyline_length(seg)
        vals.append(round(tot, 1))
    return vals


def cap_minus_armhole():
    out = []
    for i in range(4):
        net, marks, _ = sleeve(i)
        cap = geom.polyline_length(net[marks["UA_R"]:marks["UA_L"] + 1])
        tot = 0.0
        for back in (False, True):
            n2, m2, _ = body(i, back)
            tot += geom.polyline_length(n2[m2["UA"]:m2["SP"] + 1])
        out.append(cap - tot)
    return out


def write_all(out):
    os.makedirs(out, exist_ok=True)
    SPEC["G"] = (SPEC["G"][0], 0.5, armhole_spec())
    ps = build()
    dxfio.write_pattern(ps, os.path.join(out, "tee_graded.dxf"), unit="mm")
    base = PatternSet()
    base.style, base.sample_size, base.sizes = ps.style, "M", ["M"]
    base.pieces = [p for p in ps.pieces if p.size == "M"]
    dxfio.write_pattern(base, os.path.join(out, "tee_base_M.dxf"), unit="mm")
    with open(os.path.join(out, "spec.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["BASIC TEE - measurement spec (cm)"])
        w.writerow([])
        w.writerow(["POM", "Description", "Tol +/-"] + SIZES)
        for code, (desc, tol, vals) in SPEC.items():
            w.writerow([code, desc, tol] + [("%g" % v) for v in vals])
    _, fm, _ = body(1)
    _, bm, _ = body(1, True)
    _, sm, _ = sleeve(1)
    ease = cap_minus_armhole()
    pmap = {
        "unit": "cm",
        "frame": "grain",
        "base_size": "M",
        "pattern_tolerance": 0.2,
        "seam_tolerance": 0.1,
        "shrinkage": {"warp": 0, "weft": 0, "method": "multiply"},
        "points": {
            "FRONT": {k: {"vertex": v} for k, v in fm.items()},
            "BACK": {k: {"vertex": v} for k, v in bm.items()},
            "SLEEVE": {k: {"vertex": v} for k, v in sm.items()},
        },
        "poms": {
            "A": {"desc": "1/2 Chest at underarm", "dir": "weft", "terms": [
                {"op": "width", "piece": "FRONT", "at": "UA", "line": "sew"},
                {"op": "width", "piece": "BACK", "at": "UA", "line": "sew"}]},
            "B": {"desc": "Body length from HPS", "dir": "warp", "terms": [
                {"op": "dy", "piece": "FRONT", "from": "SNP", "to": "CF_HEM", "line": "sew"}]},
            "C": {"desc": "Across shoulder", "dir": "weft", "terms": [
                {"op": "dx", "piece": "BACK", "from": "CF_NECK", "to": "SP", "line": "sew", "factor": 2}]},
            "D": {"desc": "Neck width", "dir": "weft", "terms": [
                {"op": "dx", "piece": "FRONT", "from": "CF_NECK", "to": "SNP", "line": "sew", "factor": 2}]},
            "E": {"desc": "Front neck drop", "dir": "warp", "terms": [
                {"op": "dy", "piece": "FRONT", "from": "SNP", "to": "CF_NECK", "line": "sew"}]},
            "F": {"desc": "1/2 Bottom", "dir": "weft", "terms": [
                {"op": "dx", "piece": "FRONT", "from": "CF_HEM", "to": "SIDE_HEM", "line": "sew"},
                {"op": "dx", "piece": "BACK", "from": "CF_HEM", "to": "SIDE_HEM", "line": "sew"}]},
            "G": {"desc": "Armhole curve", "dir": "none", "terms": [
                {"op": "path", "piece": "FRONT", "from": "UA", "to": "SP", "dir": "forward", "line": "sew"},
                {"op": "path", "piece": "BACK", "from": "UA", "to": "SP", "dir": "forward", "line": "sew"}]},
            "H": {"desc": "Sleeve length", "dir": "warp", "terms": [
                {"op": "dy", "piece": "SLEEVE", "from": "CAP_TOP", "to": "HEM_R", "line": "sew"}]},
            "I": {"desc": "1/2 Bicep", "dir": "weft", "terms": [
                {"op": "dx", "piece": "SLEEVE", "from": "UA_L", "to": "UA_R", "line": "sew", "factor": 0.5}]},
            "J": {"desc": "1/2 Sleeve opening", "dir": "weft", "terms": [
                {"op": "dx", "piece": "SLEEVE", "from": "HEM_L", "to": "HEM_R", "line": "sew", "factor": 0.5}]},
        },
        "seams": [
            {"name": "Side seam F/B", "a": {"piece": "FRONT", "from": "UA", "to": "SIDE_HEM", "line": "sew"},
             "b": {"piece": "BACK", "from": "UA", "to": "SIDE_HEM", "line": "sew"}, "ease": 0, "tol": 0.1},
            {"name": "Shoulder F/B", "a": {"piece": "FRONT", "from": "SNP", "to": "SP", "line": "sew"},
             "b": {"piece": "BACK", "from": "SNP", "to": "SP", "line": "sew"}, "ease": 0, "tol": 0.1},
            {"name": "Sleeve cap / armhole", "a": {"piece": "SLEEVE", "from": "UA_R", "to": "UA_L", "via": "CAP_TOP", "line": "sew"},
             "b": {"terms": [{"piece": "FRONT", "from": "UA", "to": "SP", "dir": "forward", "line": "sew"},
                             {"piece": "BACK", "from": "UA", "to": "SP", "dir": "forward", "line": "sew"}]},
             "ease": {s: round(e, 1) for s, e in zip(SIZES, ease)}, "tol": 0.1, "notches": False},
        ],
    }
    with open(os.path.join(out, "pom_map.json"), "w", encoding="utf-8") as f:
        json.dump(pmap, f, ensure_ascii=False, indent=1)
    rules = {
        "name": "BASIC-TEE",
        "unit": "cm",
        "base": "M",
        "sizes": SIZES,
        "frame": "grain",
        "vars": {"AD": [0.5, 0.5, 0.75], "CH": [0.25, 0.25, 0.35]},
        "pieces": {
            "FRONT": {"rules": {
                "CF_HEM": {"dx": 0, "dy": 0},
                "SIDE_HEM": {"dx": "F/2", "dy": 0},
                "UA": {"dx": "A/2", "dy": "B - AD"},
                "SP": {"dx": "C/2", "dy": "B"},
                "SNP": {"dx": "D/2", "dy": "B"},
                "CF_NECK": {"dx": 0, "dy": "B - E"}}},
            "BACK": {"rules": {
                "CF_HEM": {"dx": 0, "dy": 0},
                "SIDE_HEM": {"dx": "F/2", "dy": 0},
                "UA": {"dx": "A/2", "dy": "B - AD"},
                "SP": {"dx": "C/2", "dy": "B"},
                "SNP": {"dx": "D/2", "dy": "B"},
                "CF_NECK": {"dx": 0, "dy": "B"}}},
            "SLEEVE": {"rules": {
                "HEM_L": {"dx": "-J", "dy": 0},
                "HEM_R": {"dx": "J", "dy": 0},
                "UA_R": {"dx": "I", "dy": "H - CH"},
                "CAP_TOP": {"dx": 0, "dy": "H"},
                "UA_L": {"dx": "-I", "dy": "H - CH"}}},
        },
    }
    with open(os.path.join(out, "grade_rules.json"), "w", encoding="utf-8") as f:
        json.dump(rules, f, ensure_ascii=False, indent=1)
    return ps


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(SKILL, "examples", "basic-tee")
    write_all(out)
    print("example written to", out)
