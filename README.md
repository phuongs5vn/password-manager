# Password Manager

Trình quản lý mật khẩu offline cho một người dùng trên Windows, viết bằng Python, PySide6 và SQLite. App không gửi gì qua mạng. Ngoại lệ duy nhất là mở trình duyệt khi bạn bấm "Mở website".

## App làm được gì

- Lưu tài khoản kèm địa chỉ web, ghi chú, danh mục, dấu yêu thích, và có thùng rác.
- Sinh mật khẩu ngẫu nhiên từ 8 đến 128 ký tự.
- Tự điền username và mật khẩu vào cửa sổ khác, bằng nút trong app hoặc phím tắt (mặc định Ctrl+Shift+A).
- Chép mật khẩu mà không để lại trong lịch sử clipboard của Windows (Win+V), và tự xóa sau 20 giây.
- Khóa ngay bằng một nút, hoặc tự khóa sau 3 phút không thao tác. Mở lại nhanh bằng mã PIN.
- Sao lưu mã hóa, xuất và nhập JSON.
- Chuyển kho từ bản `v1.0` mà không sửa file cũ.

## Cài và chạy

Cần Windows và Python 3.10 trở lên.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Kho nằm ở `%LOCALAPPDATA%\PasswordManager\vault.db`.

Chạy test và đóng gói thành một file exe (kết quả ở `dist\main.exe`):

```powershell
pip install -r requirements-dev.txt
pytest
pyinstaller main.spec
```

## Tự điền hoạt động thế nào

1. Chọn tài khoản trong bảng, bấm "Tự điền" hoặc phím tắt.
2. Trong lúc app đếm ngược (1, 2 hoặc 3 giây), đặt con trỏ vào ô username của trang cần đăng nhập.
3. App gõ username, phím Tab, rồi mật khẩu. App không tự bấm Enter.

Trước mỗi phím, app kiểm tra kho còn mở và cửa sổ đích vẫn ở trước. Trước mỗi ký tự của mật khẩu, app kiểm tra thêm tiêu đề cửa sổ không đổi, để phát hiện việc chuyển tab. Sai một điều là dừng hẳn.

## Chuyển từ bản v1.0

Nếu chưa có kho mới, app tìm `vault.db` cạnh file chạy và trong thư mục hiện tại rồi mời chuyển. Bạn cũng có thể chọn file bằng tay. App chỉ đọc file cũ, ghi sang file mới, đọc lại và so từng trường trước khi báo xong.

File cũ chứa sẵn khóa giải mã, nên ai có file đó cũng đọc được mật khẩu. Sau khi xem lại kho mới và tạo bản sao lưu mã hóa, hãy xóa file cũ trong Cài đặt, mục Dữ liệu.

## Mã hóa

```text
Mật khẩu chính ──Argon2id, salt──► khóa mở ──AES-256-GCM──► khóa dữ liệu (ngẫu nhiên)
                                                                  │
                                                             AES-256-GCM
                                                                  ▼
                                             từng tài khoản và cài đặt trong vault.db
```

- Mỗi kho có một khóa dữ liệu ngẫu nhiên 32 byte. Mật khẩu chính chỉ dùng để mở khóa này, nên đổi mật khẩu chính không cần mã hóa lại cả kho.
- Argon2id dùng 64 MiB bộ nhớ, 3 vòng, 4 luồng.
- Mọi trường của tài khoản đều được mã hóa, gồm cả tên, username và địa chỉ web. Mỗi bản ghi gắn với kho, loại và mã số của nó, nên sửa hay tráo bản ghi sẽ bị phát hiện.
- App không lưu mật khẩu chính, kể cả mã băm.
- Mã PIN chỉ mở lại được kho khi app còn đang chạy. Sai 5 lần, hoặc mở lại app, thì phải dùng mật khẩu chính.
- Bản sao lưu `.pmbackup` có mật khẩu riêng và được mã hóa theo cùng cách.

Phần mã hóa dùng thư viện [cryptography](https://cryptography.io). App chưa được kiểm tra bảo mật độc lập.

## Giới hạn cần biết

- **Quên mật khẩu chính là mất toàn bộ dữ liệu.** Không có cách khôi phục nào.
- Người có file kho vẫn thấy được số bản ghi, loại và dung lượng của chúng, cùng lựa chọn màu nền.
- App không phát hiện được việc ai đó xóa bớt bản ghi trong file kho, hoặc thay cả file bằng một bản cũ của chính kho đó.
- Đổi mật khẩu chính không bảo vệ các bản sao cũ của file kho. Ai có bản sao cũ và biết mật khẩu cũ thì vẫn mở được bản đó.
- Python không bảo đảm xóa sạch khóa và mật khẩu khỏi RAM sau khi khóa.
- Khi app đang khóa và có đặt PIN, người đọc được RAM của app có thể dò ra PIN. Hãy thoát hẳn app khi rời máy lâu.
- App không chống được phần mềm độc hại đang chạy trên máy, ví dụ phần mềm ghi phím.
- Khi tự điền, giữa lúc kiểm tra và lúc gõ một phím vẫn có khoảng hở rất ngắn.
- App chạy quyền thường không gõ được vào cửa sổ chạy quyền quản trị.
- Khi chép mật khẩu, app gắn dấu hiệu để Windows không lưu vào lịch sử và không đồng bộ lên đám mây. Phần mềm quản lý clipboard của hãng khác có thể không tôn trọng dấu hiệu này.
- File JSON xuất ra không được mã hóa. Hãy xóa nó ngay khi dùng xong.
- Xóa file không bảo đảm dữ liệu biến mất khỏi ổ SSD. Nếu file kho `v1.0` từng bị người khác chép, hãy đổi các mật khẩu quan trọng.

## Cấu trúc code

```text
main.py            khởi động app
app/crypto.py      sinh khóa, mã hóa, giải mã
app/vault.py       đọc ghi kho
app/session.py     mở, khóa, mã PIN, tự khóa
app/legacy.py      đọc kho v1.0 và chuyển đổi
app/backup.py      sao lưu, xuất, nhập
app/generator.py   sinh mật khẩu
app/autofill.py    tự điền, phím tắt, clipboard
app/ui/            cửa sổ và hộp thoại
tests/             test, chỉ dùng kho giả trong thư mục tạm
```
