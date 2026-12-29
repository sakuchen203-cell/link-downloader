# 链接解析下载器 · Mac 版（个人 Fork）

上游：https://github.com/MoyerZhang-Claude/link-downloader （GPL-3.0，官方只做 Windows 和安卓）。
本分支 `mac` 在 v2.9.8（上游提交 a5bdd54）基础上做了 Mac 适配，2026-12 修改，同样以 GPL-3.0 开源，非官方版本，与上游作者无关，Mac 版的问题请不要找上游反馈。Mac 专属改动集中在 `app/macos_compat.py`，其余是各文件里的 `sys.platform == 'darwin'` 分支。

## 需要先装

```
brew install uv ffmpeg go
```

## 两种用法

- **源码版**：双击 `启动-Mac.command`（第一次会自动建 `.venv` 装依赖）。
- **App 版**：装在 `/Applications/链接解析下载器.app`。重新打包（输出到 `dist.noindex/`，聚焦搜索不收录，免得搜出两个）：
  ```
  cd pan && go build -tags nowebtorrent,purego_utp -trimpath -ldflags "-s -w" -o bin/pan-engine ./cmd/pan-engine && cd ..
  .venv/bin/pyinstaller build-mac.spec --noconfirm --distpath dist.noindex --workpath build.noindex
  ditto dist.noindex/链接解析下载器.app /Applications/链接解析下载器.app
  ```
  App 没有正式签名：每次重新打包后，第一次打开会弹窗要开机密码来读钥匙串里的两把密钥（登录 Cookie 用、网盘引擎用），点「始终允许」。

## 和 Windows 版的差别

- 数据目录：`~/Library/Application Support/VideoDownloader`；下载默认存到 `~/Downloads/链接解析下载器`。
- 登录信息、网盘账号用钥匙串里的密钥加密（服务名 `LinkDownloader-Mac`）。
- ffmpeg 用 Homebrew 装的；内置浏览器用 `/Applications` 里的 Chrome / Edge / Brave。
- 全局快捷键默认 Control + Option + D，在设置里点一下输入框再按新的组合键即可更改。
- 没有：自绘标题栏、软件内自动更新、「AI 助手」（上游只支持 Windows，设置里已隐藏）。
- 上游的离线测试有 5 条写死了 Windows 的字体、taskkill 等，在 Mac 上会失败，属正常。
- Telegram：自己编译的版本没有内置 API 凭据，要到 https://my.telegram.org/apps 申请 `api_id` / `api_hash`，在 Telegram 登录窗口的「API 凭据」里填。

- **Saku Tools 总菜单**：Saku Tools 在运行时，菜单栏图标收起，菜单和下载通知并进它那里；它退出后图标自动回来。没装它时不受影响。见 `app/saku_hub.py`。
- **不占程序坞**：只在菜单栏有图标。关窗口是收到后台继续下载，点菜单栏图标或再打开一次 App 就回来；没有最小化按钮。真正退出在菜单栏图标的菜单里选「退出」。

## 「分析用」文件夹自动清理

下载文件夹里的 `分析用` 子文件夹（默认 `~/Downloads/链接解析下载器/分析用`）只放为了让 AI 分析而下载的视频：
放进来满 7 天**永久删除**（软件启动时一次，开着时每 6 小时一次）。自己想留的视频不要放在这里。见 `app/analysis_cleanup.py`。

## 更新到上游新版本

```
git fetch upstream && git merge upstream/main
```
有冲突时主要看 `app/macos_compat.py` 之外那些带 `darwin` 判断的地方。合并后重新编译网盘引擎、重新打包。
