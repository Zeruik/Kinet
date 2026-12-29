# K43 · Offline reset review / 离线复位复核

Development exercise for one synthetic trace. Requires Python 3.11+, Node 22 and a browser with local Web Crypto. From the repository root, choose fresh output names.

```sh
python -I -S -B -X utf8 tools/desk_reset.py demo review
python -I -S -B -X utf8 tools/desk_reset.py save review choice.json --light reject --mass confirm
python -I -S -B -X utf8 tools/desk_reset.py verify review choice.json
node tools/desk_reset.mjs review/source.json choice.json b62e73ee65bea6cf29d6cdce2f61ac23377bc04494bcd1d224338343d9ea6765
python -I -S -B -X utf8 tools/desk_reset_trial.py trial
```

打开 review/review.html。先看已锁定三窗、收件顺序与回退幅度。可先试确认照度、拒绝质量，再反选。保存 approval.json，关闭页面，重新打开并选择文件恢复。把示例中的 choice.json 替换为实际下载路径可独立复算。只使用本例固定输入。合成时钟每 tick 1 ms，照度 lx、质量 g、表面温度 mCel。未知确认不自动补齐，空窗保留。离线选择模拟在 3000 ms 边界提交，无真实操作时间证明。

Open review/review.html, decide both proposals, save, reopen and restore. Substitute the downloaded file for choice.json to verify. The offline page contains the whole experiment. Only the first three locked outputs and the proposals are prefix-scoped. Subsequent decisions are alternative scenarios, with a simulated review at 3000 ms. No live isolation or identity guarantee.

- One receipt-ordered trace, unique receipt milliseconds, at most one proposal per source before the lock. Clock headers are visible at receipt independently of value readiness. Compare adjacent headers strictly before 3000 ms. Both sequence and tick must fall. A drop of at least 500 ticks is labelled strong. This heuristic gives no probability. No oracle labels, values or later anchors enter detection.
- Two true restarts. Mass drops 1180 ticks and is detected. A reordered light sample drops 50 ticks, a false alarm. Surface restarts with increasing counters and escapes detection. The latter yields two accepted estimates outside their intervals even with correct choices. Confirming light loses two later observations without a new anchor. Rejecting mass keeps the old domain and both subsequent samples arrive late under that mapping.
- Fixed uses the initial offset with a static ±5 ms assumption. Manual uses supplied correct segment marks at mass 2260 and surface 3420 ms, an information advantage. Review holds suspect events immediately and permanently in locked bins. Confirm requires fresh epoch anchors for later observations. Reject keeps the old epoch. All use one-second receipt bins, whole-interval containment, availability and confirmation gates. At 3000 ms the manual mass anchor confirmed at 3001 is excluded. Moving only its confirmation to 3000 admits it.
- The source and receipt are canonical JSON in kinet.desk-reset-demo/1 and kinet.desk-reset-review/1. Python checks against the generator. Node needs the independently supplied source digest. The receipt binds the whole file, choices, proposed changes and frozen prefix. Checksums support repeatability only. K42 approval, 0.11 temperature/humidity and 0.10 world_xy exchange formats are separate. No new importer or package support.

| 同一合成样本 / method | included | midpoint MAE µs | shared 11 MAE µs | outside bounds |
|---|---:|---:|---:|---:|
| fixed |12/17|52288.33|56669.09|4|
| manual |14/17|497.14|305.45|0|
| keep light, split mass |13/17|46681.54|54850.91|2|

各策略都排除一个缺值和一个未知确认。固定偏移另排除三次迟到，人工标记缺一个及时锚点，候选复核保留两个待审空缺。误差按同一收件编号与合成真值比较。共同样本随选择重新取交集。不可外推到真实设备。下一步需单独评估隐藏重启和多次乱序。
