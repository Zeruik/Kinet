# 停流前确认与恢复 / Confirming a stream before idle

Kinet 0.2.3 · The new controls are optional. The storage schema remains `kinet.archive/1`. The published 0.2.2 reader accepts these archives. Do not send checkpoint lines to old ingest commands.
新控制消息为可选项，存储格式不变。旧版可以读档，但不能接收新标记。

## Producer / 写入端

Use `archive ingest NEW_DIRECTORY --receipts` with a binary NDJSON producer. Between a run's first packet and its end, send the following line and flush the pipe. Read one complete UTF-8 JSON response before proceeding. Keep new IDs strictly increasing across the entire input, from 1 to 9007199254740991. Compare id, run_id and counts. Save the receipt outside the archive.

使用双向管道启动上述命令。在当前段至少写入一条事件后、结束前插入下行数据并刷新管道。每发一个检查点，先读回完整一行，再继续写入。不同请求的编号须严格递增。逐项核对编号、段名、累计数量并在档案外另存回执。

```json
{"kind":"checkpoint","schema":"kinet.checkpoint/1","id":1}
```

- `kinet.receipt/1` returns the request ID, run_id, run_events, cumulative events and blocks, and the receipt digest of the latest synchronized prefix. Identical packet retries do not increase counts. A checkpoint without new data can repeat the digest. IDs correlate responses and are not archive entries.
- 回执中的 run_events 是本段计数，events 和 blocks 为全档累计。重复包不计数。无新包时摘要可重复。编号用于匹配请求，不写进档案。载荷与日志完成同步后才返回，索引是可重建的缓存。
- Close each run explicitly with `{"kind":"end"}`. At EOF the final line is the archive summary. Check process exit too. Without the option the existing output stays unchanged. SDK callers can provide `archive.ingest(..., on_checkpoint=callback)`. A failed callback aborts sealing. An unanswered request can still be durable. Compare saved digests to the verified ledger before deciding what is missing.
- 结束段后应关闭输入并检查汇总行和退出码。断线时可能已落盘而未收到回执，需比对已核验日志。250 ms 阈值由下一次追加触发，静默前请主动确认。不得在当前段内将时钟倒退当作新包。重置时结束旧段，以新 run_id 和明确时钟元数据开启下一段。此处不自动推断跨段时间。
- After stopping the writer use `archive recover ORIGINAL -o NEW`, then `archive inspect NEW --deep`. Only sealed runs support extract. Use `archive query NEW RUN SEQUENCE --clock received` for a partial run. Keep the original. Repeating recovery on a fully verified recovery copy preserves the original loss report. Earlier erased history cannot be inferred.
- 保留原档。对新目录做恢复和深度校验。未结束的段仅查询已核验前缀，查询时注意默认上限 100。只有段结束回执齐全时才能提取完整录制。重复恢复保留首次损失报告，无法推断此前已被抹去的信息。

## Reconnect / 重连核对

After a producer timeout on the **same live connection**, resend the last marker only if no new event was accepted and the run is unchanged. It returns the same response. Drain duplicate responses by ID. Older IDs, reuse after progress, repeated run names and conflicting packet values fail closed. Within the active sequence an identical retry of (run_id, seq, stream, n) does not increment counts. A new request after progress needs a larger ID. Empty runs cannot acknowledge. A v1 receipt confirms payload and ledger file sync through a block. Derived index sync may wait for sealing. This is not proof of power-loss durability, directory persistence, remote delivery or completeness of a run.

同一连接内只有最近的标记可以原样重发，要求段未变化且未接纳新事件。按编号去重响应。同一活动序列中完全一致的重复包不重复计数，冲突包、倒退编号、重复段名和有进展后复用旧编号都会报错。回执仅确认该块及以前的载荷和日志已完成文件同步。索引可重建。断电、目录持久性、对端收取、整段结束均不在此保证内。

If the recorder exited, stop writing and keep the original. Recover an interrupted archive into a **new** path first. For a cleanly sealed archive, use its original path directly. Store one complete receipt line in a separate UTF-8 file without BOM. In a terminal with the verified zipapp, run the following for an interrupted source.

录制进程已退出时，保留原目录，先对中断档案恢复到新目录。已正常封存的档案可以直接核对。将单条完整回执保存为独立 UTF-8 文件，不带 BOM。以下以中断为例。

