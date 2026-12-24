# Password Manager

Trình quản lý mật khẩu offline cho Windows, có bản đồ cho biết mất SIM hay mất Gmail thì mất theo những tài khoản nào.

> **In English.** An offline, single-user password manager for Windows, built with Python, PySide6 and SQLite. Every record is encrypted with AES-256-GCM under a random data key, which is itself wrapped by a key derived from the master password with Argon2id. Its distinctive feature is an account dependency map: pick a SIM card, phone or email you might lose, and it shows which accounts you would be locked out of and how to prevent that. It also fills login forms by reading the focused field through Windows UI Automation, checks for reused and weak passwords locally, and makes no network requests. Covered by more than 500 automated tests. It has not been independently audited.

![Màn hình chính: danh sách tài khoản và việc nên làm trong tuần](docs/anh/kho.png)

Mọi ảnh ở đây chụp từ kho mẫu với dữ liệu giả.

## Bản đồ tài khoản

"Nếu mất SIM hay Gmail thì mình mất theo những gì?" Bạn khai mỗi tài khoản đăng nhập, nhận mã 2FA và khôi phục bằng gì. Sau đó chọn thứ bị mất, app tính ra từng tài khoản sẽ ra sao.

![Bản đồ tài khoản khi mất SIM chính: bốn tài khoản mất hẳn, bốn tài khoản yếu đi](docs/anh/ban-do.png)

| Kết quả | Nghĩa là |
| :- | :- |
| Mất hẳn | Không còn đường nào để vào |
| Phải khôi phục | Không đăng nhập được, nhưng vẫn lấy lại được |
| Yếu đi | Vẫn vào được, nhưng mất bớt một đường |
| Không sao | Không bị ảnh hưởng |
| Chưa đủ thông tin | Theo những gì đã khai thì chưa có đường nào để vào, nên app không đoán |

Mỗi tài khoản gặp rủi ro có kèm một lời khuyên, ví dụ lưu mã dự phòng hoặc đặt mật khẩu riêng. App tính lan dần từ những thứ còn giữ được, nên hai email chỉ khôi phục được qua nhau không bị tính nhầm là an toàn. Kết quả chỉ đúng theo những gì bạn đã khai.

## Các tính năng khác

### Tự điền thông minh

Đặt con trỏ vào ô đăng nhập rồi bấm phím tắt (mặc định Ctrl+Shift+A). App tìm tài khoản khớp với trang đang mở và điền ngay. Nếu có nhiều tài khoản khớp hoặc chưa chắc, app hỏi bạn.

<img src="docs/anh/chon-tai-khoan.png" width="400" alt="Bảng chọn khi có hai tài khoản cùng khớp với github.com">

- **So địa chỉ thật của trang.** Đã lưu `facebook.com` thì `facebook.com.dangnhap.example` không khớp. App dừng lại, cho xem cả hai địa chỉ rồi hỏi.
- **Tìm đúng ô mật khẩu.** App hỏi Windows xem ô đang chọn có phải ô mật khẩu không, nên vượt được liên kết "Quên mật khẩu?" nằm giữa hai ô, và điền được trang hỏi username và mật khẩu ở hai bước.
- **Không gõ nhầm chỗ.** Khi nhận ra con trỏ đang ở thanh địa chỉ hay ô tìm kiếm của trình duyệt, app không gõ gì. Đổi cửa sổ, đổi trang hoặc khóa app giữa chừng thì app dừng.
- **Kịch bản riêng** cho từng tài khoản, ví dụ `{USERNAME}{ENTER}{WAIT_PASSWORD}{PASSWORD}`.

App không bao giờ tự bấm nút đăng nhập, trừ khi bạn đặt `{ENTER}` trong kịch bản. Các trang mẫu trong `tests/pages/` đã được thử trên Chrome và Edge. Firefox chưa được thử.

### Sức khỏe mật khẩu và việc của tuần

App tìm mật khẩu dùng chung và mật khẩu dễ đoán ngay trên máy, không gửi đi đâu. Mỗi tuần, màn hình chính gợi ý đúng một việc, chọn theo mức rủi ro và số tài khoản phụ thuộc, kèm lý do.

![Trang Sức khỏe ở nền sáng](docs/anh/suc-khoe.png)

### Nhật ký kỷ niệm

Mỗi tài khoản có thể có ngày lập và các mục nhật ký kèm ảnh. Ảnh được thu nhỏ, bỏ vị trí GPS và mã hóa như mật khẩu.

