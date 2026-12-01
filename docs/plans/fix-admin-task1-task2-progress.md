# FIX-ADMIN — Task 1, Task 2 và Task 3

> Cập nhật: 2026-12-01. Nhánh làm việc: `fix/ADMIN`. Tài liệu này ghi lại phần đã triển khai và phần còn phụ thuộc vào nhánh `hardening-r2` của Long. Mã nguồn hiện tại là căn cứ cho trạng thái chức năng; mô tả bàn giao của Long chưa phải contract đã tích hợp.

## Trạng thái Git và phạm vi

| Task | Trạng thái | Git |
| --- | --- | --- |
| Task 1 — Quarantine Management UI | Hoàn thành, đã kiểm tra và commit | `06932e6a16281f772c3191db6a1268dd9b0914bf` — `feat(admin): add quarantine management UI` |
| Task 2 — Audit UI Enhancement | Hoàn thành phần độc lập với Long, đã kiểm tra; chưa commit tại thời điểm viết | Thay đổi trong `AdminConsole.tsx`, `admin-dashboard.css`; file mới `admin-audit.spec.ts` |
| Task 3 — Gateway Monitoring UI | Hoàn thành phần độc lập với Long, đã kiểm tra; chưa commit | Thay đổi trong `Gateway.tsx`, CSS riêng của Gateway; file mới `admin-gateway.spec.ts` |

Task 1 gồm đúng năm file trong commit. Task 2 không sửa backend, audit writer, schema, authentication, MFA, gateway policy, QR hoặc các test cũ. Trước khi sửa tiếp, chạy `git status -sb` để xem trạng thái thực tế vì có thể thay đổi sau thời điểm viết.

## Task 1 — Quarantine Management UI

### Contract backend đã đối chiếu

- `GET /api/agent/quarantine` tại `backend/app/routes_quarantine.py` trả `{ items: [...] }`, chỉ lấy tối đa 100 nguồn có `released_at IS NULL`, mới nhất trước. Quyền bắt buộc: `support:write`.
- Mỗi item lấy từ `quarantined_sources`: `source_id`, `owner_id`, `reason`, `rule_id`, `created_at` là chuỗi; trong response danh sách đang cách ly, `released_at` là `null`. Kiểu TypeScript nằm ở `frontend/src/components/admin/Quarantine.tsx`.
- `POST /api/agent/quarantine/{source_id}/release` nhận `{ reason: string }`, độ dài 5–300 ký tự. Backend ghi thời điểm release và sự kiện `SOURCE_RELEASED` vào audit. Frontend không thay đổi logic này.
- `backend/tests/test_quarantine.py` xác nhận tài khoản customer không được release và support được liệt kê/release. Frontend chỉ ẩn tab theo quyền; backend vẫn là ranh giới phân quyền thực sự.

### Những gì đã triển khai

| Bước | File và vị trí | Hành vi |
| --- | --- | --- |
| 1.1 Contract | `frontend/src/components/admin/Quarantine.tsx` — `QuarantinedSource`, `QuarantineResponse` | Kiểu dữ liệu trùng các field đã xác minh. |
| 1.2 Danh sách | Cùng file — `Quarantine` | `useResource` gọi `/agent/quarantine`; hiển thị ID nguồn, owner, lý do, rule, thời gian theo `Asia/Ho_Chi_Minh`; có loading, empty, lỗi và retry. Nội dung nguồn được React render như text. |
| 1.3 Release | Cùng file — `submit` và form của từng nguồn | Kiểm tra lý do sau khi `trim`, xác nhận bằng dialog, URL dùng `encodeURIComponent(sourceId)`, gửi `{reason}` qua `send`, chống gửi trùng qua `useOperation`, báo lỗi/thành công và tải lại danh sách. Hủy form hoặc hủy dialog không gọi POST. |
| 1.4 Điều hướng | `frontend/src/components/admin/AdminConsole.tsx` — `AdminConsole`; `frontend/src/components/admin/Dashboard.tsx` — `AdminView` | Chỉ có `support:write` mới thấy tab và mount component. Tám tab cũ và Overview mặc định được giữ. |
| 1.5 Giao diện/test | `frontend/src/styles/admin-dashboard.css`; `frontend/tests/e2e/admin-quarantine.spec.ts` | Form có kích thước phù hợp; ba E2E test kiểm tra quyền hiển thị, các trạng thái danh sách, validation, cancel/confirm, refresh, lỗi POST và điều hướng cũ. |

### Lưu ý khi sửa Task 1