```sh
python -I -S -B kinet-0.2.3.pyz archive recover interrupted -o recovered
python -I -S -B kinet-0.2.3.pyz archive verify-receipt recovered ack.json
```

The read-only verifier checks the run ID, block digest, global block and event counts and per-run event count, then audits through the final seal. A mismatched prefix or a later corrupt block fails. The request ID is validated for range only. It is not in the ledger. The digest is not a signature. The response schema is `kinet.reconciliation/1`. Check `additional_run_events` before resending anything. A positive count means more events survived in that run than the receipt covered. Use a received-time query for each sequence with an adequate limit. Compare exact source packets with your retained spool, including source time, receipt time, values and raw flags. Preserve provenance. Stop if the mapping is ambiguous. Start a fresh archive with a new run ID only for the verified remaining packets. Never append into a damaged directory. Cross-connection deduplication is the producer's responsibility.

核对命令只读，全量验证至封存记录。编号只检查范围，摘要不提供身份认证。返回的 additional_run_events 仅指同一段比该回执多保留的事件数，不能直接当作发送队列偏移量。按序列和接收时间查询并设置足够大的上限，与保留的原始队列逐项核对。查询会附加派生乱序和间断标志，应与原始标志区分。无法确定对应关系时停止。只将确认缺失的事件写入新目录和新段，跨连接去重由发送端负责。校验失败不修改源档。

## Matched load / 同负载比较

From the tagged checkout, use a fresh directory and an installed zipapp. The final two samples end the input before the run-end message. The tool checks two saved responses in each enabled run and compares the verified data with the input.

在标签对应的源码根目录运行。使用实际安装后的程序路径与新目录。最后两次在段结束前关闭输入。启用回执时分别核验首末回执，并比对恢复前缀。

```sh
python -I -S -B tools/receipt_trial.py path/to/kinet.pyz .work/pair
python -I -S -B path/to/kinet.pyz archive verify-receipt .work/pair/5/restored .work/pair/5/first.json
```

[Raw samples / 实测样本](evidence/receipt-pair.json). Same installed application and 4,280 synthetic packets per run. Four 8-second sequences sent in bursts of 128, without real-time pacing. Each enabled arm waited for 34 receipts, including the final partial batch. ABBA order with A off and B on. Times include process startup and sealing. Cancellation and recovery were measured separately.

| Host | Off ms (A1 / A2) | On ms (B1 / B2) | EOF off / on retained | Recovery CLI ms off / on |
|---|---:|---:|---:|---:|
| Windows 11 | 1944 / 817 | 1523 / 1215 | 4234 / 4280 | 782 / 3332 |
| Ubuntu WSL, mounted volume | 721 / 563 | 848 / 1216 | 4234 / 4280 | 574 / 776 |

Archive files grew from 197,692 to 223,339 bytes (+13.0%) with 37 blocks versus 8. Two samples per arm are too few for a stable speed estimate. The WSL mean elapsed time rose about 61%. Windows varied more than the difference between means. The cancellation arms lost 46/4280 (1.07%) and 0/4280 respectively. Both have unknown tails and no run end. Counts refer only to this fixture. No physical device or power-cut test.

每组仅两次完整采集，包含启动与封存。每 128 条等待一次，含末批共 34 次。档案增加约 13%，WSL 平均用时增加约 61%。Windows 波动大，不能据此宣称加速。中断时分别少 46 条和 0 条，两者都没有整段封存。数据仅适用于该合成样例。

## Earlier development trial / 早期开发试验

Recorded on the preceding development build. Reproduction on 0.2.3 can vary with scheduling. 历史数据来自开发构建。

From the repo root with Python 3.12, use fresh directories. The tool kills only its own recorder process. No devices or network.
从仓库根目录运行，使用新目录。工具仅终止自行启动的录制子进程。

```sh
python -I -S -B tools/build.py --out .work/trial-build
python -I -S -B tools/stop_trial.py .work/trial-build/kinet-0.2.3.pyz .work/open-tail
python -I -S -B tools/stop_trial.py .work/trial-build/kinet-0.2.3.pyz .work/confirmed --checkpoint-tail
python -I -S -B tools/stop_trial.py .work/trial-build/kinet-0.2.3.pyz .work/series --checkpoint-tail --segments 12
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
