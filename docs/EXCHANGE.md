# Detached research exchange / 独立研究交换

A reader needs **manifest.json**, **decisions.csv** and a trusted manifest SHA-256 supplied separately. No archive, database, network or training runtime is needed for reading. These source tools accompany two [synthetic examples](../examples/exchange/). Use Python 3.11+ or Node 22+. On Windows substitute py -3 for python3.

接收方只需清单、决策表和独立可信的清单摘要。以下命令从本项目根目录运行，可互换两个读取器。只读接口为 tools.exchange.verify(folder, pin) 和 tools/exchange.mjs 的 verify(folder, pin)。数据包不要包含身份、权限、令牌或本机路径。示例使用合成代号。

```sh
python3 -I -S -B tools/exchange.py verify examples/exchange/walk eee159eac737854f75022dd5c7a7450d5ab0062adc9e4cf237fa49b1d5173b3d
node tools/exchange.mjs examples/exchange/cart 926bcade295760a824d544e4678322d1f80c662caa8ed3bbebcb8e78d7553884
```

| Fixture / 场景 | IMU / vision Hz | Matched / 总数 | Held out / 排除 |
|---|---:|---:|---|
| Walk / 步行 |125 / 40|9/12|1 unknown, 1 no_receipts, 1 late|
| Cart / 小车 |100 / 25|2/6|1 uncertain, 1 outside, 1 missing_confirmed, 1 filtered|
| Cart original phase / 初始相位 |100 / 25|0/6|4 outside, 1 missing_confirmed, 1 filtered|

The original cart run placed the latest vision capture about 10 ms before the oldest retained IMU sample in its first decision. With the same 3 ms skew, 55 ms age and 4 ms lead limits, varying synthetic camera phase exercised all outcomes. This is a fixture change, not a measured improvement in synchronization. Only the walk example has multiple subjects.

小车初始相位首窗中，同刻的 IMU 已过期。更换合成相位用于覆盖边界条件，未放宽阈值，不表示同步性能提升。两场景仅支持 world_xy 平面加速度和视觉坐标。小车单组不能用于跨对象训练验证。

## Contract / 契约

* Accept exactly kinet.research-exchange/1 with its embedded contract, kinet.research-plan/1, kinet.research-table/1 and kinet.pair-policy/1. Unknown fields and versions fail closed. The contract pins field order, roles, frame, units and reasons. Canonical manifest JSON uses sorted ASCII keys, compact separators, integer metadata and no trailing newline. Each file is at most 1 MiB. CSV uses ASCII, commas, no quoting, final LF. No implicit conversions.
* The ordered plan has 1–512 decisions. Each row binds run, subject, session, experiment, sequence, epoch, predictor, reference, decision, and original catalog, checkpoint and record digests. Treat aliases as case sensitive. Split by subject across sessions. Keep clock resets separate. See [plan and provenance](RESEARCH.md).
* source_ns is device-local. Other times use the run's reference and epoch. For each stream require capture_lo ≤ capture_hi ≤ received ≤ both predictor visibility and confirmation. Use the earliest possible capture for age. Joint visible_ns is the latest of all four delivery and proof times. It must precede or equal decision_ns minus minimum lead. For closed intervals [a,b] and [c,d], absolute skew ranges from max(0,a−d,c−b) to max(b−c,d−a). Require the entire range within tolerance.
* Only matched rows yield features. Each result is a zero-based row index plus [ax, ay, cx, cy] in m/s², m/s², m, m. Use indices only to join records. Never train on identifiers, digests, diagnostic status, plan membership or row index. All measurement and timing fields after record_sha256 must be empty for other outcomes. No imputation.
* diagnostics is offline-only. For streams without a confirmed observation, no_receipts means no receipt records in the sealed prefix, unknown means all confirmation times are null, late means all are known after cutoff. unqualified covers mixed or otherwise unusable evidence. No inference about device failures. filtered means age or lead removed a stream. uncertain means the skew range crosses tolerance. outside means even its lower bound exceeds tolerance.
* A separate trusted pin is essential. The manifest binds the complete plan, policy and table. Readers check consistency and numeric gates. Only the producer audits original proofs and selection optimality. Hashes confer no permission and cannot prove the supplied grouping or completeness of the source. Rebuild from originals for a disputed reason.

严格识别上述版本与字段，不猜测新单位。按人员代号隔离不同会话。采集区间取闭区间，年龄按最早采集算，配对可用时刻取两路实际交付与两路证据确认的最大值。只有完整误差区间和可用证据都合格的行才返回四个特征。行号从零开始，仅供回查。其余行保持空值，禁止补零。未确认的来源按无回执、确认时刻全部未知、全部迟到或其他未合格分别诊断。诊断只供离线核对，不应作为模型输入。摘要不等于授权，也不能证明外部提交的分组正确。对原因有争议时请从原档复核。

## Production and reproduction / 生成和复现

Use a stable trusted snapshot with no concurrent writers and a new destination on a local filesystem supporting hard links. pack rebuilds [K34](RESEARCH.md) from the original prefixes and writes the manifest last. Ignore partial directories and retry in a fresh location. Store the printed pin separately. To reproduce with the [released SDK](https://github.com/Zeruik/Kinet/releases/download/v0.9.0/kinet-0.9.0-sdk.zip) run the following.

```sh
python3 -I -S -B tools/exchange_trial.py study kinet-0.9.0-sdk.zip
python3 -I -S -B tools/exchange_trial.py original kinet-0.9.0-sdk.zip --expired
python3 -I -S -B tools/exchange.py pack study/walk-source 9c5e88b74d65b83419e6d6a65b634865af2e0a53ce8a66b131aaa986b55b7ed9 new-bundle
```

使用稳定的本地原档快照和支持硬链接的新目录。生成器先重放原档再写表，最后写入清单。中断后不要使用残留目录，换新目录重试。末窗变化会改变整体摘要，但早期行和特征不变。MotriLoom 可只读评估原 CSV 接口，清单需另行验证。本试验没有验证外部清单导入、GUI、训练或硬件。

[Packaged SDK walkthrough / 独立包操作指南](SDK.md) includes the zero-match example and an end-to-end producer command.