- Dùng endpoint hiện có; đừng thêm dữ liệu nguồn hoặc field không có trong response.
- Giữ kiểm tra quyền cả ở UI lẫn backend. `support:write` cũng có ở tài khoản admin hiện tại.
- E2E dùng response Quarantine được mock để kiểm tra trình bày; test backend xác minh hành vi quyền thực tế.
- Nếu Long thay đổi schema/response Quarantine, đối chiếu lại `QuarantinedSource` và test trước khi chỉnh UI.

## Task 2 — Audit UI Enhancement

### Contract backend hiện tại

`GET /api/admin/audit` tại `backend/app/routes_admin.py` yêu cầu `admin:audit:read`. Tham số chỉ gồm `offset` (mặc định 0, không âm) và `limit` (mặc định 50, 1–100). Response gồm `items`, `total`, `offset`, `limit`. Dữ liệu được sắp theo `created_at DESC, rowid DESC`; `total` là số hàng trong `banking_audit`.

Theo `backend/app/ledger.py`, mỗi hàng có các field không null `id`, `owner_id`, `action`, `resource_id`, `reason_code`, `created_at`; `before_balance_vnd` và `after_balance_vnd` có thể null. `owner_id` là tên cột hiện có, **không đủ căn cứ để luôn gọi là actor**. `reason_code` không xác định outcome. API hiện tại không hỗ trợ lọc theo actor, action, thời gian hoặc resource.

### Những gì đã triển khai

| Bước | File và vị trí | Hành vi |
| --- | --- | --- |
| 2.1 Xác minh | Đọc `routes_admin.py`, `ledger.py`, `posting.py`, test Admin/audit và `useResource`/`Pagination` | Ghi nhận contract và quyền nêu trên; không sửa backend. |
| 2.2 Trình bày | `frontend/src/components/admin/AdminConsole.tsx` — `Audit`; `frontend/src/styles/admin-dashboard.css` — `.audit-table` | Bảng có nhãn Time, Action, Owner ID, Resource ID, Reason code. Thời gian dùng `bankTime` sẵn có. Có vùng cuộn ngang trên màn hình hẹp; mọi giá trị render như text. Không có cột IP/outcome/actor giả. |
| 2.3 Tương tác | `Audit` trong `AdminConsole.tsx` | Dùng `Loading` để hiện lỗi và retry; thông báo trang rỗng; dùng `Pagination` chung với `offset`, `limit`, `total` do server trả. Chỉ hiển thị dữ liệu khi response khớp offset đang chọn, không busy và không error. `useResource` bỏ qua response đến muộn sau khi path/component thay đổi. |
| 2.4 Chuẩn bị tích hợp | Tài liệu này | Ghi rõ các field/bộ lọc còn chờ contract của Long; không tạo placeholder hoặc backend mới. |
| 2.5 Test | `frontend/tests/e2e/admin-audit.spec.ts` | Bốn test kiểm tra field đã xác minh, render an toàn, loading/error/retry/empty, pagination server và response đến muộn. |

### Việc hoãn đến khi có mã của Long

Chưa làm: source IP, audit outcome, actor đã xác minh, lọc server theo actor/action/khoảng thời gian/resource. Sau khi nhánh/tag Long được publish và tích hợp, kiểm tra endpoint cùng test thực tế trước. Nếu API cung cấp field mới, cập nhật kiểu item và cột trong `Audit`. Nếu có bộ lọc server, thêm control trong `Audit`, đưa tham số vào query, đặt offset về 0 khi đổi filter và kiểm tra `total`/pagination. Không lọc cục bộ trên 50 hàng đang hiển thị. Không tự sửa audit store, writer hoặc schema như một phần UI task.

## Kiểm tra đã chạy

| Lệnh | Kết quả |
| --- | --- |
| `frontend: .\\node_modules\\.bin\\tsc.cmd -b` | Đạt ở Task 1 và Task 2. |
| `frontend: npm.cmd run build` | Đạt ở Task 1 và Task 2; Vite báo cảnh báo chunk >500 kB. |
| `frontend: .\\node_modules\\.bin\\playwright.cmd test tests/e2e/admin-quarantine.spec.ts` | Task 1: 3/3 đạt sau khi cài Chromium runtime cho Playwright. |
| `frontend: .\\node_modules\\.bin\\playwright.cmd test tests/e2e/admin-dashboard.spec.ts` | Task 1: 3/3 đạt. |
| `frontend: .\\node_modules\\.bin\\playwright.cmd test tests/e2e/admin-audit.spec.ts` | Task 2: 4/4 đạt; Audit response được mock cho kiểm tra UI. |
| `frontend: .\\node_modules\\.bin\\playwright.cmd test tests/e2e/admin-dashboard.spec.ts tests/e2e/admin-quarantine.spec.ts` | Task 2 regression: 6/6 đạt. |
| `backend: .\\.venv\\Scripts\\python.exe -m pytest -q --tb=short tests/test_quarantine.py tests/test_support_rbac.py tests/test_admin_dashboard.py` | Task 1: 24/24 đạt. |
| `backend: .\\.venv\\Scripts\\python.exe -m pytest -q --tb=short tests/test_ADM_02.py tests/test_audit_credit_timezone.py tests/test_admin_dashboard.py tests/test_support_rbac.py tests/test_quarantine.py` | Task 2: 28/28 đạt. |
| `git diff --check` | Đạt trước khi ghi tài liệu này. |

