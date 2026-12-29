# K50 · 两个时钟，一份可复算的证据 / Offline clock evidence v1

This independent Kinet exercise accepts only synthetic indoor observations. Preview 1 records no consumer receipts. Preview 2 simulated handoffs and writer elapsed times cannot establish predictor readiness. Their historical reports retain zero causal features. Never translate an old journal into this format by relabeling fields.

## Contract before implementation

Supply a separately retained whole-input SHA-256, expected session, reader and decision in sim_ns. Review the anchors and their calibration source before explicitly accepting. A digest detects substitution relative to that reference. It cannot establish authorization, accuracy or identity. All input objects are closed. Canonical ASCII JSON uses sorted keys, no spaces, LF termination, at most 64 KiB, 1–64 rows and exact nonnegative JSON integers up to 2^53−1 for ns. No boolean, exponent, duplicate key or implicit units.

- kinet.indoor-evidence/1 contains session (32 lower hex), reader (desk-a or desk-b), epoch (positive local clock generation), mapping (object or null), rows. A reset requires a distinct input and epoch. Every receipt and mapping repeats the same session, reader and epoch.
- A row has seq (contiguous from 1), unit (mC or m%RH), value (integer), capture and visible in sim_ns, receipt (object or null). Receipt binds the canonical SHA-256 of that row without receipt, including sequence. received, processed, ready are separately observed local_ns times. ready records availability to the predictor. confirmed is when that evidence reached the decision observer in sim_ns. Missing stamps stay null. This restrictive exercise requires all four. Later offline acceptance cannot substitute for confirmed.
- Mapping binds clock local_ns to sim_ns with a user-supplied interval at local origin, valid through end inclusive. lower and upper bound sim_ns at origin. ppm bounds relative rate error about unity [0,10000]. known is the sim_ns time this calibration was available to the observer. source names the synthetic calibration. No backward projection or extrapolation. For elapsed d, bounds are lower + floor(d × (1 − ppm/10^6)) and upper + ceil(d × (1 + ppm/10^6)). Integer arithmetic only.
- Eligibility requires monotone receipt stages, source visibility no later than the earliest mapped receipt, latest mapped ready no later than confirmation, and the whole chain including calibration known by decision. Contradictory, incomplete or overlapping evidence is withheld. A nominal midpoint is never used. Preserve every failed row and reason in the retrospective report. Only the separate projected window may be used for comparison. It excludes rejected rows, full-input digests, counts of unseen records and future reasons. A saved report is compared byte for byte against a fresh computation with the original trusted inputs. Never overwrite.

## 离线使用 / Reproduce

Use Python 3.10+ with Tk and Node 22 for the independent fixed control. Run inside the repository with fresh output names. No dependency install, web service or device is needed.

```text
python -I -S -B tools/clock_evidence.py demo indoor.json
python -I -S -B tools/clock_evidence.py gui
python -I -S -B tools/clock_evidence.py review indoor.json 29522c690b463871f7b509c00cfbbc4b946bd3836346880d0db6a42c4a1729da 0123456789abcdef0123456789abcdef desk-a 6000000 review.json --accept-bounds
python -I -S -B tools/clock_evidence_trial.py trial
node tools/clock_evidence_oracle.mjs trial
```

选择 indoor.json，按上面命令的顺序填写摘要、会话、读者和决策时间。先点「导入预览」，对照独立校准记录核查来源、有效范围、起点上下界、漂移上限和校准可知时间。确认后分别另存回顾与窗口。关闭重开后重新选择原件并再次核对，点「重开复算」选择保存的回顾。CLI 使用 verify 替换 review 复算，用 window 和新的文件名另存窗口。不能使用回顾报告作为训练输入。演示打印的摘要仅供复现，自行计算一个摘要无法建立独立信任。

提供自定义合成映射时，按 demo 的 JSON 字段与编码生成新文件，单独保留可信版本的摘要。采集与源端可见时刻用模拟纳秒。收取、完成处理和真正进入预测队列的可用时刻由独立记录给出，统一使用本代本地纳秒。确认时间由模拟决策观察者记录。不能用归档中的历史时间、GUI 确认点击或日志提交时间补填。每行的 row_sha256 只覆盖该行去掉 receipt 后的规范字节。epoch 是跨复位隔离的本地时钟代号。映射来源限 synthetic- 加 1 至 32 个小写英文字母、数字或连字符。温度范围 −273150 至 100000 mC，湿度 0 至 100000 m%RH。工具检查格式及内部一致性，不能识别数值自洽却不真实的外部校准。

## Local evidence and limits

At 6,000,000 sim_ns rows 1 and 6 qualify. Row 2 confirmation arrives one ns late. Row 3 ready spans [5,999,600, 6,000,500]. Rows 4 and 5 lack readiness and a receipt respectively. An eligible confirmation exactly at the decision is accepted. No mapping and late calibration both yield empty windows. Replacing the later value and rebinding its receipt preserves the earlier window bytes and changes the next decision. Only the retrospective report binds the complete archive.

First rational check failed because the test expected acceptance before calibration was known. The endpoint control now fixes knowledge at 2,000,000 ns and retains the separate late calibration negative. Windows local Python Fraction checks covered 35 intervals and the ns before each upper endpoint. Node BigInt independently reproduced both outputs for the pinned fixture. Tk automation invokes mapped widgets with test filenames substituted for native dialogs. Native file chooser interaction, other OS, ARM GUI and real instruments remain unverified. Retained Kinet 0.10 exchange, 0.11 climate and 0.12 Desk rejected this review. This exercise makes no changes to Rove and has no public release.
