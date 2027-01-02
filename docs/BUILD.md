# Kinet 0.12.1 · Build, install and measure / 构建、安装与测量

Kinet by TechABJ © 2026 · zeruik@qq.com

## Preview qualification / 预览验收

Use a dedicated checkout and a fresh .work directory. Place the official 0.12.0 portable ZIP and its original lifecycle.py in .work/prior after independent verification. For the native trial also include the official 0.12.0 Windows x64 ZIP. Never reuse the old release directory. Use Node.js 22+ and the new manager for the transition.
请在独立副本中核验旧版清单。旧包与旧管理器置于 .work/prior，新旧安装槽位和清单分开。取消、错误摘要、升级、旧记录读回、回退与保留数据均须验证。

    python3 -ISB tools/build.py
    cp tools/lifecycle.py dist/
    python3 -ISB -X utf8 tools/desk_system_trial.py dist .work/prior .work/upgrade --previous 0.12.0

After assembling the Windows release below, run the same trial in a fresh output directory with --native. For x64 UI verification set KINET_BROWSER and add --browser. The previous 0.11.0 comparison remains available without --previous.
Windows 完成最终组装后换新验收目录，加 --native 验证独立运行包。x64 设置 KINET_BROWSER 并加 --browser。省略 --previous 仍可单独验证 0.11.0。

## Choose the portable package / 选择便携包

The portable release runs on CPython 3.11+ with its standard library. The desktop command also needs a local browser. The command-line and desktop launchers share the same application and make no package downloads. The standalone `.pyz` file needs Python too. If using the separate Windows runtime bundle, follow its own instructions.

便携包和独立 `.pyz` 文件都需要 CPython 3.11 或以上版本及标准库。桌面入口另需本机浏览器。命令行与桌面启动器共用完全相同的应用文件，不会在线下载依赖。含 Python 运行时的 Windows 包有独立使用说明。

### From a release / 从发布包安装

Place `kinet-0.12.1-portable.zip`, `install.py` and `SHA256SUMS` in the same trusted local folder. Keep the original file names. Before executing the installer, review it and compare both digests with the trusted release record. Matching hashes establish integrity relative to the manifest. Authenticity still depends on how you obtained the installer and manifest.

将上述三个文件放入同一个可信本地目录，保留原名。先检查安装脚本，运行下面第一行，把安装器和压缩包的 SHA-256 分别与可信发布记录比对，确认一致后再运行其余命令。校验和用于确认文件完整性，来源可信度仍需另行核实。

