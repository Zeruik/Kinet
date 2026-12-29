# Desk timeline · 桌面观测时间轴

Development source checkpoint. Use Python 3.11+ from the checkout root. On Windows replace python3 with py -3. Only synthetic, non-control data. No packages or network needed for import.

开发分支源码示例，三个虚拟来源分别记录桌面照度、物体质量和台面温度。请使用新目录，导入失败时保留原件，忽略不完整的输出并换目录重试。

```sh
python3 -I -S -B tools/desk.py demo sources
python3 -I -S -B tools/desk.py import sources c20f1508f7092382ad1046bde0d32d355b2fc07b0d80f7df711282c5bed4255d review
python3 -I -S -B tools/desk.py verify sources c20f1508f7092382ad1046bde0d32d355b2fc07b0d80f7df711282c5bed4255d review
```

Open review/timeline.html. Pick the light cell at 1000–2000 ms. Confirm the late proof at 2001 ms. Select sources/light.jsonl under Check original stream. The page checks the file and the selected LF-terminated line locally with Web Crypto. Use the CLI to recalculate **all** outputs and check the proof file. A matching digest alone cannot establish authorship, authorization or signal accuracy.

打开 review/timeline.html，点击 1000–2000 ms 的照度单元格，对照 2001 ms 的确认时间。选原始 light.jsonl 核对文件和原行。点质量栏核对重置前后的分段序号。页面显示回顾性证据，完整复算请用 verify。文件摘要不能证明来源、授权或精度。

| Reference ms | Eligible / observed | Diagnostic |
|---|---:|---|
| [0,1000) | 4/5 | Two light events arrived out of order. Light sequence 2 is absent. [993,1003] crosses the boundary. |
| [1000,2000) | 0/3 | Late light, missing mass confirmation, unknown surface readiness |
| [2000,3000) | 3/3 | Confirmation at 3000 accepted. Mass sequence restarts in epoch 1. |
| [3000,4000) | 1/3 | Missing mass value and inconsistent surface arrival |
| [4000,5000) | 0/0 | All streams absent |

## Interface · 接口

```python
from tools.desk import analyze
windows, audit = analyze("sources", "c20f1508f7092382ad1046bde0d32d355b2fc07b0d80f7df711282c5bed4255d")
assert audit["windows"][1]["counts"] == {"light": 0, "mass": 0, "surface": 0}
```

- kinet.desk/1 is a Kinet profile using UTF-8 JSON Lines, one object per line ending in LF. The generated plan.json declares three source domains, fixed epochs, width and count, elapsed reference milliseconds and exact SHA-256 pins. Pin the reviewed plan through an independent channel. Never silently replace it with a new digest after an error.
- One file per source. Native integer values are lx, g and mCel (0.001 °C). Each record declares source, epoch, seq, unit, tick, value, received_ms and available_ms. Null value or availability means unknown. The separate proofs.jsonl joins on (source, epoch, seq) and the raw line digest including LF. Missing proof means unknown. Duplicates, orphan proofs, mismatches, undeclared units and truncation reject the import. Input order need not be capture order.
- Map a tick with ms × 1, cs × 10 or s × 1000, add offset_ms and expand by ±error_ms. Explicitly declare a new epoch after a reset. Epoch assignments and error bounds come from the reviewed plan and records. No clock estimation or drift correction. A gap means absent sequence IDs between observed IDs within one epoch. It cannot prove physical loss.
- kinet.desk-window/1 preserves each eligible sample once, sorted by capture bounds and identity. Require the whole capture interval inside [start, end) and capture upper ≤ received ≤ available ≤ confirmed ≤ end. Unknown or late records stay out. No carry-forward, interpolation or automatic repair. A crossing interval is counted once under its lower bound only for diagnosis.
- Feed a consumer only the released line of windows.jsonl for its decision. The complete file contains later windows. This offline tool does not isolate processes. The retrospective kinet.desk-audit/1 report binds the complete output and each window, original row, proof and plan. Do not use audit, HTML, exclusion labels or future file digests as model inputs.
- Limit 64 KiB plan, 128 windows, 16 epochs per source, 1 MiB and 4096 lines per stream including the shared proof file, 2048 bytes per line. A fixed fixture reference in tools/desk_peer.mjs uses Node.js 22+ to independently recompute the windows from the raw records. It assumes the checked example profile.
- 0.10 research exchange remains world_xy acceleration and vision only. 0.11 climate uses a temperature/humidity CSV with age-limited reuse. Desk does not convert either format. Use their original readers.

原始行按源、时钟段和序号唯一标识，确认文件另以含 LF 的原行摘要绑定。采集误差区间完整落在左闭右开窗口内，采集上界、接收、处理完成和确认依次成立，确认不晚于决策才纳入。确认未知、迟到或跨界均排除。内部序号缺口不能证明物理丢包。重置后须显式声明新段，不估计漂移。第二窗有记录但全部不可用，第五窗完全断流，均不补值。预测时只交付对应的 windows.jsonl 行，完整文件、事后报告、原行位置和整档摘要不得用作预测特征。本工具不提供进程隔离，不迁移旧版两种格式。
