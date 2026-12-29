# K45 · 人工时钟审核 / Manual clock review

Independent development preview for six fixed synthetic observations. Use Python 3.11+, Node 22 and a local Web Crypto browser. No external packages. Use new paths.

```sh
python -I -S -B -X utf8 tools/desk_assistant.py demo review
python -I -S -B -X utf8 tools/desk_assistant.py save review manual.json --choices keep/queue split/anchor hold/missing split/anchor hold/missing keep/queue
python -I -S -B -X utf8 tools/desk_assistant.py verify review manual.json
node tools/desk_assistant.mjs review/source.json manual.json
```

打开 review/review.html。默认隐藏算法提示，六组选择均为空。逐组核对收件、及时确认、锚点、空窗和采集区间，再选择处理理由。可勾选显示 K44 提示，开启提示不会填入任何选择。尚未决定时只展示前 60 秒。暂缓保留后段空缺，拒绝切分沿用旧映射，确认切分需要截止前已确认的锚点。三个动作都不能修改前 60 窗。完成六项后保存，关闭页面，重开后选取 approval.json 恢复。将上方 manual.json 换成下载文件即可独立复算。验证失败时保留当前选择。回执不含真实身份信息。

Open review/review.html, inspect each experiment and choose a reason. No decision is preselected. Optional hints never select an action. Save, reopen and restore the downloaded receipt. Pass its path instead of manual.json to both verifiers. Add --assist to demo or save to display or record optional hints. Choices are hold/uncertain, hold/missing, keep/queue, keep/continuity, split/anchor and split/restart. Reasons record operator intent and cannot establish ground truth. This offline simulation includes later observations in the file. Only the locked results and hints are prefix scoped.

## Validation only / 独立验证

Frozen K44 rules from 8471eda. Same 150 ms threshold, ±1000 ppm, ±100 µs probes and 60 s review cutoff. Each source uses 1 ms ticks with an initial 1001 µs/tick rate through tick 50000, then 999.50–1000.55 µs/tick depending on the experiment. Integer microseconds round down. One-second receipt windows include a measurement only after readiness and confirmation. Empty bins are preserved. A confirmation at 60001 ms cannot justify a cut at 60000 ms.

| Experiment | Condition | Optional hint | Example choice | Accepted | Outside |
|---|---|---|---|---:|---:|
|1 light lx|repeated reordered pairs|unconfirmed|keep/queue|69/117|0|
|2 surface mCel|240 ms step|candidate|split/anchor|84/117|0|
|3 mass g|queue without probe|unknown|hold/missing|53/117|0|
|4 light lx|95 ms step after missing segment|conflict|split/anchor|101/114|3|
|5 mass g|210 ms step, late probe|unknown|hold/missing|53/117|0|
|6 surface mCel|queue plus erroneous probe|candidate|keep/queue|111/117|0|

Six separate synthetic traces, 699 receipts. The example decisions are scripted, with knowledge of the design. Both manual and assisted replay give 471 accepted and three misses, all already locked in run 4. In run 6 accepting the erroneous probe instead keeps 61/117 with eight misses. Delayed arrivals alone cannot identify a reset. The first run also loses 42 rows at the interval gate. No retuning, automatic correction or superiority claim.

第六组的错误锚点与排队共同触发误报。若照提示切分，整批可用记录从 471 降至 421，越界从 3 增至 11。第四组的早期越界不回填。不能据此推断真实用户准确率。

## Scope and reproducibility

Source kinet.desk-assistant-source/1 and receipt kinet.desk-assistant/1 bind the pinned source, policy, decisions, mode, visible probes, frozen prefix hashes and frames. They are separate from K44 stress receipts, 0.10 world_xy exchanges and 0.11 climate mappings. A digest checks consistency only. No authentication or physical clock claim.

From a repository checkout run `python -I -S -B -X utf8 tools/desk_assistant_trial.py trial` to build and test an unsigned source preview ZIP. The independent preview does not replace the desktop application. With previously verified local release directories, run `python -I -S -B -X utf8 tools/desk_assistant_upgrade.py OLD NEW trial/review fresh-root` for the separate 0.10.0 to 0.11.0 portable rollback exercise. This requires full release caches matching pinned manifests. No network fetches by these scripts.
