# Kinet 0.12.1 · Offline consumer SDK / 离线消费者

The 0.12.1 kit keeps the 0.12.0 contracts linked below. Use the application for recording preflight and history.
本 SDK 沿用下方 0.12.0 规范。旧记录预检和历史回放请使用应用程序。

## Research exchange / 研究交换

Extract kinet-0.12.1-sdk.zip into an empty folder named sdk. Run this section from its parent. A receiver can use **either** CPython 3.11+ with SQLite (exchange.pyz) or Node.js 22+ (exchange.mjs and replay.mjs together). No original archive, Python installation for Node, npm, pip, network or administrator access is required for reading.

将压缩包解压到空目录 sdk，本节在其上一级执行。接收方任选 Python 或 Node.js。只传 manifest.json 和 decisions.csv，另行取得可信清单摘要。不要把原档、凭据或身份资料一起发出。样例只含合成代号。

    python -I -S -B sdk/exchange.pyz sample walk walk
    python -I -S -B sdk/exchange.pyz verify walk eee159eac737854f75022dd5c7a7450d5ab0062adc9e4cf237fa49b1d5173b3d
    node sdk/exchange.mjs walk eee159eac737854f75022dd5c7a7450d5ab0062adc9e4cf237fa49b1d5173b3d

For the cart and expired cases change both folder arguments after sample, then verify that folder with the corresponding pin. Downloaded sample pins below cover these fixtures only. Use a fresh output path each time.

| sample | matched / total | manifest SHA-256 |
|---|---:|---|
| walk | 9/12 | eee159eac737854f75022dd5c7a7450d5ab0062adc9e4cf237fa49b1d5173b3d |
| cart | 2/6 | 926bcade295760a824d544e4678322d1f80c662caa8ed3bbebcb8e78d7553884 |
| expired | 0/6 | 28ffbc39a5e09635431b78f217c83730f44839f05e0b7d945875bdc8326508e0 |

Zero matches is a valid result. The feature list stays empty. An invalid digest, changed unit, unknown version or inconsistent row fails verification. A successful result reports counts and [row index, [ax, ay, cx, cy]] for confirmed matches. Indices start at zero. Use only the four values as features. The supported frame is world_xy, acceleration in m/s² and visual coordinates in m. No raw video or arbitrary sensor formats. Group by subject across sessions.

零配对是有效结果，特征列表为空。摘要错误、单位变化、未知版本或行不一致会导致验证失败。返回的行号从零开始，仅供回查。仅支持 world_xy 平面加速度和视觉坐标，不能直接读取任意传感器或视频。不同会话仍按同一人员代号隔离。

For research-exchange/1, source_ns uses each device clock. All other times use the run, reference and epoch in integer nanoseconds. Capture and absolute skew intervals are closed. Eligibility requires the full capture interval, earliest possible age, worst-case skew and both streams' delivery and proof times to satisfy the pinned policy. visible_ns is the latest delivery or confirmation across both streams. Missing, late and unknown evidence cannot supply features. Keep diagnostics out of predictors.

时间单位为整数纳秒。原始时间属于各自设备，其他时间按运行、参考轴和重置周期解释。用采集区间最早端计算年龄，采集差取最坏上界，联合可用时刻取两路实际交付和证据确认的最晚值。缺失、未知与迟到证据不能补值。诊断只供离线研究。

