"""Mac 全局快捷键（本 Fork 加的）：Carbon 的 RegisterEventHotKey。

不需要「辅助功能」权限，软件在后台时也能响应。快捷键写法：
  修饰键 Cmd(⌘) / Option(⌥, 也可以写 Alt) / Ctrl(⌃) / Shift(⇧) 任意组合 + 字母、数字或 F1~F12，
  例如 Ctrl+Option+D、Cmd+Shift+D。至少要有 Cmd / Option / Ctrl 之一（只有 Shift 会和打字冲突）。
"""
import ctypes
import ctypes.util

CMD, SHIFT, OPTION, CONTROL = 0x100, 0x200, 0x800, 0x1000          # Carbon 的修饰键位
_MODS = {'cmd': CMD, 'command': CMD, '⌘': CMD, 'win': CMD, 'meta': CMD,
         'option': OPTION, 'opt': OPTION, 'alt': OPTION, '⌥': OPTION,
         'ctrl': CONTROL, 'control': CONTROL, '⌃': CONTROL,
         'shift': SHIFT, '⇧': SHIFT}

# 美式键盘的虚拟键码（kVK_ANSI_*）：和输入法、键盘布局无关
_KEYS = dict(zip('ASDFHGZXCVBQWERYT123465', [0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0B,
                                              0x0C, 0x0D, 0x0E, 0x0F, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17]))
_KEYS.update({'9': 0x19, '7': 0x1A, '8': 0x1C, '0': 0x1D, 'O': 0x1F, 'U': 0x20, 'I': 0x22, 'P': 0x23, 'L': 0x25,
              'J': 0x26, 'K': 0x28, 'N': 0x2D, 'M': 0x2E})
_FKEYS = [0x7A, 0x78, 0x63, 0x76, 0x60, 0x61, 0x62, 0x64, 0x65, 0x6D, 0x67, 0x6F]

FORMAT_HINT = '需要 Cmd / Option / Ctrl（可再加 Shift）+ 字母、数字或 F1~F12，例如 Ctrl+Option+D'
PLACEHOLDER = '例如 Ctrl+Option+D'


def parse(seq):
    """'Ctrl+Option+D' → (Carbon 修饰键, 虚拟键码)；格式不对返回 None。"""
    parts = [p.strip().lower() for p in (seq or '').replace(' ', '').split('+') if p.strip()]
    if len(parts) < 2:
        return None
    mods = 0
    for p in parts[:-1]:
        if p not in _MODS:
            return None
        mods |= _MODS[p]
    key = parts[-1].upper()
    if key in _KEYS:
        code = _KEYS[key]
    elif key.startswith('F') and key[1:].isdigit() and 1 <= int(key[1:]) <= 12:
        code = _FKEYS[int(key[1:]) - 1]
    else:
        return None
    if not mods & (CMD | OPTION | CONTROL):
        return None
    return mods, code


class _EventTypeSpec(ctypes.Structure):
    _fields_ = [('eventClass', ctypes.c_uint32), ('eventKind', ctypes.c_uint32)]


class _HotKeyID(ctypes.Structure):
    _fields_ = [('signature', ctypes.c_uint32), ('id', ctypes.c_uint32)]


_HANDLER = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
_K_EVENT_CLASS_KEYBOARD = int.from_bytes(b'keyb', 'big')
_K_EVENT_HOTKEY_PRESSED = 5
_SIGNATURE = int.from_bytes(b'LDmc', 'big')


