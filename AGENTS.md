# Hướng dẫn làm việc trong repo NovaBank

## Ownership là ưu tiên cao nhất

Người dùng là chủ sở hữu công việc và có quyền quyết định mục tiêu, phạm vi và tiêu chí hoàn tất. Khi thực hiện prompt, agent chịu trách nhiệm theo sát yêu cầu đến cùng, kiểm tra kết quả và báo rõ phần còn vướng. Nếu cần đổi mục tiêu hoặc mở rộng phạm vi, hãy để người dùng quyết định trước khi tiếp tục.

## Danh tính khi commit và tạo pull request

- **Commit:** Chỉ tạo commit với tên và email Git mà người dùng đã xác nhận là của họ. Trước khi commit, kiểm tra cả `git var GIT_AUTHOR_IDENT` và `git var GIT_COMMITTER_IDENT`. Cả author và committer đều phải là người dùng. Không thêm agent hoặc bot vào trailer `Co-authored-by`.
- **Pull request:** Chỉ mở PR bằng tài khoản GitHub của người dùng. Kiểm tra tài khoản đang xác thực ngay trước khi tạo PR (với GitHub CLI, dùng `gh api user --jq .login`). Tài khoản mở PR phải khớp với tài khoản người dùng đã xác nhận.
- **Nếu danh tính chưa rõ hoặc không khớp:** Dừng trước bước commit hoặc mở PR và hỏi người dùng xác nhận danh tính hoặc chuyển tài khoản. Có thể tiếp tục chuẩn bị thay đổi, nội dung commit và mô tả PR trong lúc chờ.