The independent digest binds bytes and the declared policy. The receiver checks internal consistency. Only a producer with the pinned catalog, proofs and original boxes can replay the source. Neither role can establish true identity, completeness of an externally supplied plan, consent or actual sensor accuracy. MotriLoom native manifest support and training are unverified. [Contract and field reference](https://github.com/Zeruik/Kinet/blob/v0.12.0/docs/EXCHANGE.md).

摘要绑定内容和策略。接收端只核对内部一致性。复核原件需要生产端保留可信目录、证据和原始档案。不能由此证明身份、授权、外部清单的完整性或设备精度。未验证 MotriLoom 原生清单导入与训练。

### Produce a new exchange / 从原档打包

    python -I -S -B sdk/pair.pyz demo tight source
    python -I -S -B sdk/exchange.pyz pack source 07fa5a0b6e09523598fbbaf5a99b9bd2f882e9eeffe43f28ac13026d456ec38e transfer
    node sdk/exchange.mjs transfer 1f3c4500a6f887a5d031cb95d7edd91bcdfe7c66b76880c6af0428b61d0613b8

This synthetic transfer yields 5/24. Use the independently reviewed plan_sha256 and manifest_sha256 for your own data. Keep a stable snapshot on a local filesystem with hard links. Preserve partial directories for diagnosis and retry in a fresh directory. The original 0.9 pairing report stays unchanged. Older sources require a [separate reviewed plan](https://github.com/Zeruik/Kinet/blob/v0.12.0/docs/RESEARCH.md). There is no automatic migration.

本合成示例为 5/24。其他数据必须使用各自独立核实的清单摘要。在支持硬链接的本地目录中使用稳定快照。中断后保留原目录，换新目录重试。旧 0.9 配对报告不变，旧原档需另备经过核对的分组计划，不自动迁移。

### Python and Node APIs / 编程接口

From a clean process, add the verified sdk/exchange.pyz to sys.path and import verify from tools.exchange. Pass a pathlib.Path and the digest. In Node import verify from ./sdk/exchange.mjs and pass the folder string and digest. Validate the complete result before using any rows.

## Replay / 回放

Check the SDK ZIP against the published SHA256SUMS before extraction. Extract into an empty folder. Use a trusted CPython 3.11+ with SQLite and Node.js 22+ on PATH. No npm, pip, network or administrator access is needed to run the kit. The Windows desktop runtime is separate. Replace python with python3 on Linux or py -3 on Windows where appropriate.

下载独立 SDK 压缩包，先核对发布页的 SHA-256，再解压到空目录。使用本机已有的 Python 3.11+（含 SQLite）及 Node.js 22+。以下命令从解压目录运行，数据库保存在旁边的独立目录。示例仅使用四个 0.7.0 合成检查点。未授权采集真实数据。

    python -I -S -B sdk_demo.py ../trial-results --through 3
    python -I -S -B sdk_demo.py ../trial-results --resume

The first run commits three results. The third is a gap with two null counters. The second run rechecks the first three without saving twice, then saves IMU 103 and vision 12. If interrupted, keep the database and use --resume. Remove the extracted software directory only after closing the processes. Keep the separate data directory, original archives, proofs and trusted pins.

第一次运行到空窗，第二次校验前三份结果后恢复，第四窗出现新数据。重复执行不会追加同一结果。更换软件时解压到新目录，验证输出后再切换，保留旧目录和数据库备份。不要将备份与新数据库交替写入。卸载仅移除程序目录，结果默认保留。

### Inspect one decision / 单窗操作

Use an unused store. The digest below belongs only to cut-1.json.

    python -I -S -B consumer.py init ../one-cut
    python -I -S -B consumer.py verify ../one-cut cut-1.json a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf
    python -I -S -B consumer.py lookup ../one-cut 1 a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf
    python -I -S -B consumer.py apply ../one-cut cut-1.json a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf
    python -I -S -B consumer.py audit ../one-cut cut-1.json a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf
    node replay.mjs --advance cut-1.json a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf corridor first pose trial-host 0 3200000000

verified means computed only. lookup before commit returns unknown. A lost reply also leaves the caller uncertain. Query by index and independently trusted checkpoint digest, then audit saved results. Retry identical input when no row is found. duplicate suppresses another write. conflict requires checking the chain. Exit 2 indicates an error. Preserve all originals and investigate before retrying.

已验证不代表已保存。无回执先查询，查到已保存再独立复算。相同输入可重试，冲突需核对输入链，遇损坏保留原档。结果和恢复游标只在同一本地 SQLite 事务内提交。不能据此判断外部系统操作、数据库整体回退或物理断电后的状态。

Only world_xy IMU acceleration and vision coordinates are supported. Unknown evidence is excluded. Each cut uses an exact reference decision and conservative clock bounds. Never use capture or receipt alone as feature availability. A digest must come from an independently trusted producer. For custom integrations see the [protocol](https://github.com/Zeruik/Kinet/blob/v0.12.0/docs/REPLAY-SEQUENCE.md) and [storage guide](https://github.com/Zeruik/Kinet/blob/v0.12.0/docs/LOCAL-CONSUMER.md). In the ZIP, omit the tools/ prefix in those examples.

## Cross-rate pairing / 跨频率配对

For pairing, name the extracted folder sdk and run from its parent. Use direct paths without .. components. Choose exactly one policy per new output directory. Each run generates the same 24 synthetic windows. Use Python 3.11+ with SQLite and Node.js 22+. Windows users may replace python with py -3.

配对时将解压目录命名为 sdk，在其上一级目录运行，路径不能包含父目录跳转。每次明确选择一种策略和一个新目录。四种策略生成相同的 24 个合成窗口。按采集差上限、年龄上限、最短证据提前量排列，单位毫秒。

| policy | skew / age / lead (ms) |
|---|---|
| wide |20 / 35 / 0|
| tight |2 / 35 / 0|
| age |20 / 27 / 0|
| lead |20 / 35 / 5|

    python -I -S -B sdk/pair.pyz demo wide wide-results
    python -I -S -B sdk/pair.pyz demo tight tight-results
    python -I -S -B sdk/pair.pyz audit wide-results/0 wide-results/0/catalog0 41a5377536c52f21378bb3915346cdc2227e8f565e98ac32e9ae12372ebea60a 5200000000 kinet.pair-policy/1 20000000 35000000 0 wide-results/0/pair.json
    node sdk/pair_policy.mjs wide-results/0/cut0 1a56f9534578fe42fd4da5f990e44fd7b8bacceec8cc79a26eb6b4ddb2fb25ef bench first pose trial-host 0 5200000000 kinet.pair-policy/1 20000000 35000000 0 41a5377536c52f21378bb3915346cdc2227e8f565e98ac32e9ae12372ebea60a wide-results/0/pair.json 7d150b8bf4d271c8ce67045680b66d4425d26dff4c15f2c32658cb1e2a2bc44e

report.json lists receipts and counts. Divide eligible (coverage) and usable (matches) by total. upper_ns gives matched capture-gap upper bounds at p50 and p95. proof_rows counts individual absent, unknown and late confirmations. Window outcomes distinguish missing evidence, filtered samples and excess skew. Never compare quantiles without coverage. Keep the printed report digest separately. A partial directory is incomplete. Retry in a new directory. To save a custom policy use save in place of audit with a new output file and integer nanoseconds. Requires local hard links. Never use the replay database as the output. See [contract](https://github.com/Zeruik/Kinet/blob/v0.12.0/docs/PAIR-POLICY.md).

report.json 列出回执与统计。eligible、usable 分别除以 total 得到覆盖率、配对可用率。upper_ns 为成功配对采集差上界的 p50、p95，必须结合覆盖率解读。proof_rows 按单条证据统计缺失、时间未知和迟到。窗口另列缺证、策略过滤、超差。单独保存终端输出的报告摘要。中断后保留残留文件，换新目录重试。自定义策略可把 audit 改为 save，使用纳秒整数和新文件名，要求本地硬链接支持。配对记录与旧回放数据库分开保存。
