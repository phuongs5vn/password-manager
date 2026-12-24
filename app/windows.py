"""Cửa sổ và bàn phím của Windows."""
import ctypes
import os
from ctypes import wintypes
from dataclasses import dataclass

import keyboard

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
# Enter, Shift, Ctrl, Alt, Windows trái và phải. Có Enter vì người dùng vừa bấm nó ở bảng chọn.
HELD_KEYS = (0x0D, 0x10, 0x11, 0x12, 0x5B, 0x5C)
KEYS = {"tab": (0x09,), "enter": (0x0D,), "ctrl+a": (0x11, 0x41)}
KEYEVENTF_KEYUP = 0x2


@dataclass(frozen=True)
class Window:
    handle: int
    title: str
    pid: int


def foreground_window():
    """Cửa sổ đang ở trước, hoặc None nếu không có."""
    handle = user32.GetForegroundWindow()
    if not handle:
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
    if pid.value == os.getpid():
        # Hỏi tiêu đề cửa sổ của chính mình từ luồng khác sẽ phải chờ luồng giao diện,
        # và luồng đó có thể đang chờ ta dừng gõ. Không cần tiêu đề thì đừng hỏi.
        return Window(handle, "", pid.value)
    buffer = ctypes.create_unicode_buffer(user32.GetWindowTextLengthW(handle) + 1)
    user32.GetWindowTextW(handle, buffer, len(buffer))
    return Window(handle, buffer.value, pid.value)


def bring_to_front(handle):
    """Chỉ có tác dụng khi app này đang ở trước, nên Windows không coi là cướp con trỏ."""
    user32.SetForegroundWindow(handle)


def program_name(pid):
    """Tên file chương trình viết thường, ví dụ chrome.exe. Trống nếu Windows không cho xem."""
    process = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not process:
        return ""
    try:
        path = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(path))
        if not kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
            return ""
        return path.value.rpartition("\\")[2].lower()
    finally:
        kernel32.CloseHandle(process)


def modifiers_down():
    return any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in HELD_KEYS)


def write_char(char):
    keyboard.write(char, exact=True, restore_state_after=False)


def key_event(vk, up):
    user32.keybd_event(vk, user32.MapVirtualKeyW(vk, 0), KEYEVENTF_KEYUP if up else 0, 0)


def press_key(name):
    """Không dùng keyboard.send vì lần gọi đầu nó mất hơn một giây để dựng bảng tên phím."""
    for vk in KEYS[name]:
        key_event(vk, up=False)
    for vk in reversed(KEYS[name]):
        key_event(vk, up=True)
