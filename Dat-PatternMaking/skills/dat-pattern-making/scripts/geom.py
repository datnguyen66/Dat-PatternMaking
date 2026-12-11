"""Plane geometry for pattern pieces. Pure standard library.

All coordinates are tuples (x, y) in millimetres. A boundary is a list of points,
closed implicitly (the last point joins the first).
"""
import math

EPS = 1e-9


def dist(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def rotate(p, ang, origin=(0.0, 0.0)):
    c, s = math.cos(ang), math.sin(ang)
    x, y = p[0] - origin[0], p[1] - origin[1]
    return (origin[0] + x * c - y * s, origin[1] + x * s + y * c)


def polyline_length(pts, closed=False):
    n = len(pts)
    if n < 2:
        return 0.0
    tot = sum(dist(pts[i], pts[i + 1]) for i in range(n - 1))
    if closed:
        tot += dist(pts[-1], pts[0])
    return tot


def cumulative(pts, closed=True):
    """Arc length at each vertex; for closed, one extra entry = perimeter."""
    out = [0.0]
    for i in range(1, len(pts)):
        out.append(out[-1] + dist(pts[i - 1], pts[i]))
    if closed:
        out.append(out[-1] + dist(pts[-1], pts[0]))
    return out


def point_at(pts, s, closed=True):
    """Point at arc length s along the polyline (wraps when closed)."""
    cum = cumulative(pts, closed)
    total = cum[-1]
    if closed and total > 0:
        s = s % total
    s = max(0.0, min(s, total))
    n = len(pts)
    segs = n if closed else n - 1
    for i in range(segs):
        if cum[i + 1] >= s - EPS:
            l = cum[i + 1] - cum[i]
            t = 0.0 if l < EPS else (s - cum[i]) / l
            return lerp(pts[i], pts[(i + 1) % n], t)
    return pts[-1]


def project(pts, p, closed=True):
    """Closest point on polyline to p. Returns (s, point, distance, segment index)."""
    best = None
    cum = cumulative(pts, closed)
    n = len(pts)
    segs = n if closed else n - 1
    for i in range(segs):
        a, b = pts[i], pts[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 < EPS else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2))
        q = (a[0] + dx * t, a[1] + dy * t)
        d = dist(p, q)
        if best is None or d < best[2] - 1e-12:
            best = (cum[i] + t * math.sqrt(l2), q, d, i)
    return best


def path_between(pts, s0, s1, direction="forward"):
    """Points of the closed polyline from arc length s0 to s1.

    direction 'forward' follows vertex order, 'backward' the reverse.
    Returns (length, list of points from s0 to s1).
    """
    if direction == "backward":
        rl, rp = path_between(pts, s1, s0, "forward")
        return rl, list(reversed(rp))
    cum = cumulative(pts, True)
    total = cum[-1]
    s0 %= total
    s1 %= total
    length = (s1 - s0) % total
    inner = []
    for v in range(len(pts)):
        u = (cum[v] - s0) % total
        if EPS < u < length - EPS:
            inner.append((u, pts[v]))
    inner.sort()
    return length, [point_at(pts, s0)] + [p for _, p in inner] + [point_at(pts, s1)]


def signed_area(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a / 2.0


def area(pts):
    return abs(signed_area(pts))


def centroid(pts):
    a = signed_area(pts)
    if abs(a) < EPS:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return (sum(xs) / len(xs), sum(ys) / len(ys))
    cx = cy = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        f = x1 * y2 - x2 * y1
        cx += (x1 + x2) * f
        cy += (y1 + y2) * f
    return (cx / (6 * a), cy / (6 * a))


def bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def contains(pts, p):
    """Point in polygon (ray casting)."""
    x, y = p
    inside = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y):
            xc = xi + (y - yi) * (xj - xi) / (yj - yi)
            if x < xc:
                inside = not inside
        j = i
    return inside


