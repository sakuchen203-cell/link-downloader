# Mac 版打包配置（本 Fork 加的）：
#   .venv/bin/pyinstaller build-mac.spec --noconfirm --distpath dist.noindex --workpath build.noindex
#   再把 dist.noindex/链接解析下载器.app 复制到 /Applications。
#   文件夹名以 .noindex 结尾，聚焦搜索不会收录，搜「链接解析下载器」只出现「应用程序」里那一个。
# 先编译网盘引擎：cd pan && go build -tags nowebtorrent,purego_utp -trimpath -ldflags "-s -w" -o bin/pan-engine ./cmd/pan-engine
import json
import os
from importlib import metadata as _md
from PyInstaller.utils.hooks import collect_data_files, collect_submodules
import yt_dlp.version as _ytv

work = os.path.join('build.noindex', 'mac-assets')
os.makedirs(work, exist_ok=True)
with open(os.path.join(work, 'ytdlp_version.txt'), 'w', encoding='utf-8') as f:
    f.write(_ytv.__version__)
deps = {}
for name in ('curl-cffi', 'websockets', 'requests', 'urllib3', 'certifi', 'brotli', 'mutagen', 'pycryptodomex'):
    try:
        deps[name] = _md.version(name)
    except _md.PackageNotFoundError:
        pass
with open(os.path.join(work, 'bundled_deps.json'), 'w', encoding='utf-8') as f:
    json.dump(deps, f)

hiddenimports = collect_submodules('yt_dlp_ejs') + ['curl_cffi', 'zxingcpp', 'keyring.backends.macOS']
datas = [('app/icon.ico', 'app'), ('app/fonts', 'app/fonts'), ('app/xunlei_web.js', 'app'),
         (os.path.join(work, 'ytdlp_version.txt'), '.'), (os.path.join(work, 'bundled_deps.json'), '.'),
         ('notices/common.txt', 'notices'), ('LICENSE', '.')] + collect_data_files('yt_dlp_ejs')
binaries = [('pan/bin/pan-engine', '.')]
excludes = ['tkinter', 'unittest', 'pydoc', 'PySide6.QtNetwork', 'PySide6.QtQml', 'PySide6.QtQuick',
            'PySide6.QtSql', 'PySide6.QtTest', 'PySide6.QtXml', 'PySide6.QtOpenGL', 'PySide6.QtPdf',
            'PySide6.QtDBus', 'PySide6.QtConcurrent', 'PySide6.QtPrintSupport',
            'cryptography', 'mcp', 'pydantic']      # 只有「AI 助手」用，Mac 版没有这个功能

a = Analysis(['main.py'], pathex=['.'], hiddenimports=hiddenimports, datas=datas, binaries=binaries, excludes=excludes)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='LinkDownloader', console=False, upx=False,
          argv_emulation=False)
coll = COLLECT(exe, a.binaries, a.datas, name='LinkDownloader', upx=False)
app = BUNDLE(coll, name='链接解析下载器.app', icon='app/icon.icns', bundle_identifier='local.linkdownloader.mac',
             info_plist={'CFBundleDisplayName': '链接解析下载器', 'CFBundleShortVersionString': '2.9.8-mac',
                         'NSHighResolutionCapable': True, 'LSUIElement': True,   # 不占程序坞，只在菜单栏
                         'LSMinimumSystemVersion': '12.0'})
