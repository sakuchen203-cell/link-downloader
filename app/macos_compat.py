"""macOS 适配（本 Fork 自己加的，上游只支持 Windows 和安卓）。

main.py 一开始就调用 install()，统一补上 Windows 专属的几样东西，这样不用逐个改几十处调用：
- os.startfile：Mac 上没有，换成系统的 open 命令（打开文件、文件夹、网址）。
- PATH：从「访达」双击 .app 启动时 PATH 里没有 Homebrew，补上，才找得到 ffmpeg、deno、go。
- 登录信息加密：secure_store 原来用 Windows 的 DPAPI，Mac 上改成 AES-GCM，密钥放在「钥匙串」里
  （只有当前 Mac 用户能取出来），不再明文保存 B站、网站 Cookie。
- 网盘引擎：Go 写的引擎在 Mac 上没有系统加密，由这里从钥匙串取一把密钥交给它（pan_engine_key）。
- 子进程：Windows 用 Job Object 让 ffmpeg、浏览器跟着软件一起退出；Mac 上退出时把还活着的子进程结束掉。
"""
import atexit
import ctypes
import os
import subprocess
import sys
import threading
import weakref

IS_MAC = sys.platform == 'darwin'

KEYCHAIN_SERVICE = 'LinkDownloader-Mac'
KEYCHAIN_ACCOUNT = 'secure_store_key'


def exe(name):
    """程序文件名：Windows 加 .exe，Mac 不加。"""
    return name if IS_MAC else name + '.exe'


# ---------------------------------------------------------------- 打开文件 / 在访达中显示
def _startfile(path, operation=None, arguments=None, *_args, **_kw):
    subprocess.Popen(['open', os.fspath(path)], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def reveal(path):
    """在访达里选中这个文件；文件不在就打开它所在的文件夹。"""
    path = os.fspath(path)
    if os.path.exists(path):
        subprocess.Popen(['open', '-R', path])
    else:
        _startfile(os.path.dirname(path) or path)


# ---------------------------------------------------------------- 钥匙串 + AES-GCM
PAN_KEYCHAIN_ACCOUNT = 'pan_engine_key'      # 网盘引擎用的另一把密钥（和上面的分开）
_keys = {}
_key_lock = threading.Lock()


def _keychain_hex(account):
    """钥匙串里这一项的 32 字节密钥（十六进制）；还没有就随机生成一把存进去。"""
    with _key_lock:
        if account in _keys:
            return _keys[account]
        try:
            import keyring
            hexkey = keyring.get_password(KEYCHAIN_SERVICE, account)
            if not hexkey:
                hexkey = os.urandom(32).hex()
                keyring.set_password(KEYCHAIN_SERVICE, account, hexkey)
            bytes.fromhex(hexkey)
        except Exception as e:  # noqa: BLE001 - 钥匙串锁着、被拒绝访问等：按读写失败处理
            raise OSError(f'无法从钥匙串取得加密密钥：{e}') from e
        _keys[account] = hexkey
        return hexkey


def _keychain_key():
    return bytes.fromhex(_keychain_hex(KEYCHAIN_ACCOUNT))


def pan_engine_key():
    """传给网盘引擎的密钥（环境变量 PAN_ENGINE_KEY，64 位十六进制）。"""
    return _keychain_hex(PAN_KEYCHAIN_ACCOUNT)


def _protect(data):
    from Cryptodome.Cipher import AES
    nonce = os.urandom(12)
    cipher = AES.new(_keychain_key(), AES.MODE_GCM, nonce=nonce)
    body, tag = cipher.encrypt_and_digest(data)
    return nonce + tag + body


def _unprotect(blob):
    from Cryptodome.Cipher import AES
    if len(blob) < 28:
        raise OSError('登录信息文件损坏')
    nonce, tag, body = blob[:12], blob[12:28], blob[28:]
    cipher = AES.new(_keychain_key(), AES.MODE_GCM, nonce=nonce)
    try:
        return cipher.decrypt_and_verify(body, tag)
    except ValueError as e:
        raise OSError('这台 Mac 解不开这个文件（钥匙串里的密钥不对）') from e


# ---------------------------------------------------------------- 子进程跟着软件退出
_children = weakref.WeakSet()


def _track_children():
    original = subprocess.Popen.__init__

    def init(self, *args, **kwargs):
        original(self, *args, **kwargs)
        try:
            from . import proc_job
            if not getattr(proc_job._local, 'detached', 0):
                _children.add(self)
        except Exception:  # noqa: BLE001
            _children.add(self)

    subprocess.Popen.__init__ = init

    atexit.register(_cleanup_children)


def _cleanup_children():
    for p in list(_children):
        try:
            if p.poll() is None:
                p.terminate()
        except Exception:  # noqa: BLE001
            pass


def hard_exit(code=0):
    """界面退出后直接结束进程：先结束子进程、把日志写完，再 os._exit 跳过 Python 的收尾（见 main.py）。"""
    _cleanup_children()
    try:
        import logging
        logging.shutdown()
    except Exception:  # noqa: BLE001
        pass
    for f in (sys.stdout, sys.stderr):
        try:
            f.flush()
        except Exception:  # noqa: BLE001
            pass
    os._exit(code)


# ---------------------------------------------------------------- 防止下载时睡眠
_awake_proc = None


def stay_awake():
    """下载中隔一会儿调用一次：用系统的 caffeinate 让电脑 2 分钟内不进入睡眠（屏幕照常关）。"""
    global _awake_proc
    if _awake_proc is not None and _awake_proc.poll() is None:
        return
    try:
        _awake_proc = subprocess.Popen(['caffeinate', '-i', '-t', '120'], stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def activate_app():
    """把本程序切到最前面（[NSApp activateIgnoringOtherApps:YES]）。Qt 的 activateWindow 在 Mac 上做不到。"""
    try:
        import ctypes.util
        objc = ctypes.CDLL(ctypes.util.find_library('objc'))
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.sel_registerName.restype = ctypes.c_void_p
        send = objc.objc_msgSend
        send.restype = ctypes.c_void_p
        send.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        app = send(objc.objc_getClass(b'NSApplication'), objc.sel_registerName(b'sharedApplication'))
        activate = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool)(
            ctypes.cast(send, ctypes.c_void_p).value)
        activate(app, objc.sel_registerName(b'activateIgnoringOtherApps:'), True)
    except Exception:  # noqa: BLE001
        pass


def install():
    if not IS_MAC:
        return
    path = os.environ.get('PATH', '')
    extra = [p for p in ('/opt/homebrew/bin', '/usr/local/bin') if os.path.isdir(p) and p not in path.split(os.pathsep)]
    if extra:
        os.environ['PATH'] = os.pathsep.join([path, *extra]) if path else os.pathsep.join(extra)
    if not hasattr(os, 'startfile'):
        os.startfile = _startfile
    from . import secure_store
    secure_store.set_backend(_protect, _unprotect)
    _track_children()
