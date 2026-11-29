# BÁO CÁO CUỐI V3.1 — CARLA LIVE VALIDATION

**Dự án:** Universal Autopilot AI
**Nhánh:** `feature/v3.1-carla-live-validation` (xếp chồng trên PR #1, nhánh nền
`feature/v3-carla-integration`)
**Tác giả Git:** HUYTKING `<huytking@users.noreply.github.com>`
**Ngày:** 2026-11-29
**Phạm vi:** simulator-only. Không kết nối xe thật, không gửi lệnh tới cơ cấu lái/throttle/phanh
thật, không CAN/OBD-II/ECU, không có quy trình triển khai đường thật. Kết quả CARLA chỉ là bằng
chứng mô phỏng, không chứng nhận an toàn thế giới thực.

---

## 0. Tóm tắt điều hành

| Mức chấp nhận | Trạng thái | Diễn giải |
| --- | --- | --- |
| LEVEL 1 — Adapter implementation | **COMPLETE (PASS)** | Toàn bộ 10 hạng mục phần mềm đã triển khai và được kiểm chứng bằng unit/fixture/API test. |
| LEVEL 2 — Live CARLA | **BLOCKED** | Máy này là `LEVEL_C_FIXTURE_DEV`: không có CARLA server/client, không có NVIDIA/CUDA, RAM 7.9 GB, GPU Intel HD 5500 ~1 GB, cổng RPC 2000–2002 đóng. Không tải CARLA theo đúng gate. |
| LEVEL 3 — Closed-loop simulation | **BLOCKED** | Phụ thuộc LEVEL 2. Adapter điều khiển và safety bridge đã có kiểm thử fixture; chưa có vòng lặp AI–CARLA thực. |

**Không tuyên bố LEVEL 2 hoặc LEVEL 3.** Không có bài test fixture nào được tính là test CARLA
live. Hai test live mang marker `carla_live` bị **SKIPPED/BLOCKED** với lý do
`BLOCKED: no live CARLA server`.

Bằng chứng chính:

- Gate: `reports/v3_1/environment-report.json` (sinh bởi `scripts/check_carla_environment.py`).
- Smoke: `backend/.venv/Scripts/python scripts/v3_1_carla_smoke.py` → software checks PASS,
  `"live_execution": "BLOCKED"`, exit `0`.
- Backend: 221 passed, 5 skipped; Ruff check/format sạch.
- Frontend: 38 Vitest passed; ESLint sạch; build production thành công.
- Browser E2E: 28 Playwright passed (Edge/msedge), gồm 21 route + điều hướng sidebar.
- Xuất bản: PR **#2** (`https://github.com/shirmtry/universal-autopilot-ai/pull/2`), base
  `feature/v3-carla-integration`, `OPEN`, không merge; remote SHA khớp cục bộ.

---

## 1. 35 hạng mục báo cáo bắt buộc

