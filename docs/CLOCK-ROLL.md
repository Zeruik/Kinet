# 跨段恢复 · Rolling clock checkpoints

Development CLI and Python SDK. Use only trusted local inboxes. This experiment keeps the K23 limit of 4096 unique deliveries per segment and separately limits the active window to 4096 rows. It makes no changes to the public 0.6.0 distribution.

从源码根目录运行合成验证，选择新的输出目录。示例通过多个 CLI 进程建立五个收件箱，再用 SDK 分别扫描和恢复。无需连接设备。

    python -I -S -B tools/roll_trial.py corridor

### From a sealed segment / 从封闭段续接

Use [prefix evidence](CLOCK-PREFIX.md) with schema `kinet.clock-roll/1`. Add `previous` equal to null for the first segment or the exact SHA-256 of the preceding checkpoint. Pin the new proof independently. One box belongs to one segment. Preserve the shared run, sequence, processor, reference, epoch, metadata and increasing source counters across cuts.

    python -B -m kinet clock roll BOX --receipt RECEIPT --evidence PROOF --evidence-sha256 PROOF_PIN --seq first --epoch 0 --predictor pose --as-of-ns CUTOFF --previous STATE --previous-sha256 STATE_PIN --checkpoint NEW_STATE

Omit both previous options on the first segment. Save the digest from stdout independently. A new file is published only after validation. A retry from the same pinned inputs produces the same bytes. Never recompute trust from a suspect file. On truncation, replay from the last good snapshot and original signed-off input digests into a new path.

```python
from kinet.clock_window import roll

window, checkpoint_bytes = roll(box, receipt, evidence_bytes,
    evidence_sha256=proof_pin, seq="first", predictor="pose", epoch=0,
    as_of_ns=cutoff, previous=prior_bytes, previous_sha256=prior_pin)
```

Use only `window` for features. The checkpoint also stores identity, counters, source clock high-water marks and links to the original receipt, proof and previous checkpoint. Do not pass those administrative fields to a predictor. Prior features retain their original intervals and provenance, and expire using the earliest plausible capture. Unknown or late evidence cannot revive a sealed observation. A late older packet, duplicate across segments, non-increasing source clock, changed source or reset requires reconciliation or an explicitly separate chain. There is no automatic reset or imputation.

每段先用原始交付回执、时钟锚和证据时间核实新输入。跨段保留此前确认的区间，按最早可能采集时刻计算过期。重复提交同一段应使用同一份前序摘要。新段夹带旧序号、回拨或换源会被拒绝。确实重置时另建链，不沿用旧特征。检查点最多 16 MiB，原始收件箱和证据另行保留，总磁盘占用随段数增加。SDK 不会清理任何历史文件。

### Trial and limits / 实验及边界

20 s synthetic capture at 200 Hz IMU and 25 Hz vision, distinct source oscillators and a separate processing clock. Four 5 s segments of 1125 unique deliveries, then a 10 ms gap. Exact retries and unknowns are injected. Reading just the gap gives zero. A scan of every independently confirmed segment, the checkpoint and an analytic capture grid must agree on four IMU and four vision rows.

Windows local trial took 6136 ms for generation, CLI startup, ingestion, verification and checkpoint writes. Files before CSV export totalled 1225246 bytes. Largest checkpoint 6564 bytes. Three sequential warm SDK reads took 719.52, 1070.84, 702.87 ms for scan and 2.75, 2.97, 3.52 ms for recovery. Separate tracemalloc peaks were 4711474 and 61580 bytes. The earlier single scan of 496.67 ms read each proof twice and was superseded. These are small, uncontrolled gap-recovery measurements. The scan verifies original segments and the fast path trusts a retained digest. Timing excludes memory tracing. Python allocation peaks exclude SQLite native memory and child processes. Linux reports maximum CLI child RSS separately.

两份 CSV 在最后一次决策时导出。timestamp_ns 是采集上界，capture_lo_ns 保留另一端，visible_ns 是交接快照的决策时间。不可将其解释为精确采集时刻或原始预测器延迟。对照 [MotriLoom Core v0.1.8](https://github.com/Zeruik/motriloom/tree/v0.1.8/MotriLoom-Core) 只在托管 Linux x64 校验固定摘要的公开读表模块、列值和分组时间概要，不涉及对方工作树、GUI 或训练。No third-party code is bundled.

[重建与显式轮换 / Rebuild and explicit rotation](CLOCK-RECOVERY.md)