def seg_intersect(p1, p2, p3, p4):
    """Proper intersection point of segments p1p2 and p3p4, or None."""
    d = (p2[0] - p1[0]) * (p4[1] - p3[1]) - (p2[1] - p1[1]) * (p4[0] - p3[0])
    if abs(d) < EPS:
        return None
    t = ((p3[0] - p1[0]) * (p4[1] - p3[1]) - (p3[1] - p1[1]) * (p4[0] - p3[0])) / d
    u = ((p3[0] - p1[0]) * (p2[1] - p1[1]) - (p3[1] - p1[1]) * (p2[0] - p1[0])) / d
    if -EPS <= t <= 1 + EPS and -EPS <= u <= 1 + EPS:
        return (p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1]))
    return None


def self_intersections(pts, limit=20):
    """Crossings between non-adjacent edges of a closed polygon."""
    n = len(pts)
    out = []
    if n < 4:
        return out
    for i in range(n):
        a1, a2 = pts[i], pts[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            b1, b2 = pts[j], pts[(j + 1) % n]
            q = seg_intersect(a1, a2, b1, b2)
            if q is not None:
                # ignore touching at shared vertices from duplicate points
                if min(dist(q, a1), dist(q, a2), dist(q, b1), dist(q, b2)) < 1e-6 and (
                        dist(a2, b1) < 1e-6 or dist(a1, b2) < 1e-6):
                    continue
                out.append((i, j, q))
                if len(out) >= limit:
                    return out
    return out


def horizontal_spans(pts, y):
    """x intervals where the horizontal line at y is inside the polygon."""
    xs = []
    n = len(pts)
    for i in range(n):
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
    xs.sort()
    return [(xs[k], xs[k + 1]) for k in range(0, len(xs) - 1, 2)]


def vertical_spans(pts, x):
    sw = [(p[1], p[0]) for p in pts]
    return horizontal_spans(sw, x)


def angle_at(pts, i):
    """Interior turning angle in degrees at vertex i of a closed polygon (180 = straight)."""
    n = len(pts)
    a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
    v1 = (a[0] - b[0], a[1] - b[1])
    v2 = (c[0] - b[0], c[1] - b[1])
    l1, l2 = math.hypot(*v1), math.hypot(*v2)
    if l1 < EPS or l2 < EPS:
        return 180.0
    cosv = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)))
    return math.degrees(math.acos(cosv))


def dedupe(pts, tol=1e-4, closed=True):
    out = []
    for p in pts:
        if not out or dist(out[-1], p) > tol:
            out.append(p)
    if closed and len(out) > 1 and dist(out[0], out[-1]) <= tol:
        out.pop()
    return out


def offset_polygon(pts, d):
    """Offset a simple closed polygon. d > 0 moves inward, d < 0 outward.

    d is one number, or a list with one value per edge (edge i runs from pts[i] to pts[i+1]),
    so a fold edge can have 0 while the other edges have their seam allowance. Miter joins,
    bevelled beyond 4 times the offset. Good enough to derive a sew line from a cut line or the reverse.
    """
    n = len(pts)
    if n < 3:
        return list(pts)
    ds = list(d) if isinstance(d, (list, tuple)) else [d] * n
    dmax = max(abs(v) for v in ds) or 1.0
    orient = 1.0 if signed_area(pts) > 0 else -1.0  # ccw positive
    lines = []
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        l = math.hypot(dx, dy)
        if l < EPS:
            lines.append(None)
            continue
        nx, ny = -dy / l * orient, dx / l * orient
        lines.append(((a[0] + nx * ds[i], a[1] + ny * ds[i]), (b[0] + nx * ds[i], b[1] + ny * ds[i])))
    out = []
    for i in range(n):
        k = i - 1
        while k > i - n and lines[k] is None:
            k -= 1
        l0 = lines[k]
        l1 = lines[i]
        if l0 is None or l1 is None:
            continue
        p1, p2 = l0
        p3, p4 = l1
        den = (p2[0] - p1[0]) * (p4[1] - p3[1]) - (p2[1] - p1[1]) * (p4[0] - p3[0])
        if abs(den) < 1e-9:
            out.append(p3)
            continue
        t = ((p3[0] - p1[0]) * (p4[1] - p3[1]) - (p3[1] - p1[1]) * (p4[0] - p3[0])) / den
        q = (p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1]))
        if dist(q, pts[i]) > 4 * dmax:  # miter limit: bevel
            out.append(p2)
            out.append(p3)
        else:
            out.append(q)
    return out