<img src="docs/anh/nhat-ky.png" width="360" alt="Một mục nhật ký có ảnh">

### Những thứ còn lại

- Sinh mật khẩu ngẫu nhiên từ 8 đến 128 ký tự.
- Chép mật khẩu mà không để lại trong lịch sử clipboard của Windows (Win+V), và tự xóa sau 20 giây.
- Khóa ngay bằng một nút, hoặc tự khóa sau 3 phút không thao tác. Mở lại nhanh bằng mã PIN.
- Sao lưu mã hóa gồm cả nhật ký và ảnh. Xuất và nhập JSON, chỉ có phần chữ.
- Danh mục, yêu thích, thùng rác, nền tối và nền sáng.

![Màn hình khóa ở nền sáng](docs/anh/man-khoa.png)

## Cài và chạy

Cần Windows và Python 3.10 trở lên.

```powershell
git clone https://github.com/phuongs5vn/password-manager.git
cd password-manager
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

Kho nằm ở `%LOCALAPPDATA%\PasswordManager\vault.db`.

Muốn xem thử với dữ liệu giả thì tạo kho mẫu. Script in ra cách mở app với kho đó và mật khẩu của nó:

```powershell
.venv\Scripts\python.exe tools\demo_vault.py kho-mau
```

Đóng gói thành một file, kết quả ở `dist\main.exe`:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m PyInstaller main.spec
```

### Nâng cấp từ bản cũ

- **Từ `v1.1`:** mở app và nhập mật khẩu chính như thường. App cất một bản sao của file kho bên cạnh rồi mới đổi định dạng. Bản sao lưu và file JSON của `v1.1` vẫn nhập được. Kho đã nâng cấp không mở được bằng `v1.1`.
- **Từ `v1.0`:** nếu chưa có kho mới, app tìm `vault.db` cạnh file chạy và trong thư mục hiện tại rồi mời chuyển. App chỉ đọc file cũ, ghi sang file mới, đọc lại và so từng trường. File cũ chứa sẵn khóa giải mã, nên hãy xóa nó trong Cài đặt, mục Dữ liệu, sau khi đã xem kho mới và sao lưu.

## Thiết kế bảo mật

```text
Mật khẩu chính ──Argon2id, salt──► khóa mở ──AES-256-GCM──► khóa dữ liệu (ngẫu nhiên)
                                                                  │
                                                             AES-256-GCM
                                                                  ▼
                                   từng tài khoản, điểm tựa, mục nhật ký, ảnh và cài đặt
```

- Mỗi kho có một khóa dữ liệu ngẫu nhiên 32 byte. Mật khẩu chính chỉ dùng để mở khóa này, nên đổi mật khẩu chính không cần mã hóa lại cả kho.
- Argon2id dùng 64 MiB bộ nhớ, 3 vòng, 4 luồng, để mỗi lần thử mật khẩu đều tốn kém.
- Mọi trường đều được mã hóa, gồm cả tên, username và địa chỉ web. Mỗi bản ghi gắn với kho, loại và mã số của nó, nên sửa hay tráo bản ghi sẽ bị phát hiện.
- App không lưu mật khẩu chính, kể cả mã băm.
- Mã PIN chỉ mở lại được kho khi app còn đang chạy. Sai 5 lần, hoặc mở lại app, thì phải dùng mật khẩu chính.
- Bản sao lưu `.pmbackup` có mật khẩu riêng và cũng dùng Argon2id với AES-256-GCM.
- App không gửi gì qua mạng. Ngoại lệ duy nhất là mở trình duyệt khi bạn bấm "Mở website".