**Windows PowerShell**

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\install.py, .\kinet-0.12.1-portable.zip
py -3 -I -S -B -X utf8 .\install.py
.\install\kinet-0.12.1\kinet.cmd --version
.\install\kinet-0.12.1\kinet.cmd demo --out "kinet example"
.\install\kinet-0.12.1\kinet.cmd verify "kinet example"
.\install\kinet-0.12.1\Kinet-Desktop.cmd
```

**Linux**

```sh
sha256sum install.py kinet-0.12.1-portable.zip
python3 -I -S -B -X utf8 install.py
sh install/kinet-0.12.1/kinet.sh --version
sh install/kinet-0.12.1/kinet.sh demo --out "kinet example"
sh install/kinet-0.12.1/kinet.sh verify "kinet example"
sh install/kinet-0.12.1/Kinet-Desktop.sh
```

Use a fresh directory for each `demo`. Stop the server with Ctrl+C. The desktop launcher forwards `--no-browser` for manual opening of the local URL. Keep the session URL private. Windows wrappers require `py -3`. You can also run `python -I -S -B -X utf8 install/kinet-0.12.1/kinet.pyz --help` with the intended interpreter.

每次运行 `demo` 请选择新目录。按 Ctrl+C 停止本机服务。如需手动打开本地地址，可给桌面启动器加 `--no-browser`。请勿公开会话网址。Windows 启动器使用 `py -3`。也可指定 Python 解释器直接运行 `kinet.pyz`。

### Destination and recovery / 目标目录与恢复

- The default target is `install/kinet-0.12.1` under the current directory. To choose files explicitly, run `python3 -I -S -B install.py kinet-0.12.1-portable.zip --checksums SHA256SUMS --target "apps/Kinet 0.12.1"`. Use `py -3` on Windows.
- The installer checks the archive checksum before parsing, checks fixed file lists and CRCs at both ZIP levels and verifies the extracted bytes in a private staging directory. It accepts the original uncompressed release format only. It executes no archive code.
- Use a trusted directory with no concurrent writers. Inputs and destinations cannot traverse links, reparse points or `..`. The installer rejects multiply linked files. The package is bounded at 64 MiB.
- Repeating installation against identical files succeeds. If a target contains edits, other files or a different build, pick a different target. Keep generated data outside the installation. To uninstall, stop the application and remove only the dedicated version folder after checking its contents. There are no global settings or services to revert.

默认安装到当前目录下的 `install/kinet-0.12.1`。可用 `--target` 指定新目录。安装器先核对压缩包摘要，再检查外层与内层 ZIP 文件清单、CRC 和暂存文件内容，完成后将应用目录放到目标位置。请使用独占、可信、不含链接的本地目录。若已安装且内容完全相同，重复安装会返回成功。若有改动或其他文件，请另选目标保存原有内容。建议将用户数据另存，卸载时停止程序并核对专用安装目录后再移除。无需修改系统配置。

### Verified portable removal / 按清单卸载便携版

Keep the matching archive, manifest and installer. Stop Kinet and run
`python3 -I -S -B install.py --uninstall --target "install/kinet-0.12.1"`.
Use `py -3` on Windows. The explicit target must be an intact portable copy.
Modified, missing or linked files stop the operation. Additional project data
remain in place. This command does not remove the native Windows ZIP edition.

请保留匹配版本的原压缩包、摘要和安装器。停止 Kinet 后显式指定版本目录，
按上方命令卸载，Windows 将解释器换成 `py -3`。安装器只移除逐项校验相符的
便携程序，目录内额外数据默认保留。独立 Windows 运行时包使用独立文件清单。

## Build from reviewed source / 从已审查的源码构建

Run in the source root. On Linux replace `py -3` with `python3`.

```sh
py -3 -B -m unittest -v tests.test_packaging
py -3 -I -S -B -X utf8 tools/build.py
py -3 -I -S -B -X utf8 tools/install.py
py -3 -I -S -B -X utf8 dist/kinet-0.12.1.pyz --version
```

The builder replaces only four output names in `dist/`. It writes `kinet-0.12.1.pyz`, `kinet-0.12.1-portable.zip`, `install.py` and finally `SHA256SUMS`. Complete any additional release manifests after this step. Use `--out build/second` for a second independent build and compare the manifests. All archive paths come from a fixed list in `tools/install.py`. Entries have stable order, timestamps, file modes and line endings. Stored bytes avoid compressor-dependent differences. The inner application carries LICENSE and NOTICE, as does the outer portable archive. The release contains no bytecode cache, environment or user input by design.

在源码根目录执行以上命令，Linux 请将 `py -3` 换成 `python3`。构建器只更新上述四个输出名，最后写入摘要清单。在追加其他发布物的摘要之前完成构建。可用 `--out build/second` 再构建一次，比对两个目录中的 `SHA256SUMS`。构建只采用显式文件清单，统一顺序、时间戳、文件模式及换行，不依赖压缩库版本。应用和外层便携包均附带 LICENSE 与 NOTICE。

## Reproduce the benchmark / 重做性能测量

```sh
py -3 -B -m kinet benchmark
python3 -B -m kinet benchmark
```

Use the command for your host, or run the installed `kinet.cmd benchmark` or `sh kinet.sh benchmark`. The report is JSON with schema `kinet.benchmark/1`. Close unrelated workloads where practical, compare multiple runs on the same host and report Python version, load and the source digest alongside the numbers.

1. Generate four synthetic sequences of three seconds, seed 42. Canonical JSON is held in memory. Align to 20 Hz. The source SHA-256 covers the UTF-8 bytes.
2. Warm up once and report five measured durations plus their median. `parse_align_frames` counts aligned frames per second, including JSON decoding, validation, normalization and causal sampling. `immediate_events` counts pre-normalized events consumed by the replay iterator at speed zero, excluding file and terminal output.
3. For `paced_replay`, replay the first second of the first sequence at 1× using actual sleep. Measure each yield with `perf_counter_ns` against its expected offset from the first event. Report the absolute scheduling error, including call overhead, and count early yields separately. These figures exclude browser rendering.
4. For `software_predict`, fit and convert the model and load the software adapter before timing. Warm up with the first valid held-out window. Time 200 validated predictions on that same window, checking identical results outside the timed region. Latency percentiles use nearest ranks and microseconds.
5. Trace a separate parse-and-align call with `tracemalloc`. This measures peak traced Python allocations during that call. The input string already exists. Process RSS, the interpreter, browser memory and other native allocations have different scopes. If tracing was already active, Kinet leaves it alone and reports a null peak with a reason.

使用适合本机的命令。报告以 JSON 输出。固定种子 42，生成四条各三秒的合成序列，按 20 Hz 对齐。吞吐量统计预热后五次调用耗时的中位数。回放分为零等待事件消费和第一条序列首秒的真实 1 倍速调度，后者记录绝对调度误差及提前交付次数。软件推理在载入模型后重复使用首个留出窗口，计时 200 次。P50、P95 使用最近秩法。内存单独采样，仅记录解析与对齐期间 Python 追踪到的分配峰值，完整进程和浏览器内存另计。

### Example measurements / 单次实测示例

One CLI run per environment on a shared development host, using the commands above. Both runs produced 1,604 events and 244 frames from 361,011 JSON bytes. Source SHA-256 was `545f3bbcfd98bed87b46d9fb0241b858b09f295d5341fe99ef76ff96e8db24b7`. Each paced run yielded 136 events over a 1,000 ms schedule with zero observed early deliveries.

| Measurement / 指标 | Windows CPython 3.12.10 | Linux WSL2 CPython 3.12.3 |
|---|---:|---:|
| Parse + align / 解析对齐 (frames/s) | 3,578.65 | 5,627.11 |
| Unpaced replay / 零等待回放 (events/s) | 670,764.86 | 1,498,888.92 |
| Absolute schedule error / 调度绝对误差 P50 (µs) | 346.827 | 143.557 |
| Absolute schedule error / 调度绝对误差 P95 (µs) | 649.361 | 204.343 |
| Software inference / 软件推理 P95 (µs) | 117.100 | 118.646 |
| Traced peak / 追踪分配峰值 (bytes) | 3,099,934 | 3,099,942 |

Scheduling, virtualization and host load affect these figures. Neither sample establishes a real-time guarantee, a platform ranking or a device result. The synthetic workload does not exercise sensors, actuators or accelerators.

以上为同一开发主机上 Windows 与独立 WSL2 Linux 环境的各一次命令行测量。调度、虚拟化和主机负载都会影响结果。请勿据此承诺实时性能、排名系统或推断实体硬件表现。

## Windows path and runtime notes / Windows 路径及独立运行包

For ordinary folders, use the Windows commands above. Long local destinations are normalized only by the installer. The traditional `.cmd` wrapper may fail beyond 260 characters. Prefer a shorter destination or run the extended absolute application path printed by the installer directly.

```powershell
$app = Read-Host 'Paste the full extended path to kinet.pyz'
py -3 -I -S -B -X utf8 "$app" --version
py -3 -I -S -B -X utf8 "$app" desktop
```

Windows 安装脚本可处理本地长路径。批处理入口仍受系统路径限制。可改用较短目录，或粘贴安装器提示的带扩展前缀的完整应用文件名，按上方命令启动。无需改动系统策略。

The [standalone Windows instructions](../tools/windows/START.md) apply to the x64 archive. The [inventory](../SBOM.md) gives the original URLs and both hashes. Place the two reviewed CPython inputs under `.work/vendor/` with their original filenames. Use a trusted local MinGW-w64 compiler targeting x86_64-w64-mingw32, plus windres and objdump. The following builds run offline. Use fresh demo and comparison folders.

```powershell
py -3 -I -S -B -X utf8 tools/windows.py
py -3 -I -S -B -X utf8 dist/kinet-0.12.1.pyz demo -o .work/official-demo
py -3 -I -S -B tools/sequence_trial.py .work/sdk-fixture kinet-0.7.0.pyz
py -3 -I -S -B -X utf8 tools/release_assets.py --demo .work/official-demo --fixture .work/sdk-fixture/base
py -3 -I -S -B -X utf8 tools/windows.py --out .work/second-build
py -3 -I -S -B -X utf8 tools/release_assets.py --out .work/second-build --demo .work/official-demo --fixture .work/sdk-fixture/base
Compare-Object (Get-Content dist/SHA256SUMS) (Get-Content .work/second-build/SHA256SUMS)
```

Historical build results only. Revalidate this candidate separately. 以下为旧版记录，新候选须另验。

The native builder regenerates portable artifacts first. Finish the demo and inventory last. The Windows build used GCC 16.2.0, CPython 3.12.10 and zlib 1.3.1. Two native ZIP builds with the same tools matched. Windows and Linux builds of the stored portable payload, installer and zipapp also matched. Different compilers and compressors may produce different native bytes. The x64 bundle includes unmodified CPython 3.14.11, a copy of its SPDX document, its notices and two unsigned Kinet launchers.

原生构建先重建便携包。最后组装演示、物料清单与汇总摘要。用同一套工具重复构建的 Windows 独立包摘要一致。便携应用、安装器和便携压缩包在 Windows 与 Linux 之间逐字节一致。请保留官方运行时许可与上游清单。原生包解压至独立目录，卸载前先停止程序并逐项核实内部清单，用户工程应独立保留。

For 0.12.1, use a fresh demo directory when producing a new release. The final assembly also includes lifecycle.py. See [upgrade and rollback](RUNTIME.md).
新版最终组装另含 lifecycle.py。请使用空的演示目录生成新版发布物。

For the complete assembly above place the pinned [0.7.0 PYZ](https://github.com/Zeruik/Kinet/releases/download/v0.7.0/kinet-0.7.0.pyz) in the source root and use Node.js 22+. The trial checks the producer digest. The SDK packer accepts only four exact synthetic checkpoint hashes. Test the extracted bytes with `python -I -S -B tools/sdk_trial.py .work/sdk-check .work/sdk-fixture/base dist/kinet-0.12.1-sdk.zip`.
