# Kinet 0.12.1 preview · Delivery boundaries / 预测器交付边界

A sensor acquired a reading at 990 ms. The recorder saw it at 992 ms. A prediction at 1000 ms must exclude it if the predictor only receives it at 1008 ms. Choose the entry point that matches the evidence available.

采集时间为 990 毫秒、记录端接收时间为 992 毫秒的样本，如果到 1008 毫秒才对预测器可见，就不能参与 1000 毫秒的预测。请按实际能证明的时间选用接口。

| Situation / 场景 | Interface / 接口 | Evidence / 时间依据 |
|---|---|---|
| Incremental input / 增量交付 | `archive.DeliveryGate.advance` | Complete batches of actual deliveries / 生产端确认的完整批次 |
| Sealed archive / 封口档案 | [archive bind and predict](PREDICTOR.md) | Separate delivery log / 独立交付记录 |
| No downstream delay / 接收即可见 | [archive.replay_window](VISIBLE.md) | Reception equals visibility by assumption / 需先验证此前提 |
| Audit all packets / 原始审计 | `archive query` | Arrival or capture order, no visibility filter / 不筛选可见性 |

## SDK example / Python 示例

From a verified source checkout use Python 3.11+. To use a verified zipapp instead, add its full path to sys.path before importing Kinet, for example `import sys; sys.path.insert(0, "kinet-0.12.1.pyz")` from its folder. Do not import an untrusted archive.

请从已核对的源码根目录运行。也可用上面的方式从校验过的 pyz 加载 SDK。时钟必须已经转换到同一时间轴，时间单位为纳秒。

```python
from kinet import archive, core

ms = 1_000_000
meta = dict(device="sim", clock="encoder.local", origin_ns=0, drift_ppm=0,
            frame="world_xy", units=core.UNITS["encoder"].copy())
gate = archive.DeliveryGate("session1", "A", "modelA", {"encoder": meta})

def sample(n, captured, received, x):
    return dict(seq="A", stream="encoder", n=n, source_ns=captured*ms,
                received_ns=received*ms, flags=[], values=dict(x=x, y=0, vx=0, vy=0))

first = sample(0, 980, 983, 20)
rows = gate.advance(1000*ms, [(985*ms, first)])
assert [row["n"] for row in rows] == [0]

second = sample(1, 990, 992, 24)
assert gate.advance(1007*ms, [(None, None)]) == []
assert [row["n"] for row in gate.advance(1008*ms, [(1008*ms, second)])] == [1]
assert gate.advance(1008*ms, [(1008*ms, second)]) == []
```

### Caller obligations / 调用约束

- Use one serial producer per run, sequence and predictor. Supply raw Kinet/1 packets and trusted predictor-visible times. A cutoff asserts that all deliveries through that instant, including ties, are known. A batch covers (previous cutoff, current cutoff]. The first can include time zero. A pause alone does not establish completeness.
- 每个段、序列、预测器组合由单个生产端顺序调用。同刻事件放在同一批。只有确认不再有更早交付时才能推进截点。静默不等于已知断流。
- None means no delivery evidence. Its payload is ignored. No data is imputed, retained for later delivery or counted as dropped. If evidence later establishes an earlier delivery behind the completed cutoff, the gate rejects it. Reconcile separately using the original log. Never invent a later timestamp to bypass this check.
- 未知可见时间不会读取对应载荷，不补值，也不推断为丢包。后补证据若落在已完成截点内，需要根据原始日志重新核对。不得改写时间强行插入。
- A valid time must satisfy corrected capture ≤ reception ≤ delivery ≤ cutoff. Conflicting retries, clock reversals and new backdated data reject the batch before the watermark advances. Exact retries emit nothing. Reset the sequence and gate when calibration changes. A batch and the entire sequence each allow at most 40,000 entries. Only counter history, ticks and retry identities are retained between calls.
- 返回值按可见时间排序。错误批次不会推进截点。校准变化或时钟重置时另起序列。每批最多 40,000 项，每个序列最多 40,000 个唯一事件。
- The watermark is in memory. It advances on return, independent of downstream success. Save returned rows before external work, deduplicate in the sink and rebuild from the log after a restart. This does not replace [durable recorder receipts](CHECKPOINTS.md), guarantee exactly-once external effects or enforce a real-time deadline.
- 截点只驻留内存。返回后下游若失败，调用端需保留输出并负责重试、去重和重启恢复。落盘确认仍使用原采集回执。此接口不提供硬实时保证。

### Isolation experiment / 隔离实验

From the source root with a verified local build run `python -I -S -B tools/delivery_trial.py dist/kinet-0.12.1.pyz`. An isolated-mode child receives only the serialized gated output over stdin. It acknowledges the exact bytes of the first decision before the parent creates the second synthetic payload. Four frames produce cumulative counts 1, 1, 2, 2. No archive or queue path is passed. The producer decides what goes into the pipe.

This tests process separation and withheld bytes for a cooperative consumer. The two processes share the same user account. Python isolated mode is not an OS sandbox. An adversarial consumer would need separate filesystem permissions and containment. Offline archive checks may read other samples in the same compressed block. A synthetic corruption of the final byte in a shared block stopped an earlier query as expected. Integrity checks are unchanged.

子进程只从管道接收筛选后的样本。第一帧确认后才生成第二个合成载荷。四次累计数量为 1、1、2、2。进程共用用户权限，未验证对恶意代码的系统级隔离。离线读取仍需校验整块，合成测试中同块末字节损坏会阻止读取先前窗口。未关闭完整性校验。

Development preview · [Transactional local delivery / 本地批次回执](INBOX.md)