Phần mã hóa dùng thư viện [cryptography](https://cryptography.io). **App chưa được kiểm tra bảo mật độc lập.**

### Chống được gì

| Tình huống | Kết quả |
| :- | :- |
| Mất máy hoặc lộ file kho khi app đã tắt | Không đọc được nội dung nếu mật khẩu chính đủ mạnh |
| Ai đó sửa hoặc tráo bản ghi trong file kho | Bị phát hiện, các bản ghi còn lại vẫn mở được |
| Trang giả mạo dùng tên miền gần giống | App dừng và hỏi lại, nếu đọc được địa chỉ trang |
| Rời máy mà quên khóa | Tự khóa sau 3 phút không thao tác, trừ khi bạn tắt tính năng này |

### Không chống được gì

- **Quên mật khẩu chính là mất toàn bộ dữ liệu.** Không có cách khôi phục nào.
- Phần mềm độc hại đang chạy trên máy, ví dụ phần mềm ghi phím hoặc đọc bộ nhớ. Python cũng không bảo đảm xóa sạch khóa và mật khẩu khỏi RAM sau khi khóa.
- Khi app đang khóa và có đặt PIN, người đọc được RAM của app có thể dò ra PIN. Hãy thoát hẳn app khi rời máy lâu.
- Người có file kho vẫn thấy được số bản ghi, loại và dung lượng của chúng, cùng lựa chọn màu nền.
- App không phát hiện được việc ai đó xóa bớt bản ghi trong file kho, hoặc thay cả file bằng một bản cũ của chính kho đó.
- Đổi mật khẩu chính không bảo vệ các bản sao cũ của file kho. Ai có bản sao cũ và biết mật khẩu cũ thì vẫn mở được bản đó.
- Khi tự điền, giữa lúc kiểm tra và lúc gõ một phím vẫn có khoảng hở rất ngắn. App chạy quyền thường cũng không gõ được vào cửa sổ chạy quyền quản trị.
- Phần mềm quản lý clipboard của hãng khác có thể bỏ qua dấu hiệu "không lưu lịch sử" mà app gắn khi chép mật khẩu.
- File JSON xuất ra không được mã hóa. Ảnh gốc bạn thêm vào nhật ký vẫn nằm ở chỗ cũ, không mã hóa.
- Xóa file không bảo đảm dữ liệu biến mất khỏi ổ SSD. Nếu file kho `v1.0` từng bị người khác chép, hãy đổi các mật khẩu quan trọng.

## Cấu trúc code

```text
main.py              khởi động app
app/crypto.py        sinh khóa, mã hóa, giải mã
app/vault.py         đọc ghi kho, nơi duy nhất có SQL của kho mới
app/session.py       mở, khóa, mã PIN, tự khóa
app/legacy.py        đọc kho v1.0 và chuyển đổi
app/backup.py        sao lưu, xuất, nhập
app/links.py         thuật toán của bản đồ tài khoản
app/health.py        mật khẩu trùng và mật khẩu yếu
app/weekly.py        chọn việc của tuần
app/matching.py      so tài khoản với cửa sổ và trang đang mở
app/sequence.py      kịch bản tự điền
app/typist.py        gõ phím, kiểm tra an toàn trước từng phím
app/uia.py           đọc loại ô đang chọn qua UI Automation
app/windows.py       gọi thẳng Windows: cửa sổ và phím
app/autofill.py      luồng tự điền, phím tắt, clipboard
app/generator.py     sinh mật khẩu
app/ui/              cửa sổ, hộp thoại và giao diện
tests/               test, chỉ dùng kho giả trong thư mục tạm
tools/               tạo kho mẫu và thử UI Automation
```

Phần tính toán (`links`, `health`, `weekly`, `matching`, `sequence`) không biết gì về giao diện hay file kho, nên test được bằng các bảng ca ngắn.

```powershell
.venv\Scripts\python.exe -m pytest
```

Test không chạm vào bàn phím, clipboard hay kho thật. Kho mẫu do chính bản `v1.1` tạo ra nằm trong `tests/data/`, để chắc rằng bản mới mở được kho cũ mà không mất gì.

## Từ v1.0 đến v2.0

- **`v1.0`** là bản đầu tiên, tự viết, gói trong một file `main.py` 954 dòng. App đã có tự điền, phím tắt, mã PIN và thùng rác. Điểm yếu lớn nhất là khóa giải mã nằm ngay trong file kho, nên có file là đọc được mật khẩu. Tên và username cũng chưa được mã hóa.
- **`v1.1`** tách code thành nhiều file, thêm test và làm lại phần mã hóa: khóa sinh từ mật khẩu chính, mọi trường đều được mã hóa. Tự điền biết dừng khi cửa sổ đích thay đổi.
- **`v2.0`** xoay sang câu hỏi rộng hơn việc cất mật khẩu: các tài khoản dựa vào nhau thế nào, và nên sửa gì trước. Bản này cũng có giao diện mới, tự điền thông minh và nhật ký.

Bản gốc vẫn còn ở [tag `v1.0`](https://github.com/phuongs5vn/password-manager/tree/v1.0).

## Giấy phép của phần đi kèm

Phông chữ Playfair Display, Be Vietnam Pro và JetBrains Mono dùng giấy phép SIL Open Font License, bản đầy đủ nằm trong `assets/fonts/`.
