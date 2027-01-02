# Kinet K77 · 旧记录只读预检 / Read-only recording preflight

For the installed CLI replace python3 -B -m kinet below with sh ./kinet.sh on Linux or .\kinet.cmd in Windows PowerShell. Use a verified file digest as the last argument, without the shell placeholder. On any nonzero exit discard all output, including earlier rows. Exit 3 reports interrupted output. Exit 2 includes bad inputs or ordinary file errors. A zero exit cannot prove downstream delivery.
安装后可用 Linux 的 sh ./kinet.sh 或 Windows PowerShell 的 .\kinet.cmd 替换源码命令前缀，末尾直接填写独立核验过的摘要。退出码 3 表示输出中断，2 包括输入或普通文件错误。非零退出须丢弃全部行。成功退出不证明接收方已收到。

TechABJ · 0.12.1 preview. Keep the original record and its independent SHA-256. No automatic migration.

0.12.1 预览候选。以下命令仅检查本地 kinet.recording/1 JSON 或固定列 CSV，不转换或覆盖原件。

Use Python 3.11+ from this checkout. For a small synthetic input, save the two-packet example in [FORMAT.md](FORMAT.md) as pulse.csv. Use a direct path to a regular file without links.

在源码根目录使用 Python 3.11 或以上版本。可将 [格式说明](FORMAT.md) 中的两条合成记录保存为 pulse.csv。用普通文件的直接路径。先执行预检。

```sh
python3 -B -m kinet inspect pulse.csv --preflight
```

Check the file_sha256 against an independently saved digest. Set FILE_SHA256 to that verified lowercase 64-character value. Never substitute source_id. Equivalent CSV and JSON can share a canonical ID and still have different file hashes.

先用独立保存的摘要核对 file_sha256，将核对过的 64 位小写十六进制值设为 FILE_SHA256。source_id 对应规范记录，同一记录的 CSV 与 JSON 文件摘要可能不同。摘要本身不能证明身份或数据许可。

```sh
python3 -B -m kinet replay pulse.csv --speed 0 --history kinet.history/1 "${FILE_SHA256:?verify file_sha256 first}"
```

- kinet.preflight/1 checks the whole recording without allocating frames or reading labels. The 20 Hz grid can exceed 80,000 frames even for 17 sparse packets. A false alignment.within_limit still permits raw replay. Regular inspect and alignment retain their cap.
- kinet.history/1 emits JSON lines in corrected capture order per sequence. Device source_ns, corrected t_ns and recorder received_ns have distinct meanings. Predictor visibility and delivery remain null. Arrival diagnostics are retrospective. Keep the original file.
- Invalid version, mismatched digest or invalid input exits 2. Unmatched filters also exit 2. Read the diagnostic. A declared stream with zero events differs from an undeclared stream. Older readers reject the new options. Do not automatically retry without the checks.
- 预检不生成对齐帧，不核验标注。即使仅有 17 条稀疏记录也可能超过 80,000 帧。若 alignment.within_limit 为 false，仍可回放历史原始事件。常规检查及对齐保留原上限。
- 每段按校正采集时间回放。source_ns 是设备计数，t_ns 为校正采集时间，received_ns 为记录端接收时间。预测端交付和实际可见时间仍为未知，迟到标记是事后诊断。请保留原件。
- 版本、摘要、输入有误或筛选无匹配时退出 2。请查看诊断，分清已声明但无记录与未声明。旧读端不接受新参数，禁止自动降级重试。

## Targeted checks / 专项复验

```sh
python3 -S -B -m unittest -v tests.test_history
```

The private candidate passed four focused tests on Debian x86_64 with CPython 3.13.5. The Linux launcher read synthetic 0.5.0 JSON and CSV, 17 rows each. No Windows, ARM, GUI or hardware claim.

在 Debian x86_64、CPython 3.13.5 上验证了四项新增测试。Linux 启动器成功读取 0.5.0 所写合成 JSON 和 CSV，各 17 行。Windows、ARM、图形和实机未验。

## Interrupted output / 输出中断

For preflight and versioned replay, exit 3 means the reader closed its pipe. Discard incomplete output and rerun against the original pinned bytes. A successful write alone gives no evidence of downstream persistence.

预检和版本化回放退出 3 表示接收管道关闭。请丢弃残缺输出，按原摘要重新读取。成功写出也不能证明下游已保存。

    python3 -S -B -m unittest -v tests.test_history_pipe

Checked on Debian x86_64 in buffered and unbuffered modes with synthetic CSV. No Windows or ARM claim.
已用合成 CSV 核对 Debian x86_64 的缓冲和无缓冲模式。Windows、ARM 待验。
