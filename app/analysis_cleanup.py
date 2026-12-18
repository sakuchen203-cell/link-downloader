"""「分析用」文件夹自动清理（本 Fork 加的，用户 2026-12-17 要求）。

下载文件夹里的「分析用」子文件夹只放为了让 AI 分析而下载的视频：放进来满 7 天就永久删除，腾出硬盘空间。
用户自己主动下载的文件放在下载文件夹的其他地方，这里一概不碰。

- 「满 7 天」按文件的状态改变时间（st_ctime）算：yt-dlp 会把修改时间设成视频的发布时间，
  而 macOS 上把修改时间往前设时连创建时间（st_birthtime）也会跟着往前移，这两个都靠不住；
  ctime 程序改不了，记录的是文件最后一次落到这台电脑（下载完成、改名）的时间，只会让文件留得更久，不会提早删。
- 没下完的文件（.part、.ytdl 等）不删；不跟随符号链接，只删「分析用」文件夹里面的东西。
- 软件启动时清理一次，开着的时候每 6 小时再清理一次。
"""
import logging
import os
import stat
import threading
import time

SUBDIR = '分析用'
KEEP_DAYS = 7
INTERVAL = 6 * 3600
_UNFINISHED = ('.part', '.ytdl', '.tmp', '.temp', '.aria2', '.download')

log = logging.getLogger(__name__)


def folder(download_dir):
    return os.path.join(download_dir, SUBDIR)


def _arrived(st):
    return st.st_ctime


def _unfinished(name):
    low = name.lower()
    return low.endswith(_UNFINISHED) or '.part-frag' in low


def cleanup(download_dir, now=None):
    """删除「分析用」里满 7 天的文件，返回 (删了几个, 腾出多少字节)。"""
    root = folder(download_dir)
    if not download_dir or not os.path.isdir(root) or os.path.islink(root):
        return 0, 0
    cutoff = (now or time.time()) - KEEP_DAYS * 86400
    removed = freed = 0
    for dirpath, dirnames, filenames in os.walk(root, topdown=False):
        for name in filenames:
            path = os.path.join(dirpath, name)
            try:
                st = os.lstat(path)
                if not stat.S_ISREG(st.st_mode) or _unfinished(name) or _arrived(st) >= cutoff:
                    continue
                os.remove(path)
                removed += 1
                freed += st.st_size
            except OSError as e:
                log.info('分析用文件夹：删除 %s 失败：%s', name, e)
        if dirpath != root:
            try:
                if not os.listdir(dirpath):
                    os.rmdir(dirpath)
            except OSError:
                pass
    return removed, freed


def run_once(download_dir):
    try:
        os.makedirs(folder(download_dir), exist_ok=True)
        n, size = cleanup(download_dir)
        if n:
            log.info('分析用文件夹：删除了 %d 个满 %d 天的文件，腾出 %.1f MB', n, KEEP_DAYS, size / 1048576)
    except Exception:  # noqa: BLE001 - 清理失败不影响软件使用
        log.exception('分析用文件夹清理出错')


def start(get_download_dir):
    """在后台线程里：马上清理一次，之后每 6 小时一次。"""
    def loop():
        while True:
            run_once(get_download_dir())
            time.sleep(INTERVAL)

    threading.Thread(target=loop, daemon=True, name='analysis-cleanup').start()
