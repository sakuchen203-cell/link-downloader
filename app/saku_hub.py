"""接入 Saku Tools 的总菜单（本 Fork 加的，只用于 Mac）。

Saku Tools 在运行时，收起自己的菜单栏图标，把菜单交给它显示；它退出后图标自动回来。没装它时什么也不影响。
载体是系统的分布式通知，内容是一段 JSON，放在通知的 object 里。协议说明在 Saku Tools 的 Link.swift。
"""
import ctypes
import ctypes.util
import json
import logging
import os

BUNDLE_ID = 'local.linkdownloader.mac'
_UTF8 = 0x08000100
_IMMEDIATELY = 4            # kCFNotificationSuspensionBehaviorDeliverImmediately：在后台也要立刻收到
_CALLBACK = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
log = logging.getLogger(__name__)


class HubLink:
    """items()：返回 [(标题, 符号名, 函数)]，None 是分隔线；changed()：managed 变了；quit_()：请退出。
    全部在主线程（界面线程）里调用。"""

    def __init__(self, items, changed, quit_):
        self._items, self._changed, self._quit = items, changed, quit_
        self.managed = False
        self._pid = 0
        self._last = (None, [])
        cf = self._cf = ctypes.CDLL(ctypes.util.find_library('CoreFoundation'))
        p = ctypes.c_void_p
        cf.CFNotificationCenterGetDistributedCenter.restype = p
        cf.CFNotificationCenterGetDistributedCenter.argtypes = []
        cf.CFNotificationCenterAddObserver.restype = None
        cf.CFNotificationCenterAddObserver.argtypes = [p, p, _CALLBACK, p, p, ctypes.c_long]
        cf.CFNotificationCenterPostNotification.restype = None
        cf.CFNotificationCenterPostNotification.argtypes = [p, p, p, p, ctypes.c_ubyte]
        cf.CFStringCreateWithBytes.restype = p
        cf.CFStringCreateWithBytes.argtypes = [p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32, ctypes.c_ubyte]
        cf.CFStringGetLength.restype = ctypes.c_long
        cf.CFStringGetLength.argtypes = [p]
        cf.CFStringGetCString.restype = ctypes.c_ubyte
        cf.CFStringGetCString.argtypes = [p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        cf.CFRelease.restype = None
        cf.CFRelease.argtypes = [p]
        self._center = cf.CFNotificationCenterGetDistributedCenter()
        self._cb = _CALLBACK(self._got)         # 留住引用，不然会被回收
        self._names = [self._str('local.saku.hub'), self._str('local.saku.client')]
        cf.CFNotificationCenterAddObserver(self._center, 1, self._cb, self._names[0], None, _IMMEDIATELY)
        self.send('ready')

    def _str(self, s):
        b = s.encode('utf-8')
        return self._cf.CFStringCreateWithBytes(None, b, len(b), _UTF8, 0)

    def send(self, cmd, **more):
        s = self._str(json.dumps({**more, 'cmd': cmd, 'id': BUNDLE_ID}, ensure_ascii=False))
        self._cf.CFNotificationCenterPostNotification(self._center, self._names[1], s, None, 1)
        self._cf.CFRelease(s)

    def _got(self, _center, _observer, _name, obj, _info):
        try:
            if not obj:
                return
            buf = ctypes.create_string_buffer(self._cf.CFStringGetLength(obj) * 4 + 1)
            if self._cf.CFStringGetCString(obj, buf, len(buf), _UTF8):
                self.handle(json.loads(buf.value.decode('utf-8')))
        except Exception:  # noqa: BLE001 - 回调里的异常不能抛回 C
            log.exception('处理总菜单的消息失败')

    def handle(self, m):
        if m.get('to') not in ('*', BUNDLE_ID):
            return
        cmd = m.get('cmd')
        if cmd == 'hello' and int(m.get('pid') or 0) > 0:
            self._pid = int(m['pid'])
            self._set(True)
        elif cmd == 'bye':
            self._set(False)
        elif cmd == 'quit':
            self._quit()
        elif cmd == 'menu':
            items = self._items()
            self._last = (m.get('n'), items)
            self.send('menu', n=m.get('n'), items=[{'t': i[0], 'icon': i[1]} if i else {} for i in items])
        elif cmd == 'run':
            n, items = self._last
            i = m.get('i')
            if n is not None and m.get('n') == n and isinstance(i, int) and 0 <= i < len(items) \
                    and items[i] and items[i][0] == m.get('t'):
                items[i][2]()

    def check(self):
        """总菜单意外退出时没有 bye：隔几秒调用一次，看它还在不在"""
        if self.managed:
            try:
                os.kill(self._pid, 0)
            except ProcessLookupError:
                self._set(False)
            except OSError:
                pass

    def _set(self, on):
        if on != self.managed:
            self.managed = on
            self._changed()
