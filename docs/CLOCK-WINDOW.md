# 跨时钟预测窗口 · Cross-clock windows

**0.6.0 candidate · 候选分支** · [Generator / 合成样例](../examples/clock_window.py) · [SDK](../kinet/clock_window.py) · [Independent checks / 独立对照](../tests/test_clock_window.py)

旧的 `clock run` 说明采集时间是否合格。要确认预测端实际可用，请用新命令。以下步骤使用 Python 3.11+，在此分支根目录执行。选择空闲的输出名。只生成合成数据。

Use Python 3.11+ at the branch root. Choose a fresh folder. The generator creates a Kinet/1 recording and one evidence file per sequence. The released 0.5.0 reader can replay the raw signals. It cannot apply these new evidence checks.

```console
python -I -S -B examples/clock_window.py trial
python -B -m kinet clock audit trial/signals.json --evidence trial/first.json --evidence-sha256 21d913a82a2611fddcf9088015ae7ec17f48d268408a660e48bc0d1c8bf716dc --seq first --epoch 0 --predictor pose --as-of-ns 2500000000
python -B -m kinet clock window trial/signals.json --evidence trial/first.json --evidence-sha256 21d913a82a2611fddcf9088015ae7ec17f48d268408a660e48bc0d1c8bf716dc --seq first --epoch 0 --predictor pose --as-of-ns 2500000000 -o trial/confirmed.json
```

在安装目录用 `python -I -S -B kinet.pyz` 替代 `python -B -m kinet`，输入改用实际路径。重置后的序列换成 `--seq restart --epoch 1`、`trial/restart.json` 和摘要 `b1f2404a6102b8458153743c9fe1a73db1f4a1dca77e9081088cd971ff6fcbc0`。输出另取新名。摘要来自这份固定合成样例。外部证据必须通过独立可信途径预先保存摘要，不能临时给未知文件计算摘要当作来源证明。

From an installed portable directory replace the module invocation with `python -I -S -B kinet.pyz`. Supply the actual paths. For the reset segment use the three replacement arguments above and a new output path. An evidence digest must be retained independently. A hash alone cannot authenticate the producer.

| 2500 ms decision / 决策 | Result / 结果 |
|---|---|
| IMU 1, vision 1 | Confirmed / 证据充分 |
| IMU 0, vision 0 | Oldest possible capture exceeds the stream age limit / 采集年龄上限超时 |
| Vision 2 | Delivery [2499.870, 2500.130] ms. Wait through 2500129999 ns. Eligible at 2500130000 ns / 区间跨界，上界到达才可用 |
| Vision 3 | No confirmed delivery / 未知交付 |
| IMU 2 | Earliest possible delivery is in the future / 尚未交付 |

`audit` 的七条结果包含未来时间和未确认记录，限离线排查。只把 `window` 的两条确认记录交给后续特征处理。两种命令均先在内存校验全文件。无有效匹配时窗口为空。错误摘要、截断、混入旧时钟段、重复交付或矛盾锚点会拒绝处理。保留输入，核对证据副本、分段和单位后换新输出名重试。不会自动补齐时间。

### Evidence contract · 证据约定

- `kinet.clock-evidence/1` binds exact Kinet/1 JSON or CSV bytes via `recording_sha256`. All timestamps and uncertainty radii are integer **ns**. The reference names a common monotonic timeline for reception, anchor availability and decision. One proof covers one sequence, epoch and predictor. A reset starts a new sequence with new anchors. Each input file is bounded to 16 MiB for signals and 2 MiB for evidence, at most 4096 selected packets.
- `anchors` identify device, clock, epoch, anchor ID and local source stamp. The reference interval is the stated reference stamp ± uncertainty, capped at reference reception. Use at most eight anchors per domain. Only anchors received by the decision contribute to the fit. The sample simulates camera +250 ppm, IMU −200 ppm and processor +100 ppm. Kinet fits an affine map per domain under ±500 ppm with exact rational arithmetic. It needs three distinct anchor ticks, at least one second of span, anchor age at most two seconds and interval width at most two milliseconds. This is a conditional bound under those assumptions, with no probability or hardware guarantee.
- A receipt binds stream and counter within that epoch. Completion and predictor delivery are separate ordered readings on the same monotonic processor clock. Missing proof stays unknown. Require capture upper bound ≤ reception ≤ readiness lower bound, local completion ≤ local delivery and delivery upper bound ≤ decision. Check worst-case age from the earliest capture against the Kinet clock limit. Report all qualified rows by stream and counter. No automatic nearest-neighbour choice.
- 输出区间均在公共参考时钟上，向外取整。视觉、IMU 和处理端分别校准。资格取决于锚点来源、同步误差和分段内的恒定漂移假设。处理完成与实际交付必须共用单调时钟。时钟跳变应另起序列和纪元，禁止复用旧锚点。证据不足时保留未知。日志中的采集、到达和计算完成都不能单独证明已交付。
- `kinet.clock-audit/1` includes offline timing metadata even for future or unconfirmed packets. Never feed the audit to a predictor. Only `kinet.clock-window/1` returns values. The whole-file read checks integrity offline. This does not isolate future bytes from the process or certify a live device. Output files are created without overwriting earlier work. On a digest or epoch error, check the originals and retry with the correct proof.

### Python SDK

```python
from pathlib import Path
from kinet.clock_window import window

report = window(Path("trial/signals.json").read_bytes(), Path("trial/first.json").read_bytes(),
                evidence_sha256="21d913a82a2611fddcf9088015ae7ec17f48d268408a660e48bc0d1c8bf716dc",
                seq="first", epoch=0, predictor="pose", as_of_ns=2500000000)
print([(r["stream"], r["n"]) for r in report["rows"]])
```

For CSV use `kind="csv"` and the separately pinned proof for those bytes. Synthetic tests enumerate feasible intersections in absolute coordinates independently of the runtime solver. No external client or device certification is implied.
