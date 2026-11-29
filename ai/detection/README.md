# Detection extension point

`backend/app/perception/cv_interface.py` documents the detector contract. A detector receives
a simulated sensor frame and returns detections with `x`, `y`, `kind`, `speed`, `heading`,
`length`, `width` and `distance`.

The optional YOLO slot is registered as `unavailable` because no weights or runtime are
installed. Do not claim detection accuracy without an evaluation protocol and evidence.
