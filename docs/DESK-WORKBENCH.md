# Kinet Desk · K46 offline candidate / 多来源时间轴审核

Standalone unsigned source candidate. Extract to a new folder. Requires Python 3.11+, a local browser with Web Crypto, optionally Node 22 for a separate replay. No network, sensors or operating system settings are needed. Work only with synthetic tabletop records.

## ① 从原始记录开始 / Import

```sh
python -I -S -B -X utf8 tools/desk_workbench.py demo raw
python -I -S -B -X utf8 tools/desk_workbench.py import raw f978f9f20e7ef4670ac323d70f9fe88c31f7f20606a48cfc5ba2cdf23bca2b9e --out session
```

第一条命令只生成示例。已有兼容合成记录请跳过，换用独立核对的 clocks.json SHA-256。导入读取 light.jsonl、mass.jsonl、surface.jsonl、proofs.jsonl、plan.json、clocks.json，核验时钟、计划、三路原始文件、逐行确认和单位。失败时检查版本、摘要、来源、重复序列和目录。使用新输出目录。摘要不能证明来源身份。

Import validates the K41 kinet.desk/1 plan and K42 kinet.desk-clocks/1 profile, including hashes and proof references. Use a trusted external clock digest for any other pack. Up to 512 records, 32 anchors and 64 windows. Each stream uses integer lux (lx), grams (g) or surface temperature (mCel). Epoch ticks may be ms, cs or s. The reviewer uses confirmed interval anchors and drift bounds. Fixed offsets are not a fallback.

## ② 逐窗审核 / Review

打开 session/review.html 并选择同目录 validated.json。核对每个来源和复位段。无及时锚点时只能暂缓或拒绝。确认锚点仅对当前窗口有效，拒绝与暂缓均不填值。风险说明默认关闭。第一窗确认三路锚点，第二窗同样确认。第三窗质量段的新锚点在 3001 ms 才确认，选择暂缓，另外两路确认。第四窗明确确认质量复位和锚点，其他两路确认。第五窗为空，也需锁定。

每次锁定后可另存回执，关闭前务必保存。重开页面、载入相同的 validated.json、选择回执复算。当前历史只接受相同前缀的延续。修改未锁定的选择可直接重选。需比较另一种决定时另开空白页面，从分歧前的回执继续，另存分支。不要用系统另存对话框覆盖老文件。完整审核后分别下载特征和回顾报告。

Every active domain needs a manual decision. Confirm visible anchors or a declared reset, hold or reject. A reset never borrows older epoch anchors. K43-style regression warnings inspect visible headers inside a window. K44's fixed-probe detector cannot be generalized to arbitrary clock plans and stays in its original exercise. The K45 false-probe result still applies. Confirmation cannot correct a bad anchor. The self-contained ledger stores decisions, parent receipt hashes, frame hashes and feature hashes. A saved prefix is needed to branch. Hashes give reproducibility, not authenticated authorship, append-only storage or evidence of real review times.

## ③ 独立复算 / Verify and export

Rename a copy of the completed receipt to review.json in the working directory. Replace the normalized digest in the Node command with the one printed by import for a different pack.

```sh
python -I -S -B -X utf8 tools/desk_workbench.py verify raw f978f9f20e7ef4670ac323d70f9fe88c31f7f20606a48cfc5ba2cdf23bca2b9e --receipt review.json
python -I -S -B -X utf8 tools/desk_workbench.py export raw f978f9f20e7ef4670ac323d70f9fe88c31f7f20606a48cfc5ba2cdf23bca2b9e --receipt review.json --out checked
node tools/desk_workbench.mjs session/validated.json a6c91754d9e0c3b1cb3a0c85e1f1a783c3e3e5854fb8b9da2e026bf19619ef0c review.json checked
```

CLI-only review uses step with the same raw path and digest, --choices followed by a JSON object such as `{"light-0":"anchor","mass-0":"anchor","surface-0":"anchor"}`, --out with a fresh file and --receipt with the previous step after the first window. For mass-1 use hold in window 3 and reset in window 4. Use {} for an empty window. The other supported action is reject. Shell quoting varies.

The example accepts 4, 0, 2, 1 and 0 observations. Each receipt is assessed once. Capture uncertainty must fit entirely inside its receipt bin, must end by receipt and must be backed by readiness and proof by the deadline. Missing values, contradictory time, unavailable anchors and pending confirmations stay excluded. Only kinet.desk-feature/1 JSONL is feature input. The kinet.desk-retrospective/1 report may contain later confirmations, never feed it to a predictor. Offline source access provides no physical isolation. These files and kinet.desk-ledger/1 are separate from 0.10 exchange and 0.11 climate formats.

仅使用 features.jsonl 作为因果特征。retrospective.json 包含事后证据，禁止混作预测输入。浏览器复算校验导入快照，交付前应运行 Python 命令对原始记录再次核验。没有原生 ARM 图形或真实设备验证。开发包内 inventory.json 和 SHA256SUMS 记录依赖与文件清单。版权及分发限制见 LICENSE 和 NOTICE。