Backend tests là bằng chứng về quyền và hành vi API đang có; Playwright tests dùng mock Audit/Quarantine response để kiểm tra giao diện. Build không thay thế kiểm thử runtime.

## Cách kiểm tra thủ công

1. Đăng nhập admin, mở `/admin`. Tab **Quarantine** phải xuất hiện; tab **Audit** và Overview vẫn hoạt động.
2. Ở Quarantine, xem danh sách đang cách ly. Nhập lý do dưới 5 ký tự để kiểm validation; hủy form hoặc hủy dialog để chắc chắn không release. Xác nhận release với lý do hợp lệ; nguồn phải biến mất khỏi danh sách và backend ghi audit.
3. Đăng nhập auditor; tab Quarantine phải vắng mặt. Gọi API release trực tiếp với customer phải bị từ chối theo test backend.
4. Ở Audit, xem nhãn cột, thời gian, dữ liệu và Previous/Next khi có nhiều hơn 50 bản ghi. Kiểm tra trạng thái rỗng và nút retry khi API lỗi.

## Điểm cần theo dõi

- Long mô tả audit tập trung có IP, outcome và nguồn sự kiện rộng hơn; các thay đổi đó chưa phải contract trên nhánh này tại thời điểm viết. Phần `Audit` trong `AdminConsole.tsx` là nơi có khả năng cần sửa khi tích hợp.
- `AdminConsole.tsx` là file chung của Task 1 và Task 2. Khi xử lý conflict, giữ tab Quarantine theo quyền và phần Audit mới; đối chiếu lại các API thực tế trước khi quyết định UI cuối.
- Task 2 và Task 3 hiện chưa commit. Tài liệu này cũng chưa tự stage/commit. Task 4 — Admin Login Alerts chưa bắt đầu.

## Task 3 — Gateway Monitoring UI

### Contract và mã nguồn đã kiểm tra

- `backend/app/routes_admin.py`: `agent_gateway_status`, `agent_gateway_log`, `agent_gateway_log_csv` và `switch_agent_gateway`.
- `backend/app/agent_gateway.py`: `state`, `session`, `entries`, `metrics`, `csv_text`; đối chiếu với `backend/tests/test_agent_gateway.py`.
- `GET /api/admin/agent-gateway` trả `gateway` (`on`/`off`), `session` có thể null, `lab`, `metrics` và `log_file`. Mỗi bucket metrics có `runs`, `calls`, `allow`, `deny`, `error`, `deny_reasons`.
- `GET /api/admin/agent-gateway/log` trả `items`, `total`, `offset`, `limit`. Filter hợp lệ: `gateway=on|off`, `decision=ALLOW|DENY|ERROR`. UI yêu cầu 50 hàng/trang.
- Mỗi hàng log có thời gian, gateway, profile, owner, role (có thể null từ phép LEFT JOIN), run ID, chat/tool request ID có thể null, ordinal, tool, decision, reason và latency. `reason` không được đổi nhãn thành rule ID.
- Endpoint đọc và CSV cần `admin:audit:read`; PUT switch cần `settings:write`. CSV giữ nguyên phạm vi hiện có: lọc gateway, không áp dụng decision filter của bảng.

### Những gì đã triển khai

| Bước | File / thành phần | Thay đổi |
| --- | --- | --- |
| 3.1 Xác minh | Các backend file và test nêu trên; `Gateway.tsx` | Xác minh contract hiện tại; không dùng contract chưa tích hợp của Long. |
| 3.2 Status/metrics | `Gateway.tsx` — `Status`, `Gateway` | Không mặc định hiển thị ON khi chưa có response. Phân biệt loading/unavailable/error; giữ metrics bằng 0 là dữ liệu hợp lệ. Giữ switch, danh sách user và thời hạn phiên đo. |
| 3.3 Decision log | `Gateway.tsx` — `Entry`, bảng log; CSS `.gateway-decision-table` | Giữ badge ALLOW/DENY/ERROR, reason, tool và request IDs; dùng `bankTime`; hiển thị dấu gạch cho giá trị nullable; render text an toàn và hỗ trợ cuộn ngang. |
| 3.4 Tương tác | `Gateway` | Dùng `Pagination` chung với total/offset/limit từ server. Giữ reset offset khi đổi filter, polling 5 giây khi trang visible, refresh và CSV. Ẩn trang cũ khi đang tải/lỗi; tiếp tục dùng cơ chế bỏ response cũ của `useResource`. |
| 3.5 Tích hợp | Chưa có contract mới | Hoãn scanner health và chỉ báo bảo mật chưa được API hiện tại cung cấp. |
| 3.6 Test | `frontend/tests/e2e/admin-gateway.spec.ts` | Ba test mới cho status/metrics, render an toàn, lỗi/retry/empty, filters/pagination, refresh, CSV và switch mock. |

