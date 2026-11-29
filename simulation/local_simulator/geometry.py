"""Pure-python 2D geometry helpers for the local simulator.

Coordinate frame: metres, x = east, y = north, heading in radians with
0 rad pointing along +x and increasing counter-clockwise.
"""

from __future__ import annotations

import math
from typing import Iterable, Sequence

Point = tuple[float, float]


def dist(a: Point, b: Point) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def wrap_angle(angle: float) -> float:
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


def angle_diff(a: float, b: float) -> float:
    return wrap_angle(a - b)


def lerp(a: Point, b: Point, t: float) -> Point:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def heading_of(a: Point, b: Point) -> float:
    return math.atan2(b[1] - a[1], b[0] - a[0])


def polyline_cumulative(points: Sequence[Point]) -> list[float]:
    acc = [0.0]
    for i in range(1, len(points)):
        acc.append(acc[-1] + dist(points[i - 1], points[i]))
    return acc


def polyline_length(points: Sequence[Point]) -> float:
    return polyline_cumulative(points)[-1] if len(points) >= 2 else 0.0


def project_point_to_segment(p: Point, a: Point, b: Point) -> tuple[float, float, Point]:
    """Return (distance, t in [0,1], closest point) of p on segment ab."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq == 0.0:
        return dist(p, a), 0.0, a
    t = ((p[0] - ax) * dx + (p[1] - ay) * dy) / seg_len_sq
    t = clamp(t, 0.0, 1.0)
    return dist(p, (ax + dx * t, ay + dy * t)), t, (ax + dx * t, ay + dy * t)


def project_point_to_polyline(p: Point, points: Sequence[Point]) -> dict:
    """Nearest point on a polyline. Returns distance, arc length s, segment index."""
    if len(points) < 2:
        raise ValueError("polyline needs at least two points")
    best = None
    cum = polyline_cumulative(points)
    for i in range(len(points) - 1):
        d, t, cp = project_point_to_segment(p, points[i], points[i + 1])
        if best is None or d < best[0]:
            best = (d, cum[i] + t * (cum[i + 1] - cum[i]), i, cp)
    d, s, idx, cp = best
    return {"distance": d, "s": s, "segment": idx, "point": cp}


def point_at_s(points: Sequence[Point], s: float) -> tuple[Point, float]:
    """Interpolate a point and tangent heading at arc length s."""
    cum = polyline_cumulative(points)
    total = cum[-1]
    s = clamp(s, 0.0, total)
    for i in range(len(points) - 1):
        if s <= cum[i + 1] or i == len(points) - 2:
            seg_len = cum[i + 1] - cum[i]
            t = 0.0 if seg_len == 0 else (s - cum[i]) / seg_len
            t = clamp(t, 0.0, 1.0)
            p = lerp(points[i], points[i + 1], t)
            return p, heading_of(points[i], points[i + 1])
    return points[-1], heading_of(points[-2], points[-1])


def offset_polyline(points: Sequence[Point], offset: float) -> list[Point]:
    """Offset a polyline laterally (positive = left of travel direction)."""
    out: list[Point] = []
    for i, (x, y) in enumerate(points):
        if i == 0:
            h = heading_of(points[0], points[1])
        elif i == len(points) - 1:
            h = heading_of(points[-2], points[-1])
        else:
            h1 = heading_of(points[i - 1], points[i])
            h2 = heading_of(points[i], points[i + 1])
            h = math.atan2(math.sin(h1) + math.sin(h2), math.cos(h1) + math.cos(h2))
        out.append((x - offset * math.sin(h), y + offset * math.cos(h)))
    return out


def obb_corners(center: Point, heading: float, length: float, width: float) -> list[Point]:
    c, s = math.cos(heading), math.sin(heading)
    hl, hw = length / 2.0, width / 2.0
    pts = []
    for lx, ly in ((hl, hw), (hl, -hw), (-hl, -hw), (-hl, hw)):
        pts.append((center[0] + lx * c - ly * s, center[1] + lx * s + ly * c))
    return pts


def _axes(corners: Sequence[Point]) -> Iterable[Point]:
    for i in range(len(corners)):
        a = corners[i]
        b = corners[(i + 1) % len(corners)]
        ex, ey = b[0] - a[0], b[1] - a[1]
        norm = math.hypot(ex, ey)
        if norm > 0:
            yield (-ey / norm, ex / norm)


def obb_overlap(
    a_center: Point,
    a_heading: float,
    a_len: float,
    a_wid: float,
    b_center: Point,
    b_heading: float,
    b_len: float,
    b_wid: float,
) -> bool:
    """Separating Axis Theorem test for two oriented rectangles."""
    a = obb_corners(a_center, a_heading, a_len, a_wid)
    b = obb_corners(b_center, b_heading, b_len, b_wid)
    for axis in list(_axes(a)) + list(_axes(b)):
        ax, ay = axis
        a_proj = [px * ax + py * ay for px, py in a]
        b_proj = [px * ax + py * ay for px, py in b]
        if max(a_proj) < min(b_proj) or max(b_proj) < min(a_proj):
            return False
    return True


def rect_corners(center: Point, heading: float, size: Sequence[float]) -> list[Point]:
    return obb_corners(center, heading, size[0], size[1])


def point_in_polygon(p: Point, polygon: Sequence[Point]) -> bool:
    x, y = p
    inside = False
    n = len(polygon)
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xin = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1
            if x < xin:
                inside = not inside
    return inside


def distance_point_to_rect(p: Point, center: Point, heading: float, size: Sequence[float]) -> float:
    """Euclidean distance from point to rectangle boundary/interior (0 if inside)."""
    c, s = math.cos(-heading), math.sin(-heading)
    dx, dy = p[0] - center[0], p[1] - center[1]
    lx = dx * c - dy * s
    ly = dx * s + dy * c
    hl, hw = size[0] / 2.0, size[1] / 2.0
    ox = max(abs(lx) - hl, 0.0)
    oy = max(abs(ly) - hw, 0.0)
    return math.hypot(ox, oy)
