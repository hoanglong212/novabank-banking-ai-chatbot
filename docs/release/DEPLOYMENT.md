# Chạy Agent, chia sẻ bản demo và khôi phục dữ liệu

## Chạy trên máy cá nhân

[README chính](../../README.md) hướng dẫn khởi động bằng Docker, đọc mật khẩu và mã MFA trong terminal riêng, kiểm tra scanner và reset volume. Quy trình HTTPS dưới đây dùng cấu hình riêng cho máy chủ.

## Chia sẻ qua HTTPS

Trên máy chủ Linux của nhóm, cần Docker Engine với lệnh `docker compose`, tên miền và IPv4 có thể truy cập. Trỏ bản ghi DNS A về máy chủ và mở cổng TCP 80/443 cho Caddy. Compose cũng mở UDP 443 cho HTTP/3. Caddy dùng địa chỉ kết nối trực tiếp để giới hạn reviewer. Nếu đặt sau proxy khác, áp dụng giới hạn truy cập ở proxy nhận kết nối từ trình duyệt.

Từ thư mục repo, sao chép [.env.hosted.example](../../.env.hosted.example) và điền file riêng trên máy chủ:

```sh
umask 077
cp -n .env.hosted.example .env.hosted
```

| Biến bắt buộc | Giá trị cần điền |
| --- | --- |
| `DEMO_DOMAIN` | Tên miền đã trỏ DNS, ví dụ `review.example.com`. Điền tên miền, bỏ phần giao thức và đường dẫn. |
| `ACME_EMAIL` | Email vận hành nhận thông báo chứng chỉ. |
| `DEMO_ALLOWED_NETWORKS` | IPv4 hoặc CIDR thực của reviewer hay VPN, cách nhau bằng dấu cách, đặt trong dấu ngoặc kép. |
| `JWT_SECRET` | Giá trị riêng tạo bằng `openssl rand -hex 32`. Giữ nguyên giữa các lần khởi động. |
| `NOVABANK_OLLAMA_TOKEN` | Token ngẫu nhiên riêng cho gateway suy luận. |
| `BACKUP_KEY_FILE` | Đường dẫn tuyệt đối tới file key Fernet riêng trên máy chủ. |

Ví dụ tạo key Fernet trên máy chủ dùng Docker rootful. Lệnh tạo file mới và báo lỗi nếu đường dẫn đã có key:

```sh
umask 077
mkdir -p .local/secrets
(set -C; openssl rand -base64 32 | tr '+/' '-_' > .local/secrets/backup.key) &&
  sudo chown 10001:10001 .local/secrets/backup.key &&
  sudo chmod 0400 .local/secrets/backup.key
```

Điền đường dẫn tuyệt đối của file này vào `BACKUP_KEY_FILE`. Cách đặt quyền trên cấp quyền đọc cho UID 10001 của container backup. Giữ `.env.hosted` và key ngoài Git.

Lần đầu tạo một DB dùng chung mới, chuẩn bị volume trên máy chủ:

```sh
docker volume create novabank-demo_bank-data
```

Nếu đã chạy hosted, dùng lại volume đang giữ `/data` thay vì tạo DB mới. Nếu volume có tên khác, đặt `NOVABANK_SHARED_DATA_VOLUME` trong `.env.hosted` thành tên đó. Compose yêu cầu volume tồn tại trước khi chạy Bank. Xem [thiết kế và quy trình dùng chung DB](SHARED_DATABASE.md).

```sh
docker compose -f compose.hosted.yaml --env-file .env.hosted config --quiet
docker compose -f compose.hosted.yaml --env-file .env.hosted up -d --build
```

Từ mạng được phép, mở `https://<DEMO_DOMAIN>/api/ready` và đợi trạng thái `ready`. Sau đó đăng nhập tài khoản demo trên URL HTTPS, nhờ người vận hành đọc mã riêng bằng dev-outbox.py trong container bank rồi hỏi số dư trong Assistant. Chia sẻ URL khi luồng này đã chạy qua Caddy. Nếu nhận 403 ngay khi mở trang, xác nhận IPv4 kết nối nằm trong `DEMO_ALLOWED_NETWORKS`. Xem log bằng `docker compose -f compose.hosted.yaml --env-file .env.hosted logs proxy bank agent models`.

Nếu đang dùng cấu hình Basic Auth cũ, chuyển `DEMO_USER` và `DEMO_PASSWORD_HASH` sang `DEMO_ALLOWED_NETWORKS` vì phiên NovaBank dùng header `Authorization`. Nếu subnet Caddy trùng mạng hiện có, đặt cả `NOVABANK_PROXY_SUBNET` và `NOVABANK_PROXY_IP` trong `.env.hosted`. Chế độ review dùng dữ liệu giả và giữ gateway bật. Backup tạo snapshot mã hóa mỗi 24 giờ.

## Prompt Guard cho nguồn ngoài

Bản Docker cá nhân dùng tùy chọn HF_TOKEN trong [README chính](../../README.md#prompt-guard-2). Trên máy chủ HTTPS, đặt PROMPT_GUARD_MODEL_DIR trong .env.hosted trỏ tới snapshot đã được cấp phép rồi chạy:

```sh
docker compose --env-file .env.hosted -f compose.hosted.yaml -f compose.prompt-guard.yaml up -d --build
```

Dùng đúng các cờ Compose của stack đang chạy rồi nối `exec bank python -c "from app.agent.promptguard import initialize; print(initialize())"`. Kết quả mong đợi là `available: True`.

## Backup và restore

```powershell
.\backend\.venv\Scripts\python.exe scripts/backup.py keygen --key-file .local/private-backup.key
.\backend\.venv\Scripts\python.exe scripts/backup.py backup --db .local/my-demo.sqlite3 --out .local/backups --key-file .local/private-backup.key
.\backend\.venv\Scripts\python.exe scripts/backup.py restore --archive <archive.backup> --db .local/restored-new.sqlite3 --key-file .local/private-backup.key
.\backend\.venv\Scripts\python.exe scripts/reconcile.py --db .local/restored-new.sqlite3
```

Restore từ chối ghi đè DB/key đang có. Archive chứa consistent SQLite snapshot, per-DB MFA key nếu có và SHA256 manifest. JWT_SECRET hoặc MFA_ENCRYPTION_KEY external phải được giữ riêng. Không chạy bank trỏ DB đang phục hồi.

## Kiểm tra

Dùng [hướng dẫn kiểm tra stack cá nhân](../../README.md#verify-the-demo) cho demo Sprint 3. Với máy chủ HTTPS, kiểm tra readiness, đăng nhập bằng MFA và gửi một tin nhắn trong Assistant qua URL của máy chủ.
