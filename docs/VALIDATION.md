# Kinet 0.11.0 · Validation record / 实测记录

[Candidate d4afd60 · hosted checks](https://github.com/Zeruik/Kinet/actions/runs/52441865078) exercised 215 tests each on Windows and Linux x64 and ARM64. All four produced portable SHA-256 c63a893b5849ab4a441f09341b61a78115aa4b79e32c64a86e1a1929cff0f614. Both hosted x64 browsers imported, corrected, saved and restored a synthetic CSV. The Python receiver verified the three downloaded files. The Windows x64 standalone ZIP also passed a local CLI installation cycle with 0.10.0. Unknown confirmation and later changes left earlier features unchanged.

四平台使用 0.10.0 实包验证安装取消、升级、回退、重新启用、卸载和数据保留。温湿度模板只处理固定偏移与误差，时钟重置应另起一批。原始 31 行合成记录产生 9 条特征，示例参数改变后产生 10 条。旧 Python 和 Node SDK 可读候选研究表 5/24，拒绝改名的温湿度文件。本地 Edge 空白页退出原因未明，未测 ARM64 图形和真实设备。

## Kinet 0.2.0 · Validation record / 实测记录

[0.2.0 additions / 本版新增](RUNTIME.md) · Earlier 0.1.0 evidence is retained below. / 历史结果按原版本保留。

## 0.2.0 · 2026-12-28

On the development host both Windows and unprivileged Ubuntu WSL ran 138 tests. The installed x64 application ran in a new headless Edge profile with GPU disabled. The full flow made 65 local page requests and the archive flow made 24. Both passed with zero off-origin page requests and no uncaught script errors. The [archive query](images/archive.png) and [subject grouping](images/grouping.png) views were captured from this run. A second isolated Windows root used the public 0.1.0 portable download and the new portable build. Install, activate, migrate a copy of the old demo, rollback and removal preserved the original recording bytes. No OS reboot, power-loss or signed-update result is implied.

新时钟图最初继承了绝对定位，挡住顶部导航。简单覆盖样式受选择器优先级影响，复测仍失败。明确排除该画布后，重新点选时钟、切换语言、缩放和返回回放均通过。历史下载检查首次误把转义符当成换行，检查实际文件为四行后修复。标注进程确认写入后直接退出，新进程恢复成功。刷新失败时文件可能已写入，后续冲突会阻止覆盖，需重新打开确认。

The two-run fixture has 8,020 + 1,490 events. In the synthetic clean trial at +250 ppm, 211 of 241 events qualified with 95,757 ns absolute error p95. With no anchors all 241 were unknown. The outage scenario yielded 151 qualified events and p95 of 64,407 ns. Different coverage prevents a direct accuracy ranking. The [offline counterexample](../examples/causal.csv) distinguishes a 4° persistence error from the leaked 0° result. These are fixture checks only. The 32-batch capacity target, hardware clocks, RSS ceiling, GPU and energy remain unverified.

## 0.1.0 · 2026-12-27 · TechABJ · [Release checks](RELEASE.md) · [Reproduction guide](GUIDE.md)

## What ran / 已验证的路径

| Environment | Evidence | Scope |
|---|---|---|
| Windows 11 x64, build 26300, standard user | CPython 3.12.10, portable install, native launchers with embedded CPython 3.14.11 | Real files, desktop service, command line, isolated Edge 158.0.4370.61 |
| Ubuntu 24.04.5 LTS x86-64 on WSL2 | Linux CPython 3.12.3, unprivileged account, portable install, shell launcher, CLI and server | Linux executed the workload. A Windows Edge instance exercised the Linux server through loopback. Files were on a mounted workspace. |
| Source-level regression | 75 tests passed on each of the two 3.12 interpreters | Includes deliberate bad inputs, split leakage, independent numerical checks, HTTP, install and recovery. See [tests](../tests/). |

Windows 普通用户与独立 Linux 非 root 用户均完成命令行、真实文件和安装后验收。跨系统浏览器检查使用 Linux 服务与 Windows Edge。两个环境共享物理主机。这里没有原生 Linux 图形桌面、整机重启或真实传感器结论。

### Reproduce the data path / 复算数据

From a fresh checkout use `python3 -B -m unittest discover -s tests -q` and follow [the walkthrough](GUIDE.md). On Windows use `py -3`. Run `demo -o first-run` once in a new directory and `verify first-run` in each environment. The 13 commands in the guide were exercised using the installed portable application. The default demonstration uses seed 42 and ten six-second sequences. Windows and Linux verified all nine generated artifacts, including the inspection window and its offline prediction.

默认录制含 8,020 条事件，按 20 Hz 对齐后为 1,210 帧。规范 JSON 与 CSV 的 SHA-256 分别为

```text
72cf526d2d681fb499b0794959281c08071f6de89bc9962046e410688a28adf5  recording.json
677709b0601c00c2fcb71b8be2c9edddfa53d2ee9d38802a73ca5aa120db994f  recording.csv
```

A useful diagnostic is S001 at 2.050 seconds. The IMU sample age is 37.53288 ms, past the 35 ms limit. An input window containing that gap is rejected. Training used 757 valid windows, testing used 187 from S005 and S006 and 186 candidates were skipped. RMSE was 1.237 mm for ridge regression and 45.014 mm for constant velocity. A separate 2 × 1 s fixture reversed the ranking. [Model contract, reproduction and limits](LEARNING.md).

在 S001 的 2.050 秒处，IMU 观测已过期。含缺口的窗口被剔除。训练与测试按完整轨迹划分。短序列的反例、样本相关性和部署模型误差均保留在[学习记录](LEARNING.md)。默认样例与[独立八字轨迹](../examples/)使用已知时钟参数。由此得到的对齐结果不能估算未知设备之间的同步精度。

### What was clicked / 交互验收

The [browser harness](../tools/ui-smoke.mjs) launches a separate browser process, uses the debugging pipe with a disposable profile and sends mouse and keyboard input. It checks the DOM, screenshots, process termination and downloaded bytes. The browser ran headless with GPU acceleration disabled. It did not open a personal browser profile. Set `KINET_BROWSER` to a trusted installed Chromium executable and `KINET_PYTHON` to the chosen interpreter. Node 22+ is used only for these checks.

```sh
node tools/ui-smoke.mjs install/kinet-0.1.0/kinet.pyz full
node tools/ui-smoke.mjs install/kinet-0.1.0/kinet.pyz profile
node tools/ui-smoke.mjs install/kinet-0.1.0/kinet.pyz site
```

On Windows the first argument can be `install/kinet-0.1.0-windows-x64/Kinet-Desktop.exe`. Each full session against the installed Windows native launcher and the installed Linux service observed 56 page requests, all local, and no uncaught script errors. Checks include switching language, narrow and laptop layouts, playback, seeking, frame stepping, filtering and inspection, annotation export and reload, bad input recovery, cancellation, CSV and JSON imports, training, rejection of an altered model, inference, reload and a confirmed clean stop. The [site](index.html) was also opened locally, including its gallery, language switch and download navigation.

实际测试使用无头浏览器独立用户目录和真实鼠标键盘事件。保存与重载会比对下载字节。网页网络禁用后，已载入的时间轴仍能逐帧浏览，导出因无法访问本机服务而失败。恢复网络后再次导出得到相同字节。此项只切换浏览器网络模拟，没有修改操作系统网络。

[Replay](images/replay-labeled.png) · [中文回放](images/replay-labeled-zh.png) · [Dataset](images/dataset.png) · [Learning](images/learning.png) · [Inference](images/deployment.png)

## Single-run measurements / 单次测量

The [CLI method and numbers](BUILD.md) include parsing, alignment, unpaced throughput, traced Python allocations, inference and paced replay. Scheduling error p95 was 649.361 µs on Windows and 204.343 µs on Linux, with no observed early deliveries. Timing is host- and load-dependent.

The installed Windows x64 client served its first local asset after 814.49 ms. A new browser and the stream inspector were ready after 1,915.68 ms in that run. [Recorded measurements](evidence/windows-ui.json) use 1× playback and 1,280 × 720 CSS pixels.

| Emulated pixel ratio | Timeline updates/s | Gap p95 (ms) | Step to DOM readback p95 (ms) | Renderer tasks (ms) |
|---:|---:|---:|---:|---:|
| 1 | 20.01 | 51.0 | 4.961 | 192.16 |
| 1.5 | 20.01 | 51.3 | 4.065 | 221.41 |
| 2 | 20.01 | 50.9 | 5.360 | 265.58 |

每个比例采样 49 次时间变化，另测 20 次逐帧输入到 DOM 读回。浏览器统计为界面更新与任务耗时，显示器刷新、输入到实际发光、整机 CPU、独立显存和功耗均待测。未更改主机 DPI。未进行显卡厂商间排名。详见[图形路线](GRAPHICS.md)。

## Issue history and recovery / 失败、修正与剩余问题

| Observed / 发现 | Action and evidence / 处理与复核 |
|---|---|
| A coarse Windows clock affected paced replay. | Use a high-resolution monotonic counter and recheck the deadline after waiting. Count early yields. Real-time guarantees remain out of scope. |
| A failed import left stale feedback. A seek could display the previous prediction. Fast sequence changes could race. | Clear feedback and invalidate predictions, block overlapping transitions, then repeat failure, seeking, filtering and inference in Edge. |
| A stopped session could leave UI code reading an absent view. | Check the confirmation and application exit code. Both cancel and confirmed stop ran on the installed copies. |
| A mounted Linux directory refused a chmod after creation. | Create files with explicit modes and use `sh` for the shell wrapper. Repeat with an unprivileged account. |
| A Windows path beyond 260 characters broke the command wrapper. | Extended absolute paths worked with the portable installer and direct Python entry at over 320 characters. Use a shorter directory for `.cmd`. No system policy was changed. |
| An early site check raced the language initialization. | Wait for document completion, the populated image and language handler before exercising the controls. Retested desktop and 390 px width. |
| An early rejection of a POST could reset the connection before the client received the error. | Reproduced once in 400 Windows requests. Send the rejection first, then half-close and discard a single bounded read. All 400 responses on each OS returned their expected 403 or 413 after the fix. The regression suite includes an additional 24-request check. |
| Import and install can fail halfway. | The working session survives invalid imports. Installation checks the full archive first, stages locally and tests interruptions. Verified removal retains extra project data. Forced power loss and a full system disk remain untested. |

旧问题修复后仍保留记录。当前 16 MiB 输入上限、内存工作集、无自动保存、启动器长路径限制、无自动更新和无项目签名均需用户知悉。退出前请导出标注。暂未验收跨版本系统安装、真实显示会话、系统重启、Windows 10、ARM64、macOS、移动设备或任何实体设备。后续按[平台矩阵](PLATFORMS.md)和[施工书](MASTER-PLAN.md)分别验证。

## Published 0.1.0 / 0.1.0 发布结果

The first tag points at [ff49efc](https://github.com/Zeruik/Kinet/commit/ff49efc27e74335e89ec3ec1015b1d3f5d76050a). The [public verification run](https://github.com/Zeruik/Kinet/actions/runs/52116785586) passed on both hosted runners. Ubuntu 24.04 used Chrome 158.0.8127.88 and Windows Server 2025 used Chrome 159.0.8154.59. Each system ran the 75-test suite, installed a fresh portable copy, regenerated and verified the demo, passed 56 local browser requests without an uncaught error and removed the verified installation while preserving the demo. Chrome ran headless on each OS. X11, Wayland and separate physical monitors require their own checks.

从[发布页](https://github.com/Zeruik/Kinet/releases/tag/v0.1.0)匿名下载 7 份资产，逐份比对本地发布文件与远端 SHA-256。全新中文空格路径安装后，独立 Windows 包、便携安装与单文件入口各复算 9 项演示数据。按清单卸载后额外放入的数据文件仍在。GitHub Pages 的[部署](https://github.com/Zeruik/Kinet/actions/runs/52117094470)完成后检查[公开站点](https://zeruik.github.io/Kinet/)，首页、脚本、样式与 6 张图片逐字节一致。

## Published 0.2.0 / 0.2.0 发布结果

[Release](https://github.com/Zeruik/Kinet/releases/tag/v0.2.0) at 39d84a6 passed
[hosted verification](https://github.com/Zeruik/Kinet/actions/runs/52195095309)
on Ubuntu 24.04 and Windows Server 2025. Each ran 138 tests, both headless
Chrome workflows and uninstall. The eight anonymous downloads matched the
local release bytes and GitHub SHA-256 digests. All nine public site images
matched their sources. Kinet packages are unsigned.

Windows 中文空格路径全新安装后，公开下载的便携安装版、PYZ 和 x64 独立版分别复算 9 项示例。卸载保留额外用户文件。另用公开 0.1.0 和本地 0.2.0 发布构建验证离线升级、演示数据迁移、回退和卸载。以上均为合成数据，未连接实体设备。

### K08 archive queries / 归档查询

Windows development host, 9,510 synthetic events, one warm-up and 20 seeded
one-second reception windows. Each result matched an independently sorted
event list. File bytes include receipts and any index. Timings depend on
concurrent host load. These are synchronous query times, not replay latency.

| Storage | Bytes | Ingest events/s | Median ms | p95 ms |
|---|---:|---:|---:|---:|
| Raw scan | 2266189 | 6905.1 | 637.60 | 1974.40 |
| Raw indexed | 2268844 | 7466.3 | 83.43 | 185.43 |
| zlib indexed | 433161 | 3882.5 | 90.83 | 146.65 |

压缩索引占原始索引版约 19.1%，写入变慢。三个方案均未达到查询 p95 低于 50 ms 的目标。原始数据和因果语义不变。

Run `python -I -B -S tools/archive_trial.py` from the repository in a separate
process. The probe repeats two synthetic recordings under different run IDs,
writes all runs, then queries the first sequence of up to 20 runs. It alternates
the two implementations in each pair. The experimental LRU keeps two decoded
blocks keyed by full stored bytes and metadata. It copies events on return,
mutates returned flags and units and checks subsequent queries against the
reference. Hits and misses count block lookups including warm-up. The p95
estimate uses rank 19 of 20 per mode.

| Runs | Events | Original median / p95 ms | LRU median / p95 ms | Hits / misses |
|---:|---:|---:|---:|---:|
| 2 | 9510 | 102.81 / 246.58 | 41.65 / 76.63 | 16 / 2 |
| 8 | 38040 | 84.96 / 240.96 | 96.63 / 276.69 | 2 / 19 |
| 32 | 152160 | 52.66 / 110.03 | 62.07 / 171.35 | 1 / 17 |

两批次频繁复用时受益，跨批次切换时两组 p95 均退化。仅比较同一行的配对实验。
样本量小，存在空窗口，32 批次仅检索前 20 批，重复录制不能代表独立真实轨迹。
未测峰值内存。缓存只存在于实验进程，未进入发布版。

## Development · Archive storage / 档案存储

[25161d6 verification](https://github.com/Zeruik/Kinet/actions/runs/52200560291)
ran 150 tests each on Windows Server 2025, Ubuntu 24.04 x64 and Ubuntu ARM64.
Both x64 Chrome storage sessions made 20 local requests each with no external
requests or script errors. The ARM job exercised the storage tests without a GUI.
The previous storage benchmark remains reproducible and no longer runs on each push.

本机 Windows 和非 root WSL 分别安装开发包后使用独立 Edge 无头会话，最终各
22 和 25 个本地请求。预览取消未创建目标。确认后比较三个文件摘要，复查时
不再提供覆盖按钮。首次 Windows 编写期间发现停止请求分支重复，运行前已修正。
首次 WSL 界面复制因禁止覆盖重命名不受支持而回滚，兼容路径复测成功。
正式 0.2.0 PYZ 深检两个副本，均为 1490 条事件、15 块、已封存、索引已验证。
卸载两个复测安装后副本保留。独立测试注入容量不足、同步失败、写入途中取消、
目标抢占、回执发布失败、来源变化及副本索引损坏。未操作真实设备。
未实测真正跨盘、断电恢复或原生 Linux 桌面。

## 0.2.3 · Release checks / 版本验收

Two Windows builds produced identical hashes for all seven files listed in
SHA256SUMS. The installed x64 launcher ran the English storage preview,
cancelled, created a copy in Chinese and verified the files on recheck.
All 23 requests stayed local. The 0.2.1 native CLI reproduced the nine files
from the 0.2.0 CLI. Both the Windows and non-root WSL lifecycle runs installed
the previous public portable ZIP and the new one, activated 0.2.1, migrated
a 0.1.0 synthetic demo, rolled back to 0.2.0 and removed both programs while
retaining the recording. [Scope and limitations](COPY.md).

两个系统均未自动迁移原档。对照使用已回下载的旧包，升级与回退在项目内的
独立目录中进行。未测试真实跨卷、系统断电、原生 Linux 桌面或真实传感器。
[正式标签对应的提交](https://github.com/Zeruik/Kinet/commits/v0.2.1/)可核对构建来源。

The independent non-root WSL build matched the Windows PYZ, portable ZIP and
install.py byte for byte. The local Windows suite passed 150 tests.

## Synthetic timing review, development build

Windows installed PYZ and nonroot Ubuntu WSL installed PYZ, both driven by Windows Edge 158 headless, each completed 27 local requests without off-origin requests or reported browser errors. Invalid CSV preserved the active interval and input digest. The edited subject map grouped F01 and F02. The three downloads and original template matched across systems byte for byte. Independent [readback](QUALITY.md) passed including a separate Linux invocation. Stop cancellation and clean shutdown passed. Earlier attempts reached download but asserted a hidden stream after labeling. Returning to replay alone still left Labels selected. The driver now explicitly selects Streams before the cancellation check. Existing WSL configuration warning left unchanged. No external client or hardware validation.

## 0.2.2 · Candidate acceptance / 候选验收

A fresh Windows x64 Desktop ZIP extraction and an installed nonroot Ubuntu WSL portable app both passed the [exercise](QUALITY.md) using Windows Edge 158 headless. Kinet starts with a built-in simulation. Each run used a clean browser profile and imported the CSV without existing labels, group maps or journals. Both recorded 27 local requests, zero external requests and no browser errors. Malformed CSV was rejected without losing the interval. The source digest stayed unchanged. Stop cancellation and clean shutdown passed. Independent readers checked 298 packets and 81 ticks, the probe and the fixed angle example.

Windows 与 WSL 分别从已公开且核验的 0.2.1 便携包升级，激活 0.2.2，显式复制既有合成演示项目，回滚后实际启动 0.2.1。卸载两个版本后仍保留与原录制逐字节一致的项目。此处仅验证软件和离线文件。没有外部客户端、原生 Linux 桌面或实体传感器验收。

## K09 / Repeated recovery

Public 0.2.2 reproduced the regression with seed 750, two half-second sequences and 17-packet blocks. Removing the last eight bytes left 139 verified events and 316 ignored bytes. A second recovery erased the reason and reset the ignored count to zero. The development reader preserved both on the same recovered copy. The original 0.2.2 reader also deeply verified and queried both new 840-event prefixes. [Procedure and limits](CHECKPOINTS.md).

## 0.2.3 · Adoption checks / 采用验证

[Paired measurements](CHECKPOINTS.md) used installed portable builds on Windows and nonroot WSL. The public 0.2.2 PYZ verified both 4,280-event archives, extracted the sealed recording with identical source hash and queried 1,070 events from the last recovered sequence. Both hosts installed and activated the old package and candidate, copied an old synthetic demo, rolled back, ran 0.2.2 and retained identical recording bytes after both removals. The Windows native browser exercise covered timeline navigation, group import, run switching, cancellation and shutdown in 24 local requests with no browser errors.

真实 Windows 临时目录写权限拒绝返回退出码 2、零回执、无新目录，测试目录权限已复原。首次断言误查系统英文错误，按程序实际脱敏错误码 13 修正后复验。WSL 挂载卷未强制执行目录模式。同步中途权限异常使用故障注入。没有修改全局配置，未触碰硬件。

## 0.3.0 · Delivery boundary / 交付边界

On Windows x64 and unprivileged Ubuntu WSL, installed portable builds ran [the pipe trial](DELIVERY.md) and [the queue comparison](PREDICTOR.md) against the previously verified public 0.2.3 pyz. Four cutoff batches delivered 367 unique events out of 401, excluding 34 missing or unknown deliveries. Seven exact retries produced no extra inputs. The public reader verified new fixed-block data. Corresponding archive files matched byte for byte. The portable ZIP, installer and pyz matched across Windows and Linux builds.

The first upgrade failed when 0.2.3 fell off the dataset producer allowlist. Restoring that explicit version fixed migration without relaxing field validation. Both hosts activated 0.2.3 then 0.3.0, copied and verified the older demo, rolled back, ran 0.2.3, removed both slots and retained identical recording bytes. The Windows standalone build verified 8,020 events and 1,210 frames. A fresh headless Edge profile exercised both languages, failed import recovery, labels, playback, training and shutdown in 65 local requests with zero browser errors. The site preview passed 22 local requests.

首轮升级的旧版数据集兼容错误已保留回归用例。两端实测使用同一台主机的合成数据。未验证恶意进程隔离、硬实时、原生 Linux 图形桌面、实体设备或物理断电。独立托管环境以匹配提交的 CI 日志为准。

## 0.4.0 · Local delivery inbox / 本地收件箱

On Windows x64 the installed [reconciliation trial](../tools/reconcile_trial.py) excluded five unknowns from 138 synthetic events, delivered 133 unique events and reconciled three retries. The final receipt was `bda1062a8270487af81ca389fa450b0c9b448e43e43fe602819f1739e8e4367e`. A lost stdout reply, cancellation, a future input and a conflict were checked. No duplicate was counted. The 0.3.0 reader inspected the new fixed-block archive. Both archive trees were byte-identical. A separate queue test delivered 367 of 401 events. Seven repeated records added none.

Windows activated 0.3.0 then 0.4.0, migrated a copy, rolled back and removed both slots with recording bytes intact. The standalone launcher verified nine files with 8,020 events and 1,210 frames. Headless Edge exercised both languages, error recovery, playback, labels, training and shutdown (65 local requests) and the local site (22). No browser errors. The local WSL virtual disk path was unavailable on this attempt. Check the exact commit in hosted CI for independent Ubuntu results. ARM desktop, native Linux desktop, hardware and physical power cuts remain unverified.

预装后以 SDK 和独立 CLI 核对三批，模拟回执丢失、取消及未来数据拒绝，重试无重复。沿用 [K15 原始耗时](INBOX-STREAM.md)，Windows 小样本改善，WSL 无稳定收益。没有重跑大规模耐久实验或推断跨平台加速。

## 0.5.0 · SenML exchange / 数据交换

The Windows x64 portable installation and standalone CLI ran the [SenML walkthrough](SENML.md). The Python SDK and native executable emitted identical early SenML bytes. Two temperature, two relative humidity and eight acceleration readings round-tripped. Four windows returned 1, 4, 2 and 3 rows, excluding two unknown deliveries. All predictor commands rejected missing and incorrect pins. Changing the delivery evidence for sample 11 without changing the measurements had exposed two extra rows in the earlier unpinned preview. The release now requires an independent pin on replay, IMU and window output.

A separate Node implementation checked five numeric probes and all twelve room records. Changing future and unknown values with updated evidence preserved the early window digest `934ea2461f0344d058628827d2cf7409fa0541cd77b585747cfb4c332ba8b247`. Truncated input, stale source binding and a substituted log failed without output. The public 0.4.0 reader verified both visible IMU pairs in the archive at 24 ms. The standalone demo verified nine files, 8,020 events and 1,210 frames.

Windows installed 0.4.0 then 0.5.0 in separate slots, migrated a copy, rolled back to 0.4.0 and removed both slots. The retained recording matched the original bytes. The local browser launch was initially deferred for low memory. See the matching workflow for independent browser, Ubuntu and ARM64 checks. ARM64 GUI and physical device tests remain open.

Windows 已安装包实测 12 条合成测量，2 条交付未知未进入预测。温湿度和加速度由独立定点读写器复核。旧版可深读 IMU 投影档案。迁移与卸载均保留原始记录。数据为合成，范围限于有界 JSON 数值子集，未作第三方产品认证。

## 0.6.0 · Cross-clock windows

[Clock example](CLOCK-WINDOW.md) · [Prior targeted matrix](PLATFORMS.md). The full workflow binds each revision to its portable checksums and synthetic window. Windows x64 standalone verified 8020 events, 1210 frames and nine demo files. Native ARM64 GUI and physical clock calibration remain open.

K26 · Run tools/history_trial.py with the generated even directory and an installed kinet.pyz. Checks truncated cache rejection, existing destination protection, earlier decision recovery and full vs resumed byte equality. Use a fresh trial directory each time.

K30 · Windows x64 isolated extraction, synthetic only. The SDK walkthrough took 1384 ms to process and audit three cuts and 917 ms on restart through cut four. Lookup took 158–390 ms and audit 329 ms. These are single wall-clock observations including process startup, with normal OS caching. All 14 extracted files remained unchanged. The store occupied 24576 logical bytes. See the pinned CI logs for platform-specific timings and Linux maximum child RSS. No ARM GUI or hardware timing claim.