| # | Hạng mục | Trạng thái | Bằng chứng / kết quả thực tế |
| --- | --- | --- | --- |
| 1 | Project repository | **PASS** | `https://github.com/shirmtry/universal-autopilot-ai` (owner `shirmtry`). |
| 2 | V3.1 branch | **PASS** | `feature/v3.1-carla-live-validation`, tạo từ `333c15999aaa7e7b057f2010c45dce91e7f19f82` (đầu `feature/v3-carla-integration`). |
| 3 | Local commit | **PASS** | 9 commit tính năng + commit báo cáo này; danh sách đầy đủ ở mục 33. |
| 4 | Remote commit | **PASS** | `e8e5709dd17faf4a2846d0fc166cd384fdbc032b` — local `HEAD` và `git ls-remote` khớp tuyệt đối sau push. Commit docs-only cập nhật trạng thái xuất bản nằm sau SHA này (mục 34). |
| 5 | Hardware information | **PASS** | Windows 10.0.19045 x64; Intel Core i7-5600U 2C/4T; 7.9 GB RAM; Intel HD Graphics 5500 (~1 GB, driver 20.19.15.5063); không NVIDIA/CUDA; không Docker; Python 3.12.10; cổng 2000/2001/2002 đóng. |
| 6 | CARLA server version | **BLOCKED** | Không có CARLA server (`not-installed`); không tải/không khởi động vì gate `allowed = false`. |
| 7 | CARLA Python client version | **BLOCKED** | Không cài trong backend venv hay `simulation/carla_env/`; yêu cầu wheel 1.0 trên host LEVEL A/B (xem `simulation/carla_env/README.md`). |
| 8 | OS compatibility | **PASS (phần mềm)** | Windows 10 x64 thuộc nền tảng CARLA 1.0 hỗ trợ, nhưng phần cứng không đạt; kết luận gate `LEVEL_C_FIXTURE_DEV`. |
| 9 | Connection status | **BLOCKED** | Không có handshake client–server thực. API trả 409 `carla_live_unavailable` khi gate đóng; không tuyên bố kết nối thành công. |
| 10 | Loaded map | **BLOCKED** | Không nạp map thực. Mã hỗ trợ map (`CARLA_MAP`, mặc định `Town01`) và fallback `map_load_skipped` cho server chỉ đọc; được kiểm thử fixture. |
| 11 | Spawned vehicle | **BLOCKED** (live) / **PASS** (fixture) | Không spawn thật. Fixture `test_live_session_flow_against_fake_carla` spawn ego `role_name = "hero"` và assert thành công. |
| 12 | Vehicle actor ID | **BLOCKED** (live) / **PASS** (fixture) | Không có actor ID thật. Fixture dùng actor giả do `FakeWorld` cấp; cleanup assert `actors == 1`. |
| 13 | RGB camera configuration | **PASS** (cấu hình) | `sensor.camera.rgb` 640×360, FOV 90°, BGRA→RGB có kiểm tra độ dài buffer; intrinsics `fx/fy/cx/cy` (cx=320, cy=180); decode PNG thật. Gắn live: **BLOCKED**. |
| 14 | RGB frames received | **BLOCKED** (live) / **PASS** (fixture) | Live: 0 frame (không có phiên). Fixture: 3 frame 640×360 được decode và lưu PNG; `camera_frames_saved = 3`. |
| 15 | Actual camera evidence path | **BLOCKED** | Không có PNG camera live nên không có đường dẫn bằng chứng thật. Trên host live, writer ghi `reports/v3_1/runs/<run_id>/camera/*.png`; fixture ghi vào thư mục tạm và được verify. |
| 16 | LiDAR configuration | **PASS** (cấu hình) | `sensor.lidar.ray_cast`; profile LOW: 16 kênh, tầm 30 m, 60.000 điểm/giây, 10 Hz; dữ liệu 4D float32 XYZI. |
| 17 | LiDAR measurements received | **BLOCKED** (live) / **PASS** (fixture) | Live: 0 sweep. Fixture: 3 sweep, `lidar_sweeps_exported = 3`. |
| 18 | Point count statistics | **BLOCKED** (live) / **PASS** (fixture) | Live: không có. Fixture: 4 điểm/sweep, round-trip PLY/NPZ/JSON chính xác; nhãn `CARLA SIMULATED LIDAR MEASUREMENT`. |
| 19 | Synchronization statistics | **BLOCKED** (live) / **PASS** (fixture) | Fixture: `COMPLETE`, frame camera = frame LiDAR = 7; thống kê `matched`, `incomplete`, `late`, `duplicates`, `out_of_order` được kiểm thử. Live: chưa có phiên. |
| 20 | Missing frames | **BLOCKED** (live) / **PASS** (phát hiện) | Fixture: resolve frame 8 trả `missing_sensors = ["camera", "lidar"]`, `incomplete = 1`; không thay thế bằng frame cũ (`stale_substitution = false`). |
| 21 | Late frames | **BLOCKED** (live) / **PASS** (phát hiện) | Fixture: lệch thời gian 0.2 s vượt dung sai → `late = 1`. |
| 22 | Dropped frames | **BLOCKED** (live) / **PASS** (phát hiện) | Fixture: frame trùng bị từ chối (`duplicates = 1`), frame đến ngược thứ tự bị đánh dấu (`out_of_order = 1`). Không có bộ đếm "dropped" riêng ngoài duplicate-rejected. |
| 23 | Vehicle movement result | **BLOCKED** | Không có xe thật/di chuyển thực. Fixture control: throttle 0.3 được áp dụng; phanh khẩn cấp 1.0; từ chối lệnh sau khi phiên STOPPED. |
| 24 | AI control status | **PASS** (adapter) / **BLOCKED** (live) | MODE A = Traffic Manager baseline, không được gọi là autonomy của dự án; MODE B = project AI nhận lệnh có kiểm tra phiên/tác nhân, hạn TTL, giới hạn profile và emergency stop. Chưa nối planner vào vòng lặp live. |
| 25 | Collision events | **BLOCKED** (live) / **PASS** (safety fixture) | Live: 0 (không có phiên). Fixture: sự kiện va chạm → quyết định `STOP`. |
| 26 | Lane invasion events | **BLOCKED** (live) / **PASS** (safety fixture) | Live: 0. Fixture: lane invasion → `PAUSE`. |
| 27 | Safety events | **BLOCKED** (live) / **PASS** (fixture) | 9 kịch bản safety bắt buộc được phủ: route thẳng, va chạm, mất camera, mất LiDAR, frame cũ, sai thứ tự, mất kết nối, timeout controller, emergency stop. Live: chưa thực thi. |
| 28 | Evidence checksum status | **BLOCKED** (live) / **PASS** (fixture) | Fixture `V3_1_EVIDENCE`: manifest SHA-256 hợp lệ, `verify_v3_1_evidence(...)[valid] == True`; bản bị sửa bị từ chối (`test_evidence_detects_tampering`). Không có gói evidence live trên host này. |
| 29 | Backend test results | **PASS** | `221 passed, 5 skipped in 46.99s`; 5 skip gồm 2 `carla_live` (BLOCKED), 2 adapter opt-in, 1 PostgreSQL opt-in. `ruff check .` → All checks passed; `ruff format --check .` → 140 files already formatted. |
| 30 | Frontend test results | **PASS** | Vitest: 8 file, **38 passed** (14.06 s). ESLint sạch. `npm run build`: thành công, `dist/assets/index-z_xy6L98.js` 944.68 kB (chỉ cảnh báo chunk > 500 kB). |
| 31 | E2E test results | **PASS** | Playwright (msedge): **28 passed (1.6 m)**, gồm 21 route V2/V3/V3.1, điều hướng sidebar, scenario/benchmark, live simulator, V3 session và reports. |
| 32 | Live CARLA test results | **SKIPPED / BLOCKED** | `backend/tests/test_carla_live.py`: 2 test bị skip với `BLOCKED: no live CARLA server (requires UAA_CARLA_LIVE=1 and open RPC port)`. Không dùng fixture thay thế. |
| 33 | Git commit history | **PASS** | Xem mục 33 bên dưới (9 commit tính năng, author HUYTKING). |
| 34 | GitHub publication status | **PASS** — `PUBLICATION_VERIFIED` | Branch đã push; PR **#2** mở, target `feature/v3-carla-integration`, trạng thái `OPEN`, `MERGEABLE`, **không merge**. URL: `https://github.com/shirmtry/universal-autopilot-ai/pull/2`. Head xác minh: `e8e5709dd17faf4a2846d0fc166cd384fdbc032b`. |
| 35 | Remaining limitations | **PASS** (đã liệt kê) | Xem mục 35: không có CARLA live, không có AI planner trong vòng lặp live, dữ liệu điểm fixture nhỏ, dashboard không hiển thị pixel camera (chỉ metadata), chưa có benchmark hiệu năng live. |

