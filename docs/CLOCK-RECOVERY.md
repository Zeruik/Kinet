# 从原始段重建窗口 · Recover indexed windows

Kinet 0.7.0 uses the original [rolling proofs](CLOCK-ROLL.md). Keep all sealed inboxes, original proof bytes, their exact catalog and its independently retained SHA-256. A checkpoint is a derived cache. A fresh full rebuild requires no previous checkpoint. A fast restart trusts the immediate predecessor and checks the final segment only.

### Reproduce / 合成验证

Use Python 3.11+ from the development source root and the [public 0.6.0 PYZ](https://github.com/Zeruik/Kinet/releases/download/v0.6.0/kinet-0.6.0.pyz). The trial checks its digest before execution. Choose a fresh directory.

    python -I -S -B tools/recovery_trial.py corridor kinet-0.6.0.pyz --seconds 20

将最后的 20 换成 60 可验证 13500 条唯一交付。程序在两个新目录用旧版 CLI 写入相同的 IMU 与视觉流。每 5 秒切段，第二组把最后 40 毫秒另存一段。分别核对持续交付末端和随后 10 毫秒的空尾段。输出每次测量、窗口摘要和目录字节数。两组来自同一合成时钟调度，比较时仅去除段号，按来源和计数器排序。真实检查点保留原有段号和摘要。

Use the trial's independently recorded busy catalog pin for PIN below. The 20-second case ends at reference time 23000000000 ns. It starts at 3 seconds. Choose an unused destination.

    python -B -m kinet clock recover corridor/even/archive --catalog corridor/even/busy.json --catalog-sha256 PIN --as-of-ns 23000000000 --checkpoint rebuilt.json

```python
from pathlib import Path
from kinet.clock_window import recover

root = Path("corridor/even")
window, checkpoint = recover(root / "archive", (root / "busy.json").read_bytes(),
                             catalog_sha256=pin, as_of_ns=23000000000)
```

### Inspect and restore / 检查、迁移与回退

For the 20-second example, keep the **even idle** catalog digest printed at sealing as IDLE_PIN. Use the busy digest for the earlier command. Run these from the source root, replacing IDLE_PIN with its 64 hex digits. With a portable install, replace `python -B -m kinet` with `python -I -S -B kinet-0.7.0.pyz`.

    python -B -m kinet clock inspect corridor/even/archive --catalog corridor/even/idle.json --catalog-sha256 IDLE_PIN --as-of-ns 23010000000 --candidate corridor/even/recovered.json
    python -B -m kinet clock recover corridor/even/archive --catalog corridor/even/idle.json --catalog-sha256 IDLE_PIN --as-of-ns 23010000000 --resume corridor/even/recovered.json --checkpoint fast.json
    python -B -m kinet clock recover corridor/even/archive --catalog corridor/even/idle.json --catalog-sha256 IDLE_PIN --as-of-ns 23010000000 --checkpoint full.json

Inspect replays every original before reporting a matching cache digest. Expect 5 verified segments, 8 rows and predecessor. The fast and full checkpoint files must match byte for byte. Inspect returns success for a valid archive even if the candidate is unrecognized. Check can_resume explicitly. A missing or oversized input file fails. Omit the candidate to check the archive alone.

```python
from kinet.clock_window import inspect_history
report = inspect_history(root / "archive", (root / "idle.json").read_bytes(),
                         catalog_sha256=idle_pin, as_of_ns=23010000000,
                         candidate=(root / "recovered.json").read_bytes())
assert report["can_resume"] and report["count"] == 8
```

| role | Action / 操作 |
|---|---|
| current | Already at this cut. 当前结果不能重复接续自身。 |
| predecessor | Only valid resume input. 仅前一段可接续，仍需独立可信清单。 |
| historical | Retain for earlier cuts. 回退时换用早期清单、摘要和对应时刻。 |
| unrecognized | Preserve separately. 未识别可能是其他历史或损坏文件，去掉 resume 另建新文件。 |
| not-supplied | No cache needed. 直接从原档重建。 |

迁移时先停止写入，复制完整 archive 及各时间点的清单到新的空目录，独立保管封存摘要。使用新目录运行 inspect，再重建到未占用路径。比对 checkpoint_sha256 后才切换。未通过时保持旧目录，缺失的原始证据只能从独立备份恢复。回退程序版本时用旧安装槽读旧档，0.6.0 没有历史命令。程序不会清理原档或任意旧索引。检查结果只反映当次读取，不保证之后文件未变。

Migrate a stopped archive and its catalogs by copy. Check the destination against separately saved pins. Rebuild to a fresh path and compare checkpoint digests before switching. Keep the old directory for rollback. Restore damaged originals from verified backups. Kinet 0.6.0 reads its original archives only. These history commands require 0.7.0.

### Trust and retention / 证据与保留

- A `kinet.clock-catalog/1` JSON object contains seq, predictor, epoch and 1–4096 ordered segments. Each segment stores receipt, strictly increasing as_of_ns, proof_sha256 and checkpoint_sha256. The last tick must match the requested decision exactly. Files use zero-based names `box-0000` and `proof-0000.json`. No catalog-supplied path is followed. Each segment and active window still have independent 4096-event limits.
- Keep the original catalog for each required cutoff. Save its digest separately when sealing. Neither a locally recalculated digest nor a restored index authenticates its own origin. Supply `--resume FILE` or `resume=bytes` only for the exact preceding checkpoint. A stale or corrupted cache fails closed. Retry without resume to check every source segment. Missing or mismatched originals require restoration from an independently verified copy. Recovery never overwrites an output.
- 示例明确配置 `keep=2`，仅在本次新建、单写入者的 cache 目录中交替替换本次生成且摘要未变的索引。先写临时文件再替换。遇到陌生文件停止。历史收件箱、证明和清单不轮换。原始磁盘占用会持续增长。临时文件及手工导出的副本另占空间。正式读命令没有自动清理。中途失败请保留原件并在新路径重建。
- 接续模式不检查更早原始段是否仍完好。故障测试刻意损坏早期证明，接续可以成功，完整重建必须拒绝。旧决定需使用对应的独立清单，不能带入新锚点或后来得到的交付证明。

### Measurements / 实测边界

20 s Windows development run, three warm SDK samples per read, median ms. The full path rebuilds every segment. Resume verifies the selected suffix from cached state.

| Tail | Full | Resume | Peak traced bytes on resume |
|---|---:|---:|---:|
| 1125 events | 508.06 | 121.48 | 3861032 |
| 9 events | 515.56 | 5.53 | 86936 |
| Gap after 1125 | 759.39 | 3.92 | 67917 |
| Gap after 9 | 480.25 | 5.65 | 68752 |

Both busy windows returned 10 rows and both gap windows 8. The two runs used 1215465 and 1226904 logical file bytes including exports. The two-slot caches each used 12302 bytes. Through the busy cut, old CLI ingest plus proof writes took 3714 and 4382 ms. SDK index creation with rotation took 643 and 629 ms. Fresh-process busy recovery with output took 555 and 361 ms. Timings include normal filesystem caching and startup where applicable. Python allocation peaks exclude native SQLite and child processes. Linux separately reports process and maximum child RSS. This is synthetic replay, with no sustained real-time or physical power-loss claim.

The first experiment failed input-hash comparison because packets were concatenated by stream inside each segment. The generator now orders unique inputs by delivery time, stream and counter. The original 2 MiB fixed read allocation also inflated small-tail memory. Reads now check file size and reject length changes.

K27 · [Node.js replay / 独立消费者](REPLAY-PAIR.md)
