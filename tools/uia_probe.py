"""Thử xem UI Automation đọc được gì ở ô đang chọn. Không in nội dung ô.

Chạy: python tools/uia_probe.py [số giây chờ]
Trong lúc chờ, hãy đặt con trỏ vào ô mật khẩu của trang đăng nhập. Không cần đăng nhập.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from app import matching, uia, windows  # noqa: E402


def main():
    wait = float(sys.argv[1]) if len(sys.argv) > 1 else 3
    print(f"Hãy đặt con trỏ vào ô mật khẩu trong {wait:g} giây…")
    time.sleep(wait)
    window = windows.foreground_window()
    if window is None:
        print("Không có cửa sổ nào đang mở.")
        return
    print("Chương trình:", windows.program_name(window.pid))
    reader = uia.Reader()
    for attempt in range(1, 4):  # trình duyệt chỉ bật trợ năng sau lần hỏi đầu, nên hỏi vài lần
        started = time.perf_counter()
        field = reader.focused()
        spent = (time.perf_counter() - started) * 1000
        if field is None:
            print(f"Lần {attempt}: không trả lời, {spent:.0f} ms")
        else:
            print(f"Lần {attempt}: loại {field.control}, ô mật khẩu: {field.is_password}, "
                  f"trong trang: {field.in_page}, tên miền: {matching.site_name(field.url) or '(không đọc được)'}, {spent:.0f} ms")
        time.sleep(0.2)


if __name__ == "__main__":
    main()