---

## 2. Ma trận chấp nhận LEVEL 1 / 2 / 3

### LEVEL 1 — ADAPTER IMPLEMENTATION — **COMPLETE**

| Hạng mục | Trạng thái | Bằng chứng |
| --- | --- | --- |
| CARLA version-aware adapter | PASS | `simulation/carla/config.py`, `connection.py`; từ chối trộn 1.0/0.9.x; fixture `test_profiles_and_env_overrides`. |
| Configuration | PASS | `CarlaConfig`, profile LOW/STANDARD/HIGH, YAML phẳng, env override; `test_flat_yaml_config`. |
| Connection lifecycle | PASS (fixture) | `CarlaConnectionManager`, version match, handshake, map load; `test_service_end_to_end_validation_fixture`. |
| Virtual vehicle manager | PASS (fixture) | `CarlaVehicleManager`, blueprint discovery, `role_name=hero`; fixture spawn/cleanup. |
| RGB sensor manager | PASS (fixture) | `sensors.py`, BGRA→RGB, PNG, intrinsics; decode/length tests. |
| LiDAR sensor manager | PASS (fixture) | `sensors.py`, XYZI decode, PLY/NPZ/JSON, nhãn bắt buộc. |
| Synchronization manager | PASS (fixture) | `sync.py`; matched/missing/late/duplicate/out-of-order, không stale substitution. |
| Evidence generation | PASS (fixture) | `evidence.py`; manifest SHA-256, verifier, tamper rejection. |
| Unit tests | PASS | `backend/tests/test_carla_v3_1.py` (24 test), `test_v3_1_api.py` (7 test). |
| Fixture integration tests | PASS | Service end-to-end 3 frame, API flow, dashboard Vitest. |

