# K32 · 配对策略与复核 / Auditing pair decisions

[已打包的操作步骤](SDK.md)。以下为源码验证方法。只需 Python 3.11+、Node 22 和[原版 0.8.0](https://github.com/Zeruik/Kinet/releases/download/v0.8.0/kinet-0.8.0.pyz)。在仓库根目录运行，Windows 将 python3 换为 py -3。试验目录必须不存在，脚本先核验旧包摘要。无需联网运行。

Source verification. See [SDK](SDK.md) for packaged commands. Use Python 3.11+, Node 22 and the linked 0.8.0 PYZ from the repository root. Substitute py -3 on Windows. The offline trial checks the old binary digest before use and creates a fresh directory.

```sh
python3 -I -S -B tools/policy_trial.py trial kinet-0.8.0.pyz
python3 -I -S -B tools/pair_policy.py save trial/0 trial/0/catalog0 41a5377536c52f21378bb3915346cdc2227e8f565e98ac32e9ae12372ebea60a 5200000000 kinet.pair-policy/1 20000000 35000000 0 copy.json
node tools/pair_policy.mjs trial/0/cut0 1a56f9534578fe42fd4da5f990e44fd7b8bacceec8cc79a26eb6b4ddb2fb25ef bench first pose trial-host 0 5200000000 kinet.pair-policy/1 20000000 35000000 0 41a5377536c52f21378bb3915346cdc2227e8f565e98ac32e9ae12372ebea60a copy.json 7d150b8bf4d271c8ce67045680b66d4425d26dff4c15f2c32658cb1e2a2bc44e
```

将 save 改成 audit 即从原档复算并逐字节比对。相同内容重试返回 duplicate，换策略请用新文件。在可信本地目录通过同目录临时文件、fsync 和硬链接发布，不支持硬链接时失败。崩溃可能留下临时文件，无掉电保证。请另存可信回执和各摘要，不能从待验文件本身取得信任。

Replace save with audit for byte comparison after full recovery. Identical retries return duplicate. Use another path for a new policy. Publication requires a trusted local directory with hard links. A crash can leave temporary files. No power-loss guarantee. Retain trusted pins separately. Digests alone do not authenticate the sender.

## SDK

- Python · tools.pair_policy.run(root, catalog_bytes, catalog_pin, decision_ns, policy(version, skew, age, lead), path, audit=False). Paths are pathlib.Path. See [producer](../tools/policy_trial.py).
- Node · [verifyPair](../tools/policy_peer.mjs) takes cut Buffer, expected identity with checkpoint pin, expected policy, catalog pin, record Buffer and record pin. It independently replays the checkpoint and compares the complete parsed result. Only Python rebuilds original segments. Node 只复算固定检查点，完整原档复核使用 Python。
- kinet.pair-record/1 includes the prefix catalog digest, confirmed counts, policy, policy digest and [interval result](INTERVAL-PAIR.md) with checkpoint digest and eligible counts. Policy digest covers ASCII JSON with sorted keys and no whitespace. Record digest includes the final LF. Never reuse a later catalog for an earlier decision. 每次只固定截至决策的目录前缀。记录摘要含末尾 LF。

## Rules / 规则

kinet.pair-policy/1 accepts exactly schema, max_skew_ns, max_age_ns, min_lead_ns. Limits are nonnegative safe integer nanoseconds, inclusive. Use the oldest possible capture for age and the later of predictor visibility and evidence confirmation for lead. Lead filters the recovered window and cannot reconstruct an earlier decision. Unknown or late evidence stays excluded. Apply interval matching to survivors only. Only matched returns measurements.

三个上限或下限按采集差、年龄、证据提前量传入，均为非负安全整数纳秒，包含边界。年龄取最早可能采集时刻，提前量从可见与确认两者较晚时刻算起。提前量只筛选当前窗口，不能还原更早的决策。未知、迟到不补值。confirmed 为筛选前数量，result.counts 为筛选后数量。只有 matched 输出测量值。

## Fixed synthetic comparison / 固定合成对照

24 independent 200 ms windows, 125 Hz IMU and 40 Hz visual coordinates with phase variation, including three missing vision proofs. All fractions use 24. Latest compares the newest eligible samples under identical constraints. Nearest-rank quantiles cover matched worst-case capture gaps only, in ms.

24 个独立合成窗口中有 21 个具备双源证据。覆盖为筛选后仍有双源，基线直接取同条件下各源最新值。分位只统计配对成功窗口的采集差上界。严格策略另拒绝 16 个窗口，年龄策略另筛掉 10 个。此处不能推断设备同步精度或速度。

| 策略 skew/age/lead ms | 覆盖 eligible | 最新 latest | 可用 matched | p50 / p95 ms |
|---|---:|---:|---:|---:|
| wide 20/35/0 |21/24|17/24|21/24|3.233430 / 7.233811|
| tight 2/35/0 |21/24|0/24|5/24|1.233049 / 1.233429|
| age 20/27/0 |11/24|11/24|11/24|7.233811 / 11.234192|
| lead 20/35/5 |21/24|21/24|21/24|5.233810 / 7.233811|

See [Research decision table / 研究决策表](RESEARCH.md) for group mapping, evidence gaps and independent CSV verification.
