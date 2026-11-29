"""Geometry helpers: polyline projection, interpolation and OBB overlap."""

from __future__ import annotations

import math

import pytest

from simulation.local_simulator.geometry import (
    angle_diff,
    clamp,
    distance_point_to_rect,
    obb_overlap,
    offset_polyline,
    point_at_s,
    point_in_polygon,
    polyline_length,
    project_point_to_polyline,
    project_point_to_segment,
    wrap_angle,
)

LINE = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]


def test_polyline_length_sums_segments():
    assert polyline_length(LINE) == pytest.approx(20.0)
    assert polyline_length([(0.0, 0.0)]) == 0.0


def test_project_point_to_segment_clamps_to_endpoints():
    distance, t, closest = project_point_to_segment((5.0, 3.0), (0.0, 0.0), (10.0, 0.0))
    assert distance == pytest.approx(3.0)
    assert t == pytest.approx(0.5)
    assert closest == (5.0, 0.0)

    distance, t, closest = project_point_to_segment((-4.0, 0.0), (0.0, 0.0), (10.0, 0.0))
    assert distance == pytest.approx(4.0)
    assert t == 0.0
    assert closest == (0.0, 0.0)


def test_project_point_to_polyline_reports_arc_length():
    result = project_point_to_polyline((5.0, 2.0), LINE)
    assert result["distance"] == pytest.approx(2.0)
    assert result["s"] == pytest.approx(5.0)
    assert result["segment"] == 0

    corner = project_point_to_polyline((11.0, 5.0), LINE)
    assert corner["s"] == pytest.approx(15.0)


def test_point_at_s_clamps_and_interpolates_heading():
    point, heading = point_at_s(LINE, 0.0)
    assert point == (0.0, 0.0)
    assert heading == pytest.approx(0.0)

    point, heading = point_at_s(LINE, 15.0)
    assert point[0] == pytest.approx(10.0)
    assert point[1] == pytest.approx(5.0)
    assert heading == pytest.approx(math.pi / 2)

    point, _ = point_at_s(LINE, 999.0)
    assert point == (10.0, 10.0)


def test_offset_polyline_shifts_left_of_travel_direction():
    shifted = offset_polyline([(0.0, 0.0), (10.0, 0.0)], 2.0)
    assert shifted[0] == pytest.approx((0.0, 2.0))
    assert shifted[1] == pytest.approx((10.0, 2.0))


def test_obb_overlap_detects_touching_and_separation():
    assert obb_overlap((0.0, 0.0), 0.0, 4.0, 2.0, (3.0, 0.0), 0.0, 4.0, 2.0)
    assert obb_overlap((0.0, 0.0), 0.0, 4.0, 2.0, (0.0, 0.0), math.pi / 2, 2.0, 4.0)
    assert not obb_overlap((0.0, 0.0), 0.0, 4.0, 2.0, (0.0, 6.0), 0.0, 4.0, 2.0)


def test_distance_point_to_rect_returns_zero_inside():
    assert distance_point_to_rect((0.0, 0.0), (0.0, 0.0), 0.0, (4.0, 2.0)) == pytest.approx(0.0)
    assert distance_point_to_rect((0.0, 3.0), (0.0, 0.0), 0.0, (4.0, 2.0)) == pytest.approx(2.0)


def test_point_in_polygon_and_angle_helpers():
    square = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
    assert point_in_polygon((0.0, 0.0), square)
    assert not point_in_polygon((2.0, 0.0), square)
    assert wrap_angle(3 * math.pi) == pytest.approx(-math.pi)
    assert angle_diff(0.1, 0.0) == pytest.approx(0.1)
    assert clamp(5.0, 0.0, 1.0) == 1.0