### LEVEL 2 — LIVE CARLA — **BLOCKED** (0/14)

Không có mục nào đạt: server chưa được khởi động, client/server version chưa đối chiếu thực,
world/map chưa nạp, ego/camera/LiDAR chưa gắn thực, chưa có measurement thực, chưa sync thực,
chưa xác minh di chuyển, chưa lưu evidence live, chưa SHA-256 live, chưa cleanup live.
Lý do: `hardware_gate.level = LEVEL_C_FIXTURE_DEV`, `allowed = false`, không có CARLA 1.0 server,
không GPU phù hợp. Theo mission, không tải CARLA trên host này.

### LEVEL 3 — CLOSED-LOOP SIMULATION — **BLOCKED** (0/7)

| Hạng mục | Trạng thái |
| --- | --- |
| Existing AI planner connected | **NOT_IMPLEMENTED** (chỉ có giao diện MODE B; cần LEVEL 2) |
| Simulation control adapter works | PASS (fixture) / BLOCKED (live) |
| AI-controlled virtual ego moves | **NOT_IMPLEMENTED** (không có vòng lặp live) |
| Route completion measured | **NOT_IMPLEMENTED** (không có chuyến live) |
| Collision and lane events recorded | PASS (safety fixture) / BLOCKED (live) |
| Emergency simulation stop verified | PASS (fixture) / BLOCKED (live) |
| No real vehicle connections | **PASS** — mọi payload mang `simulation_only: true`, `real_vehicle_control: false`; không có import/interface tới xe thật. |

---

## 3. Bằng chứng kỹ thuật

### 3.1 Hardware gate (thực thi)

`reports/v3_1/environment-report.json` (sinh cục bộ, git-ignored):

```json
"hardware_gate": {
  "carla_live_allowed": false,
  "allowed": false,
  "level": "LEVEL_C_FIXTURE_DEV",
  "decision": "BLOCKED: host is insufficient and no compatible server is reachable. Implement the full software integration, run fixture tests, and mark live execution BLOCKED."
}
```

### 3.2 Smoke check (thực thi)

`backend/.venv/Scripts/python scripts/v3_1_carla_smoke.py` → exit `0`:

- `config_profiles` PASS (LOW/STANDARD/HIGH)
- `frame_id_synchronization` PASS (`COMPLETE`)
- `stream_channels` PASS (`session, camera, lidar, telemetry`)
- `scenario_catalogue` PASS (`SCN_01_BASIC_SPAWN` … `SCN_10_CLEANUP`, version `1.0`)
- `api_prefix` PASS (`/api/v3_1/carla`), `api_version` PASS (`3.1.0`)
- `"server_reachable": false`, `"live_flag": false`, `"live_execution": "BLOCKED"`

### 3.3 Fixture evidence (không phải live)

`test_service_end_to_end_validation_fixture` chạy dịch vụ thật với module `carla` giả:

- 3 frame đồng bộ `COMPLETE`
- `camera_frames_saved = 3`, `lidar_sweeps_exported = 3`, `matched = 3`
- `data_source = carla_live` **chỉ bên trong fixture**; đây là nhãn của writer cho dữ liệu
  phiên, không phải tuyên bố đã chạy CARLA thật
- gói `V3_1_EVIDENCE` được verify hợp lệ; bản sửa bị từ chối
- thư mục tạm của pytest, không phải `reports/v3_1/runs/`

