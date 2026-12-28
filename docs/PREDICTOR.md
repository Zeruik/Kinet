# K12 · Predictor delivery / 独立预测队列

Kinet 0.3.0 · [Delivery guide / 交付指南](DELIVERY.md) · 0.2.3 does not include these commands or APIs. 旧版不含这些新入口。

## Try it / 实操

Run from the checkout with a new working directory for the files. The producer must provide actual visibility on the same corrected timeline, including any downstream delay. This synthetic example receives the second packet at 992 ms. It becomes visible at 1008 ms, after the 1000 ms decision. The first packet arrived at 983 ms and became visible at 985 ms.

在源码根目录运行，使用全新的输出目录。时间单位均为纳秒。实际交付时间必须与校正后的采集时间采用同一时间基准。第二条在 992 毫秒接收、1008 毫秒可见。1000 毫秒做决定只能使用第一条。

```python
import json
from pathlib import Path
from kinet import archive, core, synthetic

folder = Path("predictor-demo")
folder.mkdir()
r = synthetic.generate(seed=71, sequences=1, seconds=1)
r["streams"] = {"encoder": r["streams"]["encoder"]}
r["streams"]["encoder"].update(origin_ns=0, drift_ppm=0)
r["events"] = [
    dict(seq="A", stream="encoder", n=n, source_ns=c*10**6, received_ns=a*10**6,
         flags=[], values=dict(x=n, y=0, vx=0, vy=0))
    for n, c, a in [(0, 980, 983), (1, 990, 992)]
]
(folder/"trace.json").write_text(core.dumps(r), encoding="utf8")
log = [dict(stream="encoder", n=n, predictor_visible_ns=t*10**6)
       for n, t in enumerate((985, 1008))]
(folder/"delivery.json").write_text(json.dumps(log), encoding="utf8")
archive.create(folder/"sdk", [("trial", r)])
q = archive.visibility_queue(folder/"sdk", "trial", "A", "modelA", log)
rows = list(archive.replay_predictor(folder/"sdk", "trial", "A", 0, 10**9,
                                     predictor="modelA", queue=q, as_of_ns=10**9))
assert [p["n"] for p in rows] == [0]
```

```sh
python -m kinet archive pack predictor-demo/data predictor-demo/trace.json --run trial
python -m kinet archive bind predictor-demo/data trial A modelA predictor-demo/delivery.json -o predictor-demo/queue.json
python -m kinet archive predict predictor-demo/data trial A modelA predictor-demo/queue.json --as-of-ns 1000000000
python -m kinet archive predict predictor-demo/data trial A modelA predictor-demo/queue.json --after-ns 1000000000 --as-of-ns 1008000000
```

Each predict invocation prints one NDJSON event in this example. The first returns n=0 and the second n=1. The command replays predictor inputs. It does not run a model.

## Contract / 契约

- Bind offline after the run is sealed. The separate `kinet.visibility/1` document identifies source_id (recording digest), run_id, seq and predictor. Each delivery has stream, n and predictor_visible_ns. An omitted delivery or null time remains unknown. Never substitute a receive time. Up to 40,000 input rows including retries. Duplicate keys with identical times collapse. Conflicts, wrong versions, unknown packet keys at bind and premature visibility fail. Keep this file immutable and trusted. A digest binds the source, it does not authenticate delivery timestamps.
- 离线绑定只接受已封口段，队列文件保存在档案之外。键包含录制摘要、段、序列、预测器、流和序号。漏报与空值均保持未知，重复且一致的交付只保留一次。绑定阶段校验源档和全部交付。摘要不能证明交付时间真实，队列必须来自可信生产端。
- Replay uses capture in [start_ns, end_ns) and delivery in (after_ns, as_of_ns]. Omit after_ns to include time zero. Order by visible time, then reception, stream and n. Recompute gap and late from the consumer's visible history so an unseen arrival cannot change those flags. Preserve source validity flags. Delivery time drives pacing. Speed zero returns without waiting. A threading.Event passed as cancel interrupts scheduled waits but cannot cancel a blocking OS read.
- 采集窗口左闭右开，交付截点前开后闭。按可见时间、接收时间、流名、序号排序。按该预测器已见历史重算缺口与迟到，保留原始质量标记。未交付的视觉样本不会自动补齐。命令输出预测输入，不产生模型推理结果。
- Advance the watermark only after consuming a complete cutoff, including all ties, for the same frozen queue and capture interval. Retry interrupted windows with an idempotent sink keyed by the full identity above. Replaying an identical request intentionally returns the same rows. There is no persistent consumer cursor or exactly-once external commit. A changing queue with retroactive deliveries requires reconciliation.
- 只有同一不可变队列、相同采集区间的整个批次成功处理后才推进截点。取消后重放未完成批次，由消费端按完整键去重。中途不能只按最后一个时间戳跳过同刻事件。新增历史交付后须重新核对，接口不承诺外部系统恰好一次提交。
- This is offline causal filtering. Verification scans metadata, and storage can decode overlapping blocks or a full run on index fallback. Only delivered events reach the iterator. Physical isolation of future archive bytes and live queue ingestion are outside this contract. Kinet/1 archive bytes, receipts and [reception replay](VISIBLE.md) are unchanged.
- 离线可见性约束针对交付给预测器的结果。底层校验会读元数据，交叉分块或索引回退可能解码其他事件。不能视为未来字节的物理隔离。原始接收回放与落盘回执不变。

## K12 pre-release evidence / K12 开发阶段验收

Windows and Ubuntu WSL, same mounted volume. Both local installed development pyz files matched SHA-256 `8a91c89d083357b60a97af9442aa9ac05490f89d17c275670eaccc08b742aa33`. Run `python -I -S -B tools/queue_trial.py OLD_PYZ DEV_PYZ` with the verified 0.2.3 pyz and a trusted development install under the checkout with .work present. The trial checks fixed-block byte equality, the old deep reader, malformed queues, cancellation, CLI versus unindexed API and independent expected identities. Per host, 401 synthetic events, 367 unique deliveries over four cutoffs, 34 unknown or absent, seven identical retries, zero duplicate emissions. 62 archive, core and CLI tests passed per host.

两端同目录覆盖均被拒绝。开发包卸载保留测试文件，原目录非空时旧安装器仍拒绝写入。请保留文件并选择新空目录。两端在空目录恢复公开 0.2.3，核对旧程序摘要及启动，再卸载。此为隔离便携包回退，未验证新版本在线升级。未发布、未签名、未使用真实设备或真实研究数据。
