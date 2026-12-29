# Clock review · 离线时钟审核

Development source only. Run from the repository root with CPython 3.11+ and a local modern browser. On Windows substitute py -3 for python3. Use new output directories. Synthetic light, mass and surface temperature only.

源码开发检查点。在仓库根目录执行，输出到新目录。仅使用合成照度、物体质量、台面温度记录。无需联网或接入设备。

```sh
python3 -I -S -B tools/desk_clock.py demo sources
python3 -I -S -B tools/desk_clock.py open sources f978f9f20e7ef4670ac323d70f9fe88c31f7f20606a48cfc5ba2cdf23bca2b9e review
```

Open review/review.html. Inspect the 2000 ms decision and the separate retrospective receipt log. At 3000 ms check mass E1. Review the bounds, optionally change the additional light margin to 30000 ppm and confirm explicitly. Save approval.json. Close, reopen and restore with that file. Recompute against the original files before accepting any features.

打开 review/review.html。对照 2000 ms 决策和事后确认日志，在 3000 ms 窗口核对复位后的质量记录。可将照度附加余量改为 30000 ppm 做压力测试。修改会撤销确认。审核后勾选确认，保存 approval.json，关闭并重开页面，选择该文件复算恢复。最后用原文件独立复核。

```sh
python3 -I -S -B tools/desk_clock.py verify sources f978f9f20e7ef4670ac323d70f9fe88c31f7f20606a48cfc5ba2cdf23bca2b9e approval.json checked
```

Use the actual location of the downloaded file. Keep checked/approval.json for auditing. Supply only the appropriate line from checked/features.jsonl for a decision. The complete recording, interactive HTML, approval envelope and future digests are retrospective. The local tool does not isolate processes. Confirmation captures the chosen assumptions, without authenticating a reviewer, approval time, provenance or permission.

核对实际下载路径。保留审批文件备查。因果分析只交付对应决策的一行特征。完整文件、审批摘要、页面和事后日志含未来信息。工具不提供进程隔离。确认表示认可一组离线假设，不能证明身份、签署时间、来源真实性或授权。

## Mapping and eligibility · 映射与准入

- kinet.desk-clocks/1 binds an independently pinned clocks.json to a [Desk 1](DESK.md) plan, raw files and detached confirmations. Reuse its tick units and epoch IDs. The clock review replaces its fixed offsets and capture binning. Do not submit this profile to the 0.10 research or 0.11 climate readers.
- A record is reviewed once in its **receipt** bin [start, end). Confirmation exactly at end qualifies. Only anchors with matching source and epoch, tick no later than the sample and confirmation by end may contribute. For delta d in nominal milliseconds, project each anchor to reference_us + 1000 × d with radius error_us + ceil(d × ppm / 1000). Intersect all intervals and reject inconsistent anchors. This is a conditional error bound, never a measured device accuracy. Extra ppm is a sensitivity parameter from 0 to 50000 above a declared bound.
- Require capture wholly within the bin and its upper limit no later than receipt. Require a value, ordered receipt, readiness and confirmation by end. Pending and absent evidence look identical at the decision. The final log alone distinguishes late and absent confirmations. No interpolation, replay into later bins or borrowing across resets. Declared resets are not automatically detected.
- kinet.desk-approval/1 binds the reviewed recording and margin scenario to every frame. A different scenario is a separate replay. Restore recomputes against the embedded snapshot. CLI verification checks exact bytes against original sources and emits kinet.desk-clock-window/1. Keep the digest independently. Limit 512 records, 64 bins and 32 anchors, with nominal ticks ≤ 10^9 ms. Files must also pass Desk 1 validation.

每条记录仅按接收时刻进入一个左闭右开窗口。仅使用同源同段、刻度不晚于样本且到决策时已经确认的锚点。对各锚点按漂移上限扩张区间并取交集。确认刚好等于决策时刻可用。区间跨界、时间矛盾、缺值、锚点冲突、可用或确认证据不足均排除，空窗保留。未来确认在决策时与未知同样处理。不会自动检测复位、跨段借用或填缺。调整参数会创建另一次回放。

## Reproducible control · 可复验对照

Run python3 -I -S -B tools/desk_clock_trial.py trial with Node 22+. Synthetic truth in microseconds is (tick − 100) × 1002 for light, 300000 + tick × 1000000 for surface and 20000 + tick × 10000 then 2000000 + tick × 999 for mass. Truth is confined to the test oracle.

| Assumption / 假设 | Retained / 纳入 | By window / 分窗 |
|---|---:|---|
| Desk 1 fixed offsets | 8/14 | 4, 0, 3, 1, 0 |
| Confirmed anchors | 7/14 | 4, 0, 2, 1, 0 |
| Light margin +30000 ppm | 6/14 | 4, 0, 1, 1, 0 |

Mass E1 has no confirmed anchor until 3001 ms. Moving confirmation to 3000 ms admits that sample. All 13 estimable intervals contain synthetic truth. Across the same 13 records, including rejected rows, mean absolute midpoint error was 1295.85 µs with fixed offsets and 372.77 µs with confirmed anchors. Maximum interval width was 4192 µs. One unanchored record is excluded from both error averages. A later contradictory anchor or a changed later value leaves the first three decision frames byte-identical.

质量源复位后的首个锚点迟到 1 ms，故第 3 窗少 1 条。误差只比较同一组 13 条可估计记录，含被拒行，未估计记录不计入两组均值。中点误差不用于准入。上述数字仅对应这个合成实验，不能外推至真实设备。