`scripts/verify_evidence.py --self-test` → `self-test evidence package verified`, exit `0`
(đường dẫn V3 / V3.1 được dispatch theo `schema`).

### 3.4 Không có bằng chứng live

Trên host này **không tồn tại** `reports/v3_1/runs/<run_id>/` với dữ liệu CARLA thật. Không có
ảnh camera, point cloud hay manifest nào được tạo ra để giả làm live. Điều này là chủ đích và
đúng với mission.

---

## 33. Lịch sử commit cục bộ

```text
69202b7 docs: update readme and testing for v3.1
a342952 docs: document v3.1 carla live validation
de980ed test(carla): cover adapter, api and live validation
e176601 feat(web): add v3.1 carla control and sensor dashboards
080b3d0 feat(api): expose v3.1 carla rest and websocket endpoints
3e4261e feat(evidence): add carla scenarios, signed evidence and validation service
700b704 feat(carla): add session orchestration, scoped control and independent safety bridge
435b403 feat(sensors): add virtual ego, rgb camera and lidar pipeline with frame synchronization
5e3641b feat(carla): add version-aware configuration, server lifecycle and connection management
```

Nền: `333c159 test(v3): wait for channel frames after the session bootstrap message`
(nhánh `feature/v3-carla-integration`, PR #1, chưa merge).

---

## 34. Trạng thái xuất bản GitHub

**PUBLICATION_VERIFIED** (không force-push, không ghi đè `main`, không xóa commit, không merge PR).

| Bước | Kết quả thực tế |
| --- | --- |
| Push nhánh | `feature/v3.1-carla-live-validation` → origin thành công (fast-forward, nhánh mới). |
| Xác minh remote SHA | `git rev-parse HEAD` = `git ls-remote origin refs/heads/feature/v3.1-carla-live-validation` = `e8e5709dd17faf4a2846d0fc166cd384fdbc032b`. |
| PR #1 | Vẫn `OPEN`, chưa merge; đã kiểm tra trước khi mở PR. |
| PR V3.1 | **#2** — `https://github.com/shirmtry/universal-autopilot-ai/pull/2`, base `feature/v3-carla-integration`, head `feature/v3.1-carla-live-validation`, `OPEN`, `MERGEABLE`, không draft, **không tự merge**. |
| Ghi chú xếp chồng | Nội dung PR ghi rõ phụ thuộc PR #1; chỉ retarget sang `main` sau khi PR #1 merge. |

Commit docs-only cuối cùng cập nhật đúng các giá trị trên (không đổi code) và được push ngay sau
đó; SHA của commit đó là head remote mới nhất tại thời điểm bàn giao và không làm thay đổi kết
quả kiểm thử. Mọi thao tác đều dùng credential sẵn có của tài khoản `shirmtry`; không tạo deploy
key mới và không lưu token vào repository.

---

## 35. Hạn chế còn lại

1. **Không có CARLA live** trên host này; LEVEL 2 và LEVEL 3 chỉ có thể chạy trên host
   LEVEL A/B có CARLA 1.0 và GPU phù hợp.
2. **Không có AI planner trong vòng lặp live**: MODE B là adapter nhận lệnh đã kiểm tra,
   chưa nối planner V2/V3 vào CARLA.
3. **Chưa có benchmark hiệu năng live** (FPS, độ trễ cảm biến, bộ nhớ) vì không có render;
   profile LOW/STANDARD/HIGH đã cấu hình nhưng chưa đo thực.
4. **Fixture LiDAR rất nhỏ** (4 điểm/sweep) — đủ kiểm tra decode/export/sync, không đại diện
   cho mật độ point cloud thực.
5. **Dashboard camera không hiển thị pixel**: chỉ metadata/intrinsics; ảnh PNG nằm trong
   evidence server-side. Đây là lựa chọn trung thực để tránh ảnh giả.
6. **Safety bridge mới được kiểm thử fixture**, chưa có sự kiện va chạm/lane thật từ CARLA.
7. **Không có chứng nhận an toàn**: mọi kết quả là bằng chứng mô phỏng.

---

*Báo cáo này tuân thủ ranh giới simulation-only. Mọi trạng thái PASS đều kèm bằng chứng thực
thi; SKIPPED/BLOCKED không được tính là PASS.*