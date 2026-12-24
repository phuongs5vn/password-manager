"""Đọc loại ô đang được chọn qua UI Automation, tính năng trợ năng của Windows.

Chỉ hỏi khi người dùng bấm tự điền. Không đọc chữ trong ô nào, và không ghi địa chỉ trang ra đâu cả.
"""
import queue
import threading
from dataclasses import dataclass, field

VALUE_PROPERTY = 30045  # với phần tử trang thì đây là địa chỉ trang
CONTROL_TYPE_PROPERTY = 30003
KEYBOARD_FOCUSABLE_PROPERTY = 30009
IS_PASSWORD_PROPERTY = 30019
DOCUMENT = 50030
DESCENDANTS = 4
WEB_ENGINES = ("Chrome", "Gecko")  # Notepad hay Word cũng có Document, nhưng "địa chỉ" của nó là văn bản
CONTROLS = {50000: "Button", 50002: "CheckBox", 50003: "ComboBox", 50004: "Edit", 50005: "Hyperlink",
            50007: "ListItem", 50008: "List", 50011: "MenuItem", 50019: "TabItem", 50020: "Text",
            50025: "Custom", 50026: "Group", 50030: "Document", 50032: "Window", 50033: "Pane"}
INPUTS = ("Edit", "ComboBox")
VAGUE = ("Custom", "Group", "Document", "Window", "Pane")  # chỉ là vỏ ngoài, chưa phải ô đang chọn


@dataclass(frozen=True)
class Field:
    """Ô đang được chọn. Không chứa nội dung ô."""

    control: str
    is_password: bool = False
    in_page: bool = False                    # nằm trong một trang web
    url: str = field(default="", repr=False)  # địa chỉ trang, trống nếu không đọc được
    is_address_bar: bool = False
    key: tuple = ()                          # để biết đã sang ô khác hay chưa

    @property
    def known(self):
        """False nghĩa là Windows chưa cho biết ô thật sự đang được chọn."""
        return self.in_page or self.is_address_bar or self.control not in VAGUE

    @property
    def is_input(self):
        return self.control in INPUTS


class _Client:
    """Gọi UI Automation thật. Tạo và dùng trong cùng một luồng."""

    def __init__(self):
        import uiautomation.uiautomation as package
        package.Logger.SetLogFile("")  # gói này mặc định ghi log ra file
        self._com = package.UIAutomationInitializerInThread()
        self._api = package._AutomationClient().IUIAutomation
        self._documents = self._api.CreateTreeWalker(
            self._api.CreatePropertyCondition(CONTROL_TYPE_PROPERTY, DOCUMENT))
        self._page = None  # trang gặp gần nhất, để tìm ô mật khẩu khi con trỏ đã ra khỏi trang

    def close(self):
        self._api = self._documents = self._page = None
        self._com.Uninitialize()

    def _document_of(self, element):
        """Phần tử trang gần nhất chứa ô, None nếu ô không nằm trong trang."""
        try:
            document = self._documents.NormalizeElement(element) or None
        except Exception:  # Windows báo lỗi thay vì trả về rỗng khi không có
            return None
        return document if document is not None and document.CurrentFrameworkId in WEB_ENGINES else None

    def _address_of(self, document):
        """Khung about:blank nằm trong một trang thì thuộc về trang đó."""
        url = document.GetCurrentPropertyValue(VALUE_PROPERTY)
        while isinstance(url, str) and url.startswith("about:"):
            try:
                document = self._documents.GetParentElement(document)
                parent = document.GetCurrentPropertyValue(VALUE_PROPERTY)
            except Exception:  # không còn trang nào bao ngoài
                break
            url = parent
        return url if isinstance(url, str) else ""

    def begin(self):
        self._page = None

    def focused(self):
        element = self._api.GetFocusedElement()
        control = CONTROLS.get(element.CurrentControlType, "Other")
        document = self._document_of(element)
        if document is not None:
            self._page = document
        return Field(control, is_password=bool(element.CurrentIsPassword), in_page=document is not None,
                     url=self._address_of(document) if document is not None else "",
                     is_address_bar=element.CurrentClassName == "OmniboxViewViews",
                     key=tuple(element.GetRuntimeId() or ()))

    def focus_only_password(self):
        """Trang có đúng một ô mật khẩu thì chuyển con trỏ vào đó."""
        if self._page is None:
            return False
        found = self._page.FindAll(DESCENDANTS, self._api.CreateAndCondition(
            self._api.CreatePropertyCondition(IS_PASSWORD_PROPERTY, True),
            self._api.CreatePropertyCondition(KEYBOARD_FOCUSABLE_PROPERTY, True)))
        if found.Length != 1:
            return False
        found.GetElement(0).SetFocus()
        return True


class Reader:
    """Hỏi UI Automation trong luồng riêng. Quá hạn thì bỏ kết quả và bỏ luôn luồng đó."""

    TIMEOUT = 1.5
    START_TIMEOUT = 6.0  # lần đầu Windows phải nạp thư viện
    MAX_FAILURES = 2

    def __init__(self, client=_Client):
        self._client = client
        self._requests = None
        self._failures = 0

    def begin(self):
        """Gọi trước mỗi lần tự điền: quên trang cũ, và thử lại dù lần trước không trả lời."""
        self._failures = 0
        self._ask("begin")

    def focused(self):
        """Field của ô đang chọn, None nếu không trả lời."""
        return self._ask("focused")

    def focus_only_password(self):
        return bool(self._ask("focus_only_password"))

    def close(self):
        if self._requests is not None:
            self._requests.put(None)
            self._requests = None

    def _start(self):
        requests, started = queue.SimpleQueue(), threading.Event()
        threading.Thread(target=self._serve, args=(requests, started), daemon=True).start()
        started.wait(self.START_TIMEOUT)
        self._requests = requests

    def _serve(self, requests, started):
        client = None
        try:
            client = self._client()
        except Exception:
            pass  # máy không dùng được UI Automation: mọi câu hỏi đều không có trả lời
        started.set()
        while (request := requests.get()) is not None:
            name, answer = request
            try:
                answer.put(getattr(client, name)())
            except Exception:  # ô vừa biến mất, hoặc trình duyệt chưa bật trợ năng
                answer.put(None)
        if client is not None:
            client.close()

    def _ask(self, name):
        if self._failures >= self.MAX_FAILURES:
            return None  # đang treo thì đừng bắt người dùng chờ ở từng phím
        if self._requests is None:
            self._start()
        answer = queue.SimpleQueue()
        self._requests.put((name, answer))
        try:
            result = answer.get(timeout=self.TIMEOUT)
        except queue.Empty:
            self._failures += 1
            self.close()
            return None
        self._failures = 0
        return result
