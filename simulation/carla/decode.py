"""Decode real CARLA measurement buffers and export sensor artifacts without numpy.

CARLA camera measurements are BGRA8 buffers; LiDAR measurements are little-endian
float32 quadruples ``(x, y, z, intensity)``. Nothing here fabricates a frame: every
decoder rejects malformed buffers instead of returning partial data.
"""

from __future__ import annotations

import json
import struct
import zipfile
import zlib
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class MeasurementError(ValueError):
    """Raised when a raw sensor buffer does not match its declared shape."""


def bgra_to_rgb(raw: bytes, width: int, height: int) -> bytes:
    expected = width * height * 4
    if len(raw) != expected:
        raise MeasurementError(f"camera buffer is {len(raw)} bytes, expected {expected}")
    rgb = bytearray(width * height * 3)
    rgb[0::3] = raw[2::4]
    rgb[1::3] = raw[1::4]
    rgb[2::3] = raw[0::4]
    return bytes(rgb)


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def encode_png(width: int, height: int, rgb: bytes, level: int = 6) -> bytes:
    if len(rgb) != width * height * 3:
        raise MeasurementError("RGB buffer does not match the declared resolution")
    scanlines = b"".join(
        b"\x00" + rgb[row * width * 3 : (row + 1) * width * 3] for row in range(height)
    )
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        PNG_SIGNATURE
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(scanlines, level))
        + _png_chunk(b"IEND", b"")
    )


def decode_lidar(raw: bytes) -> list[tuple[float, float, float, float]]:
    if not raw or len(raw) % 16 != 0:
        raise MeasurementError(f"LiDAR buffer is {len(raw)} bytes, not a multiple of 16")
    return [tuple(float(v) for v in point) for point in struct.iter_unpack("<ffff", raw)]


def _npy_header(rows: int) -> bytes:
    header = f"{{'descr': '<f4', 'fortran_order': False, 'shape': ({rows}, 4), }}"
    padding = 64 - ((10 + len(header) + 1) % 64)
    header = header + " " * padding + "\n"
    return b"\x93NUMPY\x01\x00" + struct.pack("<H", len(header)) + header.encode("latin1")


def write_npz(path: Path, points: list[tuple[float, float, float, float]]) -> None:
    payload = _npy_header(len(points)) + b"".join(struct.pack("<ffff", *p) for p in points)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("points.npy", payload)


def write_ply(path: Path, points: list[tuple[float, float, float, float]]) -> None:
    lines = [
        "ply",
        "format ascii 1.0",
        f"element vertex {len(points)}",
        "property float x",
        "property float y",
        "property float z",
        "property float intensity",
        "end_header",
    ]
    lines.extend(f"{x:.4f} {y:.4f} {z:.4f} {intensity:.4f}" for x, y, z, intensity in points)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_points_metadata(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def camera_summary(measurement) -> dict:
    width = int(getattr(measurement, "width", 0))
    height = int(getattr(measurement, "height", 0))
    raw = bytes(getattr(measurement, "raw_data", b"") or b"")
    if width <= 0 or height <= 0:
        raise MeasurementError("camera measurement has no resolution")
    if len(raw) != width * height * 4:
        raise MeasurementError(
            f"camera raw_data is {len(raw)} bytes, expected {width * height * 4}"
        )
    return {
        "frame": int(getattr(measurement, "frame", -1)),
        "timestamp": float(getattr(measurement, "timestamp", 0.0)),
        "width": width,
        "height": height,
        "bytes": len(raw),
    }


def lidar_summary(measurement) -> dict:
    raw = bytes(getattr(measurement, "raw_data", b"") or b"")
    points = decode_lidar(raw)
    horizontal = float(getattr(measurement, "horizontal_angle", 0.0))
    return {
        "frame": int(getattr(measurement, "frame", -1)),
        "timestamp": float(getattr(measurement, "timestamp", 0.0)),
        "points": len(points),
        "bytes": len(raw),
        "horizontal_angle": horizontal,
    }
