# K11 · 可见时间回放 / Replay what was visible

Kinet 0.4.0 · [Delivery guide / 交付指南](DELIVERY.md) · 0.2.3 does not include these commands or APIs. 旧版不含这些新入口。

From the checkout root with Python 3.11+, use a fresh output directory. This example stops the synthetic vision stream after one second. It does not access hardware.

在开发源码根目录使用 Python 3.11 及以上版本，选择未占用的输出路径。下例模拟视觉流在一秒后失联，其他数据继续采集。

```python
from contextlib import closing
from pathlib import Path
from threading import Event
from kinet import archive, core, synthetic

path = Path("trial-71")
r = synthetic.generate(seed=71, sequences=1, seconds=4)
packets = [p for p in r["events"]
           if p["stream"] != "vision" or p["received_ns"] < core.NS]
with archive.Writer(path) as writer:
    writer.begin("trial", r["source"], r["streams"])
    for packet in sorted(packets, key=lambda p: (p["seq"], p["received_ns"], p["stream"], p["n"])):
        writer.append(packet)
    confirmation = writer.flush()
    writer.end()

stop = Event()
seen = set()
with closing(archive.replay_window(path, "trial", "S001", core.NS, 2*core.NS,
                                    as_of_ns=2*core.NS, speed=0, cancel=stop)) as rows:
    for p in rows:
        seen.add(p["stream"])
        print(p["stream"], p["n"], p["t_ns"], p["received_ns"])
print("No samples in window", sorted(set(r["streams"]) - seen))
```

- Select corrected capture time in `[start_ns, end_ns)` and `received_ns <= as_of_ns`. The cutoff is inclusive. Kinet/1 assumes reception equals predictor visibility. If another stage delays delivery this assumption must be validated first. Unknown visibility cannot be inferred. Empty streams are not filled and absence alone cannot diagnose disconnection.
- 采集区间左闭右开，接收时间不晚于指定截点。Kinet/1 只适用于接收即对预测器可见的输入。存在下游排队时须另行确认实际可见时刻。缺测不填补，空窗口本身不能证明断连。
- Output preserves corrected and source timestamps, receipt order, sequence, flags, units and clock metadata. A late arrival can have an earlier capture time. A state estimator should not replace a newer sample with that older capture. To play an existing received-order iterator use `core.replay(rows, timeline="received")`. Default core replay remains capture ordered. For a fixed-rate causal grid use `core.align`.
- 保留原时钟、校正时间、接收顺序、序列、标记及单位。迟到样本不能覆盖更近的采集状态。已有接收序迭代器可显式选择 received，原回放默认仍按采集顺序。
- Speed zero returns immediately without pacing. At positive speeds the first matching arrival starts the clock. Set the event from another thread to interrupt waits. Cancellation is cooperative between reads and cannot interrupt an OS read in progress. Close early exits. No archive write, new confirmation or migration occurs during playback. Recovered prefixes can still have unknown tails. See [checkpoint boundaries](CHECKPOINTS.md).
- 速度为零时不等待，正速度以首条匹配事件为起点。其他线程调用 `stop.set()` 可中断定时等待，正在进行的系统读取要等返回。提前退出请关闭迭代器。回放不写档、不追加确认。恢复档仍可能有未知尾部。
- The v1 schema is unchanged. Unknown recording versions are rejected. Start a separate run when calibration changes. The window helper uses existing verified index lookup and the same sequential fallback. It does not perform a full archive audit. Use `archive.inspect(path, deep=True)` for that.

## K11 pre-release evidence / K11 开发阶段实测

The released pyz reproduced a capture-order exception when connecting default query to default replay on seed 71. A first implementation missed the lower capture bound and included a pre-window telemetry sample. The corrected regression covers drift, dropout, delayed arrivals, exact cutoffs, cancellation, index fallback and a recovered prefix. Each platform passed 56 archive and core tests. Fixed blocks of 64 produced matching old and new archive bytes. Both installed development readers returned 135 rows at one second on the original four-stream fixture and rejected unknown recording versions on import.

Run `python -I -S -B tools/visible_trial.py PATH_TO_TRUSTED_INSTALLED_PYZ` using a trusted local development build under the project with .work present. The experiment records 504 unique events including a vision dropout. The oracle independently filters normalized events. Capture-only selection disagreed on 26/40 windows on each host. Both correct manual filtering and the SDK matched 40/40 in both timed passes. One warm-up per method, then manual, SDK, SDK, manual. Each pass uses the same 40 trailing 300 ms windows with inclusive prediction endpoint. Python allocation peaks were measured separately with tracemalloc. The timer requested cancellation at 50 ms. Filesystem cache and host contention were uncontrolled.

|Host|Manual median / p95 ms|SDK median / p95 ms|Manual / SDK peak Python bytes|Wait to stop ms|
|---|---:|---:|---:|---:|
|Windows|28.05 / 57.55|28.30 / 50.98|930254 / 985422|55.66|
|Ubuntu WSL mounted volume|39.40 / 136.70|38.34 / 56.44|917708 / 973108|51.63|

[Raw results / 原始结果](evidence/visible.json). The benefit is a single cancellable, causal API. No stable speedup claim. This is synthetic, with shared storage and no physical devices. 本轮收益是统一的可取消因果回放入口。两端 Python 分配峰值都增加约 55 KB，不能据此宣称性能稳定提升。未做实体设备、独立 Linux 卷或新版本发行验收。
