# Research decisions / 研究决策表

Source preview for Python 3.11+ with SQLite and Node.js 22+. Download the [0.9.0 SDK ZIP](https://github.com/Zeruik/Kinet/releases/download/v0.9.0/kinet-0.9.0-sdk.zip) to the repository root. The offline trial checks both ZIP and embedded CLI digests. On Windows substitute py -3 for python3.

源码预览。将上方 SDK 压缩包放到仓库根目录，使用新目录运行。脚本固定旧包和 CLI 摘要。无需安装依赖，Windows 上用 py -3 替代 python3。

```sh
python3 -I -S -B tools/research_trial.py study kinet-0.9.0-sdk.zip
python3 -I -S -B tools/research.py study/source 9c5e88b74d65b83419e6d6a65b634865af2e0a53ce8a66b131aaa986b55b7ed9 study/copy.csv
node tools/research.mjs study/source 9c5e88b74d65b83419e6d6a65b634865af2e0a53ce8a66b131aaa986b55b7ed9 study/copy.csv acf1c9fb020d785cbcb458ddbd82406e599f91c0a7b625d5efcac384ea0aee8f
```

## Reading / 读取

One row per **decision**. For the [MotriLoom v0.1.11 table reader](https://github.com/Zeruik/motriloom/tree/73512ada2b9af735cb7c9f548f403b5686666908/MotriLoom-Core), open decisions.csv as a single table and inspect decision_ns with unit ns and subject, session, experiment. The 12 synthetic rows represent three subjects across four sessions. Group splits by subject. Only ax, ay in m/s^2 and cx, cy in m are measurements. Keep IDs, timing diagnostics, status and digests out of model inputs. There are no labels or training claims.

将 decisions.csv 作为单表读取。选择 decision_ns（纳秒）查看决策节奏，按 subject、session、experiment 检查各段。决策时刻不能替代采集时刻。Fern 有两次会话，按对象分割时必须放在同一侧。仅四列物理量属于测量值，禁止把摘要、组号、诊断或状态列当作预测特征。没有训练标签。仅测试表格读取与时间检查，不代表外部 GUI、自动训练或实机同步精度。

- Per stream retain device, local clock, sequence number, raw source time, reference capture bounds, receipt, predictor visibility and confirmation. The common reference is scoped by run and epoch. All times are integer ns. visible_ns is the maximum of both streams' predictor visibility and evidence confirmation. It bounds joint use at the decision. Preserve separate clocks and intervals for precision work. A floating-point table preview cannot establish ns precision.
- 各路保留设备、时钟、序号、原始时间、参考轴采集区间、接收、预测端可见及证据确认时刻。visible_ns 取两路可见与确认四者最晚值。不得用收到时间填补可用时间。原始时间不可跨域直接相减，研究复核使用整数纳秒和区间。示例中配对可见门槛比决策早 9 ms。
- Missing, unknown and late vision evidence each suppress one pair. All three rows stay in the denominator with empty measurements and empty joint availability. missing_confirmed does not identify the underlying cause. Inspect the pinned original proof for that distinction. filtered denotes exclusion by age or lead. See [policy](PAIR-POLICY.md) for outside and uncertain.
- 第 5、8、10 个窗口分别为确认时间未知、缺少回执、证据迟到。均保留空值，禁止补零。导出表只确认缺少合格证据，具体原因回查原始证明。共 9/12 可用。换掉最后一个窗口的视觉值，前 11 行不变。整表摘要随之变化。

## Contract / 接口

[Example producer](../tools/research_trial.py) · [Python export](../tools/research.py) · [Node verifyTable](../tools/research.mjs)

Provide plan.json in tools.pair_policy.encode format (ASCII JSON, sorted keys, compact, no newline). Exact keys are schema = kinet.research-plan/1, policy (one explicit kinet.pair-policy/1), windows (1–512 ordered entries). Each entry contains subject, session, experiment, run_id, seq, predictor, reference, epoch, decision_ns, catalog_sha256, checkpoint_sha256, record_sha256. Use short ASCII aliases starting with a letter followed by up to 63 letters, digits, underscores or hyphens. One run belongs to one group. A reset requires a new run and experiment. Decision times strictly increase per group.

Each numbered folder starting at 0 contains one standalone sealed prefix, its original boxes and proofs, catalog0, cut0 and pair.json. Python audits originals and publishes an ASCII LF CSV without replacement using local hard links. Node checks pinned cuts and pair records, reconstructs each row, and checks the expected table digest. The kinet.research-table/1 receipt binds the plan, policy, row count and table. Preserve it separately. Use a trusted local snapshot without concurrent writers. The producer must attest the intended membership and aliases. Neither verifier can detect an omission already present in a trusted plan. Hashes do not authenticate its author.

从可信渠道取得固定清单摘要，另存表格回执。每个编号目录从 0 开始，按示例提供完整档案前缀和配对记录。Python 复核原档，Node 独立从检查点复算。使用独占本地快照和新输出路径。清单定义应有窗口与分组，验证器无法识别清单本身已缺失的窗口或虚假身份。摘要不证明作者身份。勿把整表摘要反馈进早期窗口。

[Detached verification and public samples / 独立清单与合成样例](EXCHANGE.md)
