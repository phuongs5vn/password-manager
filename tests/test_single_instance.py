"""Chạy app thật trong tiến trình riêng, không hiện cửa sổ, với kho giả trong thư mục tạm."""
import subprocess
import sys
from pathlib import Path

import pytest

from app import paths

ROOT = Path(__file__).resolve().parent.parent
APP = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from PySide6.QtCore import QTimer
from app import paths
paths.app_dir = Path.cwd  # không bao giờ nhìn vào thư mục dự án để tìm kho cũ
from app.ui import dialogs
import main

dialogs.warn = dialogs.info = lambda parent, title, text: print("BAO", title, text, flush=True)
start = main.AppController.start

def started(self):
    start(self)
    print("DANG CHAY", flush=True)
    QTimer.singleShot(int(sys.argv[2]), main.QApplication.quit)

main.AppController.start = started
sys.exit(main.main())
"""


@pytest.fixture
def launch(tmp_path):
    running = []

    def start(quit_after=20_000):
        process = subprocess.Popen([sys.executable, "-X", "utf8", "-c", APP, str(ROOT), str(quit_after)],
                                   cwd=tmp_path, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding="utf-8")
        running.append(process)
        return process, process.stdout.readline()

    yield start
    for process in running:
        process.kill()
        process.communicate()


def test_second_copy_refuses_and_a_killed_copy_does_not_block(launch):
    first, line = launch()
    assert line.startswith("DANG CHAY")

    second, line = launch()
    assert line.startswith("BAO") and "đang chạy" in line
    assert second.wait(timeout=10) != 0
    assert first.poll() is None  # app đầu không bị ảnh hưởng

    first.kill()  # tắt đột ngột, không kịp dọn dẹp gì
    first.wait(timeout=10)
    _, line = launch()
    assert line.startswith("DANG CHAY")


def test_normal_exit_leaves_no_lock_file(launch):
    process, line = launch(quit_after=50)
    assert line.startswith("DANG CHAY") and process.wait(timeout=10) == 0
    assert list(paths.data_dir().iterdir()) == []


def test_lock_file_left_behind_with_a_reused_process_id(tmp_path, qapp):
    """Windows có thể cấp lại đúng số tiến trình cũ cho một app đang sống. Không ai giữ file thì vẫn mở được."""
    from app.session import hold_vault
    vault = tmp_path / "vault.db"
    held = hold_vault(vault)
    assert held is not None and hold_vault(vault) is None
    lock_file = next(tmp_path.glob("*.lock"))
    content = lock_file.read_bytes()
    held.unlock()
    lock_file.write_bytes(content)  # ghi số của chính tiến trình đang sống này
    again = hold_vault(vault)
    assert again is not None
    again.unlock()


def test_two_vaults_can_be_open_at_the_same_time(tmp_path, qapp):
    from app.session import hold_vault
    locks = [hold_vault(tmp_path / name / "vault.db") for name in ("a", "b")]
    assert None not in locks
    for lock in locks:
        lock.unlock()
