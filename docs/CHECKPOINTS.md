# 停流前确认与恢复 / Confirming a stream before idle

Development branch only. Build a fresh application from this checkout. The development PYZ retains the 0.2.2 base name. The public 0.2.2 application reads these archives but does not implement the new input option.
仅开发分支提供。请从此分支构建。开发包沿用基线文件名，已发布的 0.2.2 能读档，不能识别新选项。

## Producer / 写入端

Use `archive ingest NEW_DIRECTORY --receipts` with a binary NDJSON producer. Between a run's first packet and its end, send the following line and flush the pipe. Read one complete UTF-8 JSON response before proceeding. Keep IDs strictly increasing across the entire input, from 1 to 9007199254740991. Compare id, run_id and counts. Save the receipt outside the archive.

使用双向管道启动上述命令。在当前段至少写入一条事件后、结束前插入下行数据并刷新管道。每发一个检查点，先读回完整一行，再继续写入。整个输入的整数编号须严格递增。逐项核对编号、段名、累计数量并在档案外另存回执。

```json
{"kind":"checkpoint","schema":"kinet.checkpoint/1","id":1}
```

- `kinet.receipt/1` returns the request ID, run_id, run_events, cumulative events and blocks, and the receipt digest of the latest synchronized prefix. Identical packet retries do not increase counts. A checkpoint without new data can repeat the digest. IDs correlate responses and are not archive entries.
- 回执中的 run_events 是本段计数，events 和 blocks 为全档累计。重复包不计数。无新包时摘要可重复。编号用于匹配请求，不写进档案。载荷与日志完成同步后才返回，索引是可重建的缓存。
- Close each run explicitly with `{"kind":"end"}`. At EOF the final line is the archive summary. Check process exit too. Without the option the existing output stays unchanged. SDK callers can provide `archive.ingest(..., on_checkpoint=callback)`. A failed callback aborts sealing. An unanswered request can still be durable. Compare saved digests to the verified ledger before deciding what is missing.
- 结束段后应关闭输入并检查汇总行和退出码。断线时可能已落盘而未收到回执，需比对已核验日志。250 ms 阈值由下一次追加触发，静默前请主动确认。不得在当前段内将时钟倒退当作新包。重置时结束旧段，以新 run_id 和明确时钟元数据开启下一段。此处不自动推断跨段时间。
- After stopping the writer use `archive recover ORIGINAL -o NEW`, then `archive inspect NEW --deep`. Only sealed runs support extract. Use `archive query NEW RUN SEQUENCE --clock received` for a partial run. Keep the original. Repeating recovery on a fully verified recovery copy preserves the original loss report. Earlier erased history cannot be inferred.
- 保留原档。对新目录做恢复和深度校验。未结束的段仅查询已核验前缀，查询时注意默认上限 100。只有段结束回执齐全时才能提取完整录制。重复恢复保留首次损失报告，无法推断此前已被抹去的信息。

## Reproduce / 复验

From the repo root with Python 3.12, use fresh directories. The tool kills only its own recorder process. No devices or network.
从仓库根目录运行，使用新目录。工具仅终止自行启动的录制子进程。

```sh
python -I -S -B tools/build.py --out .work/trial-build
python -I -S -B tools/stop_trial.py .work/trial-build/kinet-0.2.2.pyz .work/open-tail
python -I -S -B tools/stop_trial.py .work/trial-build/kinet-0.2.2.pyz .work/confirmed --checkpoint-tail
python -I -S -B tools/stop_trial.py .work/trial-build/kinet-0.2.2.pyz .work/series --checkpoint-tail --segments 12
```

[Samples / 原始时延样本](evidence/checkpoints.json). Each process receives 0.5 s epochs of encoder, IMU, grayscale vision and telemetry. IMU #25 is omitted upstream and #9 delayed by 75 ms each epoch. IDs and clocks restart at each declared boundary. Source omissions are outside the sent count. The last run has no end. After 320 ms idle, terminate the process, verify recovery, corrupt and rebuild the index twice, extract and replay the first run and compare both orderings of the final prefix.

每段合成采集 0.5 秒，每 8 包确认一次。每段上游主动省略 IMU 编号 25，编号 9 额外延迟 75 ms。丢失率只以实际发送包为分母。末段不写结束记录，静默 320 ms 后终止子进程。每种条件一次，两个环境共用同一办公本及同一卷，WSL 为挂载盘。数据不足以承诺长期稳定性、物理断电安全或真实硬件性能。

| Host / 场景 | Sent → recovered | Warm p50 / p95 ms | Recovery ms | Peak resident bytes |
|---|---:|---:|---:|---:|
| Windows 11, open tail | 140 → 134 | 1.71 / 2.69 | 48.62 | 22040576 |
| Windows 11, confirmed | 140 → 140 | 2.01 / 2.86 | 56.53 | 22585344 |
| Windows 11, 12 epochs | 840 → 840 | 2.19 / 4.05 | 361.29 | 22704128 |
| Ubuntu WSL, open tail | 140 → 134 | 5.64 / 26.24 | 127.39 | 23486464 |
| Ubuntu WSL, confirmed | 140 → 140 | 5.09 / 12.52 | 192.23 | 23515136 |
| Ubuntu WSL, 12 epochs | 840 → 840 | 5.63 / 23.04 | 506.46 | 23449600 |

Warm latency measures marker write through receipt read, excluding the first marker, nearest rank. The 12-epoch runs have 107 warm observations each. Memory is the recorder peak working set or VmHWM before termination. Recovery includes output verification. Both unconfirmed tails lost six sent packets (4.29%). No confirmed events lost. Independent floating-point rounding of the declared calibration differed by 0 ns on the recovered final segment. This checks arithmetic only. Indexed queries and sealed replay preserve timestamps, units, source metadata and ordering. No evaluation of clock accuracy on devices.

回执延迟从发送标记至读到响应，不含首个样本，采用最近秩。12 段各有 107 个热样本。峰值内存仅计子进程。末段时钟换算与独立浮点舍入对照的最大差异为 0 ns，仅验证计算一致性。未确认尾部均少 6 条，已确认事件均保留。
