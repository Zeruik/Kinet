# Save an offline result and its cursor together / 离线结果与游标同步保存

Use Python 3.11+ with SQLite and Node.js 22+ from a trusted installation. No external packages. This example lives in the source tree. The public [0.7.0 PYZ](https://github.com/Zeruik/Kinet/releases/download/v0.7.0/kinet-0.7.0.pyz) produces the original checkpoints. It does not contain the consumer.

### Try it / 试用

Choose unused directories in a trusted local workspace. Run the [sequence walkthrough](REPLAY-SEQUENCE.md) to create lab, or reuse its exact synthetic fixture. These pins apply only to that fixture.

    python -I -S -B tools/sequence_trial.py lab kinet-0.7.0.pyz
    python -I -S -B tools/consumer.py init results
    python -I -S -B tools/consumer.py verify results lab/base/state-0 a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf
    python -I -S -B tools/consumer.py apply results lab/base/state-0 a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf
    python -I -S -B tools/consumer.py lookup results 1 a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf
    python -I -S -B tools/consumer.py audit results lab/base/state-0 a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf
    python -I -S -B tools/consumer.py apply results lab/base/state-1 fe29bc1850f306258110204ccac212ae1654a45f4b4ca07e63c01453de9611b8

Use a fresh store per independent chain. Supply the checkpoint digest from the trusted producer at seal time. For archived data [verify originals first](CLOCK-RECOVERY.md). Do not take a pin from an unknown sender or recalculate it from suspect bytes. The pin selects the decision and source, including the first checkpoint. Protect it separately.

| Status | Action / 操作 |
|---|---|
| verified | Validation and calculation succeeded. No commit. 仅试算，尚未落盘。 |
| saved | SQLite commit succeeded or a matching row was found. 用 audit 对照可信检查点复算。 |
| unknown | No row observed at lookup (exit 0) or an error prevented verification (exit 2). 查询无记录可用同一输入重试。遇错误先核对存储，勿重建覆盖。 |
| duplicate | Exact checkpoint already saved. 不追加结果，也不回退游标。 |
| conflict | Different pin at a saved index, skipped index or broken predecessor (exit 1). 核对来源、顺序及上一段，另一个分支使用新目录。 |

lookup returns Base64 output and receipt bytes. Its pin is the receipt digest. checkpoint_sha256 identifies the decision. output_sha256 covers the exact UTF-8 bytes saved by Python. A local checksum is insufficient if someone replaced both fields. Use audit for independent recomputation and human-readable output.

### SDK and boundaries / 接口与边界

```python
from pathlib import Path
from tools.consumer import apply, audit
store = Path("results")
data = Path("lab/base/state-0").read_bytes()
pin = "a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf"
print(apply(store, data, pin))  # duplicate after the walkthrough
print(audit(store, data, pin)["output"])
```

The Node module tools/consumer.mjs exports processCut and latest. Its CLI reads one bounded JSON request on stdin. The Python adapter provides Base64 checkpoint bytes, expected identity and cutoff, the previous receipt with its pin, and optionally the saved record for audit. Both languages independently select the greatest source counter per stream in the confirmed snapshot. Output kinet.latest-pair/1 preserves capture bounds, values, units, evidence time and predictor delivery. Missing streams are null. These are observations at one decision, with no assumption that IMU and vision were captured simultaneously.

每次处理先用 Node 校验接续及时间证据，Python 再核对回执和输出。SQLite 本地库版本 1 采用 FULL 同步。写事务内重新核对游标，插入结果、摘要及回执后更新游标，一起提交。空窗也提交，原档保持只读。提交结果不明时先查询原序号和摘要。不要把同步到网络盘、外部业务操作、数据库整体回滚、恶意改写或物理掉电纳入本地事务保证。保留原档、历史清单及可信摘要。历史结果随窗口数增长，不自动清理。

### Reproduce / 故障验证

    python -I -S -B tools/consumer_trial.py crash-lab kinet-0.7.0.pyz

The trial kills only its own child after insertion, just before commit and just after commit. It compares retries, competing writers, a fork, truncated copies and a deliberately replaced output with a matching local checksum. A Windows x64 development run yielded four audited outputs in a 24576-byte database. For eight small paired calls, median verify was 132.39 ms and apply 157.85 ms including Node startup. The median commit alone took 3.08 ms. Verify ran first. Scheduling and caching can dominate, so the difference does not isolate storage cost. This is a synthetic process interruption test.
