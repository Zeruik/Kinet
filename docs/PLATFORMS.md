# Kinet 0.12.1 preview · 平台支持与安装验收 / Platforms and installation

0.12.1 qualification pending. Prior results do not certify this build. 旧版记录不能替代本次实包验收。

[0.11.0 additions / 本版新增](SDK.md) · Earlier 0.1.0 evidence is retained below. / 历史结果按原版本保留。

Kinet by TechABJ · [便携安装 / Portable setup](BUILD.md) · [Windows x64](../tools/windows/START.md) · [发布检查 / Release checks](RELEASE.md)

## 0.1.0 的证据边界 / What was tested

| 入口 / Entry | 当前范围 / Evidence and limits |
|---|---|
| Windows · `.pyz` / `.cmd` | 在项目内以 CPython 3.12 试装，测试含中文和空格的路径、重复安装、损坏包拒绝与中断恢复。Edge 完成首轮交互。 / Project-local installation, Unicode and spaces, repeat install, corruption rejection and interrupted-install recovery were exercised. Initial UI checks ran in Edge. |
| Ubuntu WSL2 · `.pyz` / `.sh` | 独立 Linux 用户空间实跑安装、CLI、训练、推理和跨端复验。原生 Linux 桌面仍待验。 / Linux CPython 3.12 ran installation, CLI, learning, inference and cross-OS verification. Native Linux display sessions remain pending. |
| Windows x64 · `Kinet.exe` / `Kinet-Desktop.exe` | 独立 ZIP 采用原生启动器和官方嵌入式 Python，桌面仍用本机浏览器。此项描述包结构，未覆盖系统级安装。 / The separate ZIP pairs native launchers with embedded CPython and a local browser. System installation is outside this evidence. [构建定义 / Builder](../tools/windows.py) · [CPython](https://docs.python.org/3.14/using/windows.html#the-embeddable-package) |

**当前操作 / Today.** 便携包需要 CPython 3.11+。Kinet 的发布物未签名，无系统注册、开机启动或自动更新。先从可信发布记录核对 SHA‑256。导出标注、关闭应用，将新版放入新目录，在数据副本上运行 `demo` 和 `verify`。需要回退时，重新启动旧目录中的程序并打开旧版兼容的副本。卸载前先移出所有个人文件，只移除核实过的程序文件。

Portable builds need CPython 3.11+. Kinet artifacts are unsigned and do not register system integrations, start at login or update automatically. Check SHA‑256 against a trusted release record. Export labels and stop Kinet. Install alongside the old version and run `demo` and `verify` in a fresh workspace. To revert, reopen a compatible copy with the old version. Save personal files elsewhere before removing only verified application files.

## 原生安装路线 / Planned native installations

下表为完整矩阵的目标，已有证据见 [实测记录](VALIDATION.md)。逐项记录系统版本、架构、会话、包摘要与结果。 / These are matrix targets. See [validation](VALIDATION.md) for measured subsets. Record OS build, architecture, session and package digest per combination.

| 目标 / Target | 通过条件 / Acceptance |
|---|---|
| Windows 11 与 Windows 10，各测 x64、ARM64 / Both architectures per OS | 分架构原生构建，分别验证解释器、扩展和启动器。仿真另记。Windows 10 单列兼容测试和版本维护状态。 / Verify native launchers, runtime and extensions together. Record emulation separately. Track Windows 10 edition and servicing status individually. [Windows on Arm](https://learn.microsoft.com/en-us/windows/arm/overview) · [Windows 10 lifecycle](https://learn.microsoft.com/en-us/lifecycle/products/windows-10-home-and-pro) |
| Windows 标准用户 / Standard user | 按用户安装，允许选择可写非系统盘，覆盖中文、空格、超过 260 字符的完整路径、只读目录与磁盘满。长路径受策略和应用清单制约，失败时提示短路径，保持系统策略不变。 / Offer a per-user installer and writable secondary drive. Test Unicode, spaces, long paths, read-only destinations and disk exhaustion. Preflight long-path policy and manifest support. Offer a shorter location without changing policy. [Installer context](https://learn.microsoft.com/en-us/windows/win32/msi/installation-context) · [Long paths](https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation) |
| Linux x86_64、ARM64 / Both architectures | Ubuntu LTS、Debian stable、Fedora、openKylin、openEuler 各自验证发行版镜像、运行库和包管理器。保留无特权用户包，另测 DEB 与 RPM。 / Qualify each distro image, runtime and package manager independently. Keep a rootless bundle alongside distro-specific DEB and RPM builds. [Ubuntu](https://ubuntu.com/download/server/arm) · [Debian](https://www.debian.org/doc/debian-policy/ch-opersys.html) · [Fedora](https://fedoraproject.org/workstation/download/) · [openKylin](https://www.openkylin.top/downloads/) · [openEuler](https://www.openeuler.org/en/download/) |
| 原生会话 / Native sessions | Linux 无头环境不依赖图形库执行 CLI。分别在 X11、Wayland 实测启动、选文件、取消、重开和导出。Windows 多屏切换 100%、125%、150%、200% DPI，检查裁切、点击和键盘焦点。 / Run headless without a display. Exercise open, cancel, reopen and export separately on X11 and Wayland. Move Windows dialogs and browser views across mixed-DPI monitors and verify layout, pointer targets and focus. [DPI guidance](https://learn.microsoft.com/en-us/windows/win32/hidpi/high-dpi-desktop-application-development-on-windows) |

## 程序与用户数据分离 / Planned storage and integration

| 层 / Layer | Windows | Linux |
|---|---|---|
| 程序 / Program | 用户选择的版本目录，默认使用用户程序已知文件夹。 / Versioned folders under a selected path or the per-user Programs known folder. [Known folders](https://learn.microsoft.com/en-us/windows/win32/shell/knownfolderid) | 用户前缀与 `~/.local/bin` 入口。系统包由包管理器维护 `/usr/bin`、`/usr/share` 和架构库目录。 / Separate user prefix and launchers from package-managed FHS paths. [Debian FHS policy](https://www.debian.org/doc/debian-policy/ch-opersys.html#file-system-hierarchy) |
| 数据、配置、状态、缓存 / Data, config, state, cache | 录制和模型位于自选工作区。用户本地应用数据中分设 `Kinet` 的配置、状态、缓存子目录。 / Keep recordings and models in chosen workspaces. Split settings, state and cache under LocalAppData. | 工作区单独选择。按用途在 `XDG_DATA_HOME`、`XDG_CONFIG_HOME`、`XDG_STATE_HOME`、`XDG_CACHE_HOME` 下分别使用 `kinet`，遵循规范默认值。 / Use distinct XDG roots and specified defaults, independent of the workspace. [XDG](https://specifications.freedesktop.org/basedir/latest/) |
| 本机进程通信与写锁 / Local IPC and writer locks | 限当前用户的命名管道，按工作区使用文件锁。 / Restrict named pipes to the user and lock each workspace. [Pipe ACLs](https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-security-and-access-rights) · [LockFileEx](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-lockfileex) | 用户独占的 `XDG_RUNTIME_DIR` 内放 Unix 套接字，工作区使用协作锁。 / Use a private runtime socket and a cooperative workspace lock. [Unix sockets](https://man7.org/linux/man-pages/man7/unix.7.html) · [flock](https://man7.org/linux/man-pages/man2/flock.2.html) |

路径解析、进程通信和锁分别适配。第二个写入者应明确转只读或退出，崩溃后验证锁释放。菜单、桌面快捷方式、文件关联和登录启动均需选择启用，启动默认关闭。让用户决定默认应用，保留既有 CSV 和 JSON 关联。

Use separate path, IPC and locking adapters. Test a second writer, read-only fallback and crash recovery. Offer optional menu entries, shortcuts and file associations. Login startup stays off by default. Respect existing CSV and JSON handlers and the user's default-app choices. [Windows defaults](https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-default-apps-settings) · [Desktop entries](https://specifications.freedesktop.org/desktop-entry/latest/) · [Autostart](https://specifications.freedesktop.org/autostart/latest/)

## 稳定版发布门槛 / Gates for stable releases

1. **验证来源 / Authenticate.** 清单绑定渠道、版本、系统、架构和 SHA‑256。校验签名、时效及版本顺序。 / Bind channel, version, OS, CPU and digest in signed metadata. Reject stale, tampered or incompatible updates. Verify Windows signatures and timestamps, APT repository metadata and RPM signatures. [SignTool](https://learn.microsoft.com/en-us/windows/win32/seccrypto/signtool) · [APT](https://manpages.debian.org/stable/apt/apt-secure.8.en.html) · [RPM](https://rpm.org/docs/latest/man/rpmkeys.8.html) · [TUF](https://theupdateframework.github.io/specification/latest/)
2. **版本与迁移 / Migrate.** 应用、插件 ABI、IPC 协议、录制、标注、数据集及模型格式分别版本化。未知主版本拒写。迁移前给出预览并校验备份，只迁移副本。 / Version app, plugin ABI, IPC and file schemas independently. Block incompatible plugins and writes to unknown major formats. Preview changes, verify a backup and migrate a copy.
3. **切换与回退 / Activate and revert.** 在同一文件系统暂存，核验回放、标注数量和推理后切换。模拟断电、取消、占用与损坏。失败时恢复旧程序和兼容快照，保护升级后新增文件。 / Stage on the same filesystem. Check replay, labels and inference before activation. Test interruption, cancellation, busy files and corruption. Recover the previous trusted build and compatible snapshot without overwriting newer work. Test data recovery separately from [installer rollback](https://learn.microsoft.com/en-us/windows/win32/msi/rollback-installation).
4. **卸载与重装 / Remove and reinstall.** 按清单移除程序及仍归它所有的注册项。默认保留配置、录制、标注、模型和备份。单独确认清理选项。重装后比对文件摘要并重新打开项目。 / Remove only owned files and registrations. Preserve settings, captures, labels, models and backups by default. Require separate consent for cleanup. Reinstall, compare digests and reopen the project.

## Development · K08

[First branch run](https://github.com/Zeruik/Kinet/actions/runs/52197081139) at a23fbcd.
Ubuntu 24.04 ARM64 checked aarch64, ran 141 tests as a non-root user, built and
installed the portable package, verified nine demo files, packed at 128, deep-checked
the archive and uninstalled while retaining the demo. Windows Server 2025 passed
141 tests and both headless browser sessions. On Ubuntu x64 all 141 tests passed
but the browser version handshake timed out before X11. No root cause established.
Record handshake duration, report early browser exits without printing raw stderr,
and give startup 45 seconds while keeping the normal 15-second command timeout.

ARM64 云端 Linux 仅验证 CPU 版便携入口。未验证 ARM 桌面、Windows ARM、板卡或外设。
Linux 可用 KINET_DISPLAY=x11 或 wayland 选择已有图形会话运行 tools/ui-smoke.mjs。
虚拟 X11 与原生桌面分别验收。WSL 的显示变量存在，但未找到本地 Chromium 或桌面启动器。

[Second run](https://github.com/Zeruik/Kinet/actions/runs/52197352482) at 77afdcb
passed all three jobs with 141 tests each. Both x64 runners completed the full
and archive workflows in headless Chromium. Ubuntu x64 also ran the archive
workflow in headed Chrome under Xvfb with 24 local requests, no off-origin
requests and no script errors. Browser handshakes on Linux x64 took 7562, 237
and 560 ms respectively. The first failure remains unexplained. This verifies
a virtual display only. Native X11, Wayland and ARM graphics remain open.

本地 Windows 与非 root WSL Linux 独立执行[固定分块示例](LAYOUT.md)，
各写入 1490 条事件、15 个块。块文件、索引、回执三个文件的 SHA-256 全部相同。
该结果仅涵盖此次输入及软件环境。

[Linux storage probes / 文件系统对照](STORAGE.md) · Ubuntu 24.04 x64 hosted ext-family storage and WSL v9fs, Python 3.12.3. Hosted runner results do not predict desktop latency. WSL 挂载卷不保证 50 ms 查询。

### Clock candidate · 时钟候选

[Run 52415178153](https://github.com/Zeruik/Kinet/actions/runs/52415178153) tested the portable candidate at 0c7702a on hosted Windows x64, Ubuntu x64 and Ubuntu ARM64. Each ran 88 targeted tests. Each installed 0.5.0, cancelled an upgrade, activated 0.6.0, migrated the pinned old demo, rolled back, verified the retained project and removed both slots. All three produced the same confirmed window SHA-256 `d053dd4136c2cf8fbf93c37a308d2598d6f02cbe96793c455b719eaa9496c205`. The Windows ARM job reports the Python platform separately. Only a win-arm64 interpreter counts as native Python.

三个托管环境的便携程序、旧工程迁移和回退检查通过。另行验证 Windows ARM 时须核对解释器架构。仅覆盖软件命令行，未验原生 ARM 图形、真实时钟或实体设备。

[Windows ARM64 CLI](https://github.com/Zeruik/Kinet/actions/runs/52415417687) also passed on native win-arm64 Python with identical ZIP, PYZ and window hashes. ARM64 graphics remain untested.