class MacHotkey:
    """一个全局快捷键。callback 在主线程（界面线程）里被调用。"""

    def __init__(self, callback):
        self._callback = callback
        self._ref = ctypes.c_void_p()
        self._handler_ref = ctypes.c_void_p()
        self._c = ctypes.CDLL(ctypes.util.find_library('Carbon'))
        self._c.GetApplicationEventTarget.restype = ctypes.c_void_p
        self._c.InstallEventHandler.argtypes = [ctypes.c_void_p, _HANDLER, ctypes.c_uint32,
                                                ctypes.POINTER(_EventTypeSpec), ctypes.c_void_p,
                                                ctypes.POINTER(ctypes.c_void_p)]
        self._c.RegisterEventHotKey.argtypes = [ctypes.c_uint32, ctypes.c_uint32, _HotKeyID, ctypes.c_void_p,
                                                ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
        self._c.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
        self._cb = _HANDLER(self._on_event)          # 留住引用，不然会被回收
        spec = _EventTypeSpec(_K_EVENT_CLASS_KEYBOARD, _K_EVENT_HOTKEY_PRESSED)
        err = self._c.InstallEventHandler(self._c.GetApplicationEventTarget(), self._cb, 1, ctypes.byref(spec),
                                          None, ctypes.byref(self._handler_ref))
        if err:
            raise OSError(f'InstallEventHandler 失败：{err}')

    def _on_event(self, _call_ref, _event, _user):
        try:
            self._callback()
        except Exception:  # noqa: BLE001 - 回调里的异常不能抛回 C
            pass
        return 0

    def register(self, seq):
        self.unregister()
        parsed = parse(seq)
        if not parsed:
            return False
        mods, code = parsed
        err = self._c.RegisterEventHotKey(code, mods, _HotKeyID(_SIGNATURE, 1), self._c.GetApplicationEventTarget(),
                                          0, ctypes.byref(self._ref))
        if err:
            self._ref = ctypes.c_void_p()
            return False        # 多半是被别的程序占用了
        return True

    def unregister(self):
        if self._ref:
            self._c.UnregisterEventHotKey(self._ref)
            self._ref = ctypes.c_void_p()


# ---------------------------------------------------------------- 设置里「按下组合键」录入
CAPTURE_PLACEHOLDER = '点这里，按下组合键'


def sequence_from_key_event(event):
    """Qt 按键事件 → 'Ctrl+Option+D' 这样的写法；不是有效的组合（只按了修饰键、没有 Cmd/Option/Ctrl）返回 None。
    注意 Qt 在 Mac 上把 Cmd 叫 ControlModifier、把 Control 叫 MetaModifier。"""
    from PySide6.QtCore import Qt
    key = event.key()
    if Qt.Key.Key_A <= key <= Qt.Key.Key_Z or Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
        name = chr(int(key))
    elif Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12:
        name = f'F{int(key) - int(Qt.Key.Key_F1) + 1}'
    else:
        return None
    m = event.modifiers()
    parts = []
    if m & Qt.KeyboardModifier.MetaModifier:
        parts.append('Ctrl')
    if m & Qt.KeyboardModifier.AltModifier:
        parts.append('Option')
    if m & Qt.KeyboardModifier.ShiftModifier:
        parts.append('Shift')
    if m & Qt.KeyboardModifier.ControlModifier:
        parts.append('Cmd')
    seq = '+'.join(parts + [name])
    return seq if parse(seq) else None


def install_capture(edit, on_done):
    """让输入框接受「直接按组合键」：按下有效组合就填好并调用 on_done()；Delete / Backspace 清空（不使用快捷键）。
    其余按键照常打字（也可以手动输入 Ctrl+Option+D 这样的文字）。"""
    from PySide6.QtCore import QEvent, QObject, Qt

    class _Capture(QObject):
        def eventFilter(self, obj, ev):
            if ev.type() == QEvent.Type.KeyPress:
                mods = ev.modifiers() & (Qt.KeyboardModifier.MetaModifier | Qt.KeyboardModifier.AltModifier
                                         | Qt.KeyboardModifier.ControlModifier)
                if mods:
                    seq = sequence_from_key_event(ev)
                    if seq:
                        edit.setText(seq)
                        on_done()
                    return True             # 带修饰键的按键不打进框里（Option 组合会打出 ∂ 之类的怪字符）
                if ev.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete) and edit.selectedText() == edit.text():
                    edit.clear()
                    on_done()
                    return True
            return False

    f = _Capture(edit)
    edit.installEventFilter(f)
    edit.setPlaceholderText(CAPTURE_PLACEHOLDER)
    return f
