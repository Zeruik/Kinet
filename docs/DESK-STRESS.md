# K44 · 离线分段实验 / Offline segmentation review

This development exercise accepts only its own synthetic pack. Python 3.11+, Node 22, local Web Crypto. Choose a new output directory. No drivers or live inputs.

```sh
python -I -S -B -X utf8 tools/desk_stress.py demo review
python -I -S -B -X utf8 tools/desk_stress.py save review result.json --actions keep keep split split hold hold hold keep hold hold
python -I -S -B -X utf8 tools/desk_stress.py verify review result.json
node tools/desk_stress.mjs review/source.json result.json
python -I -S -B -X utf8 tools/desk_stress_trial.py trial
```

打开 review/review.html。按左侧编号审核各组，查看回退、连续超限和锚点间隔。前三种操作依次为暂缓、沿用、确认切分。锚点未知或冲突时只能暂缓或沿用。选择后查看后半段可用记录数与逐窗区间。完成全部待审项才能保存。重新打开并恢复文件，或将上述 result.json 换为下载文件名独立复算。切分仅影响本次模拟审核后的窗口。前段没有补值，收件不证明可用。

## Frozen protocol

Ten separate 120 s experiments with 1 ms ticks, drift +1000 ppm, one reading per second before omissions. Units lx, g and mCel. Each has a five-second gap, missing value, unknown proof and late proof. The extra gap removes three receipts. Frame i contains receipts in [i,i+1) seconds. Keep the whole estimated interval inside the frame and no later than receipt. Require readiness and proof by the deadline. Empty frames stay empty. Observation and probe confirmations at the deadline qualify. Decisions are simulated at 60 s in an offline file containing the full experiment.

Prior synthetic calibration points are tick 0 at 0 µs and tick 50000 at 50050000 µs, available at those times. Project forward from the last applicable point with ±100 µs plus ±1000 ppm elapsed. Each probe has ±100 µs uncertainty. Before the lock every arm withholds a receipt if it trails the prior upper bound by more than 150 ms. Fixed uses nominal ticks ±5 ms. Manual receives correct segment marks as an information advantage but must wait for a usable probe. Both candidate policies see identical headers and probe deadlines. Neither consumes oracle labels. The study simulates decisions to compare policies. In the UI and save CLI every actual cut requires explicit confirmation.

1. Single signal proposes a cut on any joint counter regression or excess delay. Simulate accepting every proposal.
2. Corroborated requires two consecutive excess delays and a visible probe interval separated from the prior interval by more than 150 ms. Simulate confirming both proposals. Hold alerts without timely probes and isolated interval contradictions. Otherwise keep the prior mapping. An earlier variant kept isolated contradictions and admitted 123 out-of-bounds observations in 915 accepted. The revised hold rule was chosen on this same suite. No held-out performance claim.

| Run | Scenario | Review state |
|---|---|---|
|1|Four reordered pairs|Unconfirmed|
|2|Persistent 300 ms queue|Unconfirmed|
|3|300 ms restart with increasing counters|Candidate|
|4|Reset of tick and sequence|Candidate|
|5–6|Hidden restart vs queue without probe, identical source bytes|Unknown|
|7|70 ms restart below threshold|Conflict|
|8|Drift only|Quiet|
|9|Hidden restart, probe confirmed at 60001 ms|Unknown|
|10|Missing segment straddles restart|Conflict|

## Results on the design set / 同一批合成记录

| Policy | Accepted / 1147 | Rejected | Outside | MAE µs | Shared 735 MAE µs |
|---|---:|---:|---:|---:|---:|
| Fixed |1035|9.76%|985|134482.13|73576.87|
| Manual |1035|9.76%|3|28829.95|27005.44|
| Single |975|15.00%|123|50930.26|25699.32|
| Corroborated |795|30.69%|3|27359.75|27005.44|

Midpoint errors use synthetic truth with common identities (run, receipt). Outside counts are among accepted rows. Each arm rejects 10 missing, 20 pending and 22 suspect rows. Additional exclusions are 60 outside-bin, 60 missing anchors, 120 missing anchors and 300 held respectively. The 53 absent seconds are excluded from the receipt denominator.

单信号命中 4/6，误报 3/4。双证据命中 2/6，误报 0/4，四次漏检均进入暂缓复核。暂缓不算命中。第 5 与第 6 组的可见证据完全相同，无法判断是否重启。第 7 组在锁定前已有三条越界，后来的选择不能修补这三条。双证据方案比人工少接纳 240 条，共同样本误差相同，保留人工基线。所有结果只适用于这组合成案例。

Source kinet.desk-stress-source/1 is pinned independently in Node. Receipt kinet.desk-stress/1 binds all choices, source digest, gates, hints, first 60 window hashes and remaining frames. Fresh-file writes only. A hash does not certify identity, causal isolation of the offline viewer, or review time. Older K43 receipts and previous exchange formats are separate.