Đã bỏ hiển thị `log_file` ở frontend. Backend vẫn trả field này; thay đổi UI không khắc phục việc lộ đường dẫn trong response API. Các utility được tái sử dụng: `useResource`, `Loading`, `Feedback`, `useOperation`, `send`, `download`, `Pagination`, `bankTime`.

### Kết quả kiểm tra Task 3

Chạy lệnh frontend từ `frontend/`, backend từ `backend/`.

| Lệnh | Kết quả |
| --- | --- |
| `.\node_modules\.bin\tsc.cmd -b` | Đạt. |
| `npm.cmd run build` | Đạt; vẫn có cảnh báo chunk >500 kB. |
| `.\node_modules\.bin\playwright.cmd test tests/e2e/admin-gateway.spec.ts` | 3/3 đạt. Lần đầu một test lỗi locator `Decision` khớp hai phần tử; đã sửa exact match trong test mới rồi chạy lại. |
| `.\node_modules\.bin\playwright.cmd test tests/e2e/admin-dashboard.spec.ts tests/e2e/admin-quarantine.spec.ts tests/e2e/admin-audit.spec.ts` | 10/10 đạt; xác nhận regression của Task 1 và Task 2. |
| `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_agent_gateway.py tests/test_admin_dashboard.py tests/test_support_rbac.py` | 32/32 đạt. Có cảnh báo key ngắn trong test và quyền ghi pytest cache. |
| `.\node_modules\.bin\playwright.cmd test tests/e2e/admin-gateway.spec.ts -g "filters, pagination"` | 1/1 đạt sau chỉnh sửa cuối về hiển thị user của phiên đo; build cũng đã chạy lại. |
| `git diff --check` | Đạt trước cập nhật tài liệu. |

Gateway E2E mock response và PUT switch; không toggle một môi trường gateway dùng chung. Backend tests dùng fixture riêng để kiểm tra API và quyền thực tế. Bộ E2E mới không phải bằng chứng rằng scanner health hoặc anomaly logging của Long đã hoạt động.

### Phần còn hoãn và cách sửa sau tích hợp

- Chưa có scanner health trong status response: kiểm tra field/endpoint thật trước khi bổ sung `Status` và phần trạng thái của `Gateway`.
- `SOURCE_GUARD_DEGRADED` chưa được xác minh trong Gateway response hiện tại.
- `ANOMALOUS_SEQUENCE` có trong logic termination của run tại `backend/app/agent/quarantine.py`, nhưng chưa có contract chỉ báo tương ứng trong Gateway log API. Không suy ra sự kiện log chỉ từ tên trong mã backend.
- `rule_id` tồn tại ở một số logic security nội bộ, nhưng không có trong SELECT của Gateway log hiện tại. Chỉ mở rộng `Entry` khi API thực sự trả field đó.
- Sau tích hợp Long: kiểm tra status/log JSON, quyền đọc, pagination, CSV, phiên switch và các response degraded/anomaly thực tế; chạy lại Gateway cùng các regression Admin.

### Diff và kiểm tra thủ công

Task 3 chỉ sửa `Gateway.tsx` (22 dòng thêm, 17 dòng xóa), thêm bốn dòng CSS riêng Gateway và tạo `admin-gateway.spec.ts` (106 dòng). Sáu dòng CSS Audit có sẵn thuộc Task 2; không tính vào Task 3. Các thay đổi Task 1/Task 2 và tài liệu trước đó được giữ nguyên.

Đăng nhập Admin, mở `/admin` → **Gateway**. Kiểm tra status, metrics, timestamp và request IDs; đổi Gateway/Decision filter, Previous/Next, Refresh và CSV. Kiểm tra không có đường dẫn log nội bộ trên UI. Chỉ thử switch trong môi trường demo/lab được phép; kiểm tra tên user, thời hạn phiên và trạng thái sau switch. Không suy ra scanner health từ trạng thái ON hoặc số lượng decisions.