def bspline_points(ctrl, degree, knots, samples=64):
    """Evaluate a B-spline (non-rational) with de Boor's algorithm."""
    n = len(ctrl)
    if n == 0:
        return []
    if not knots or len(knots) != n + degree + 1:
        # clamped uniform
        inner = max(0, n - degree - 1)
        knots = [0.0] * (degree + 1) + [i / (inner + 1) for i in range(1, inner + 1)] + [1.0] * (degree + 1)
    t0, t1 = knots[degree], knots[n]
    out = []
    for k in range(samples + 1):
        t = t0 + (t1 - t0) * k / samples
        # find span
        s = degree
        while s < n - 1 and t >= knots[s + 1]:
            s += 1
        d = [ctrl[j] for j in range(s - degree, s + 1)]
        for r in range(1, degree + 1):
            for j in range(degree, r - 1, -1):
                i = j + s - degree
                den = knots[i + degree - r + 1] - knots[i]
                a = 0.0 if abs(den) < EPS else (t - knots[i]) / den
                d[j] = ((1 - a) * d[j - 1][0] + a * d[j][0], (1 - a) * d[j - 1][1] + a * d[j][1])
        out.append(d[degree])
    return out


def arc_points(center, r, a0_deg, a1_deg, step_deg=1.0):
    a0, a1 = a0_deg, a1_deg
    while a1 <= a0:
        a1 += 360.0
    n = max(2, int(math.ceil((a1 - a0) / step_deg)))
    return [(center[0] + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
             center[1] + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


def bulge_points(p0, p1, bulge, step_deg=1.0):
    """Points of a polyline arc segment defined by a DXF bulge (excluding p0, including p1)."""
    if abs(bulge) < 1e-9:
        return [p1]
    theta = 4 * math.atan(bulge)
    c = dist(p0, p1)
    if c < EPS:
        return [p1]
    r = c / (2 * math.sin(abs(theta) / 2))
    mid = lerp(p0, p1, 0.5)
    h = r * math.cos(theta / 2)
    ux, uy = (p1[0] - p0[0]) / c, (p1[1] - p0[1]) / c
    sgn = 1 if bulge > 0 else -1
    cx, cy = mid[0] - uy * h * sgn, mid[1] + ux * h * sgn
    a0 = math.atan2(p0[1] - cy, p0[0] - cx)
    n = max(2, int(math.ceil(math.degrees(abs(theta)) / step_deg)))
    out = []
    for k in range(1, n + 1):
        a = a0 + theta * k / n
        out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    out[-1] = p1
    return out


def hausdorff(a, b):
    """Symmetric max distance between two closed polylines (vertex sampled)."""
    da = max(project(b, p)[2] for p in a)
    db = max(project(a, p)[2] for p in b)
    return max(da, db)


def inward_direction(pts, k=None, s=None):
    """Unit vector pointing inside the closed polygon: angle bisector at vertex k, or edge normal at arc length s."""
    n = len(pts)
    orient = 1.0 if signed_area(pts) > 0 else -1.0

    def lnorm(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        l = math.hypot(dx, dy)
        if l < EPS:
            return None
        return (-dy / l * orient, dx / l * orient)

    if k is not None:
        j = k - 1
        while j > k - n and dist(pts[j % n], pts[k]) < EPS:
            j -= 1
        m = (k + 1) % n
        while m != k and dist(pts[m], pts[k]) < EPS:
            m = (m + 1) % n
        n1 = lnorm(pts[j % n], pts[k])
        n2 = lnorm(pts[k], pts[m])
        if n1 is None or n2 is None:
            return n1 or n2 or (0.0, 0.0)
        bx, by = n1[0] + n2[0], n1[1] + n2[1]
        l = math.hypot(bx, by)
        if l < 1e-6:
            return n1
        return (bx / l, by / l)
    cum = cumulative(pts, True)
    s %= cum[-1]
    for i in range(n):
        if cum[i + 1] >= s:
            return lnorm(pts[i], pts[(i + 1) % n]) or (0.0, 0.0)
    return (0.0, 0.0)


def ray_hit(origin, direction, poly, max_dist=None):
    """First crossing of the ray origin + t*direction (t > 0) with the closed polyline. Returns (t, point) or None."""
    best = None
    n = len(poly)
    ox, oy = origin
    dx, dy = direction
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ex, ey = b[0] - a[0], b[1] - a[1]
        den = dx * ey - dy * ex
        if abs(den) < 1e-12:
            continue
        t = ((a[0] - ox) * ey - (a[1] - oy) * ex) / den
        u = ((a[0] - ox) * dy - (a[1] - oy) * dx) / den
        if t > 1e-9 and -1e-9 <= u <= 1 + 1e-9:
            if best is None or t < best[0]:
                best = (t, (ox + dx * t, oy + dy * t))
    if best and max_dist is not None and best[0] > max_dist:
        return None
    return best


def _edge_dirs(pts, k):
    n = len(pts)
    j = (k - 1) % n
    while j != k and dist(pts[j], pts[k]) < 1e-6:
        j = (j - 1) % n
    m = (k + 1) % n
    while m != k and dist(pts[m], pts[k]) < 1e-6:
        m = (m + 1) % n
    a = math.atan2(pts[k][1] - pts[j][1], pts[k][0] - pts[j][0])
    b = math.atan2(pts[m][1] - pts[k][1], pts[m][0] - pts[k][0])
    return a, b


def _adiff(a, b):
    d = abs(a - b) % (2 * math.pi)
    return min(d, 2 * math.pi - d)


def corresponding_point(cut, sew, k=None, s=None, max_dist=60.0):
    """Point of the sew line that corresponds to vertex k (or arc length s) of the cut line.

    A seam allowance offset keeps the direction of every edge, whatever the allowance of each edge
    (0 on a fold, 1 cm on a side, 3 cm at a hem). So the sew vertex matching cut vertex k is the
    nearest one whose incoming and outgoing edges are parallel to those of k. For a point on an edge,
    the inward normal is followed. Falls back to the nearest point.
    """
    if k is not None:
        a, b = _edge_dirs(cut, k)
        best = None
        for j in range(len(sew)):
            dj = dist(cut[k], sew[j])
            if dj > max_dist:
                continue
            a2, b2 = _edge_dirs(sew, j)
            err = _adiff(a, a2) + _adiff(b, b2)
            if err > math.radians(12):
                continue
            score = dj + err * 20.0
            if best is None or score < best[0]:
                best = (score, sew[j])
        if best:
            return best[1]
        origin = cut[k]
    else:
        origin = point_at(cut, s)
    d = inward_direction(cut, k, s)
    hit = ray_hit(origin, d, sew, max_dist) if d != (0.0, 0.0) else None
    if hit:
        return hit[1]
    return project(sew, origin)[1]


def catmull_rom(pts, samples=8, closed=False):
    """Smooth curve through the given points (centripetal Catmull-Rom), for splines given by fit points."""
    if len(pts) < 3:
        return list(pts)
    P = list(pts)
    if closed:
        P = [P[-1]] + P + [P[0], P[1]]
    else:
        P = [(2 * P[0][0] - P[1][0], 2 * P[0][1] - P[1][1])] + P + [(2 * P[-1][0] - P[-2][0], 2 * P[-1][1] - P[-2][1])]
    out = [P[1]]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        t0 = 0.0
        t1 = t0 + max(dist(p0, p1), 1e-9) ** 0.5
        t2 = t1 + max(dist(p1, p2), 1e-9) ** 0.5
        t3 = t2 + max(dist(p2, p3), 1e-9) ** 0.5
        for k in range(1, samples + 1):
            t = t1 + (t2 - t1) * k / samples

            def L(a, b, ta, tb):
                if abs(tb - ta) < 1e-12:
                    return a
                return ((tb - t) / (tb - ta) * a[0] + (t - ta) / (tb - ta) * b[0], (tb - t) / (tb - ta) * a[1] + (t - ta) / (tb - ta) * b[1])
            a1 = L(p0, p1, t0, t1)
            a2 = L(p1, p2, t1, t2)
            a3 = L(p2, p3, t2, t3)
            b1 = L(a1, a2, t0, t2)
            b2 = L(a2, a3, t1, t3)
            out.append(L(b1, b2, t1, t2))
    return out
