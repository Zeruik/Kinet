# K55 · 台面资料接收 / Independent data-only recipient

只读合成照度、台面温度与质量。无模型、设备或外部服务。接收者不需要原始观测目录、历史报告或发送者的 Python 进程。请先区分三件事。

- **使用授权**要在文件之外核实。未经授权不得使用。勾选或命令行确认只记录本次操作意图，不证明授权。
- **来源证据**由独立保存的 sources.json 摘要锁定。分组、会话、分区、时钟文件与人工审核账本均受约束。
- **时钟映射批准**另有生效和撤回时间。只有来源证据与映射都有效时，联合状态才有效。有效空窗、未知、已撤回含义不同。不得以历史补读填空。

## 无需生成数据的演示 / Start with the fixed fixture

Repository paths below assume a project checkout. Use Python 3.10+ or Node 22+. Only use the bundled [synthetic files](../examples/tabletop/) for this example. The strings below are reproducibility pins. For a real transfer of synthetic exercises, obtain them from a trusted independent record, never by hashing an untrusted incoming folder.

| What the recipient retains | SHA-256 |
|---|---|
| Origin sources.json | `4f50fcd79d9df6b8a47528f3317918974f800d2db73c3ff3ee2cbf2fba81dea4` |
| First ticket at 3000 ms | `85b37732f208413a55a6ccff72830941de6ac39e43667052eaf34ce88f50f6e6` |
| Revised ticket at 5000 ms | `1a675bbc7985a233f9f6add78cb69c7cecff7c54644e7865acd7fbed0d70cd48` |
| Expected revision receipt | `dad266b1b6b297f84d467885ba4ddf81c298d9e050d6983af4c3ae537e8bdb68` |

```sh
python -I -S -B tools/tabletop.py gui
python -I -S -B tools/tabletop.py receive examples/tabletop/first/ticket.json examples/tabletop/first/causal.json 4f50fcd79d9df6b8a47528f3317918974f800d2db73c3ff3ee2cbf2fba81dea4 85b37732f208413a55a6ccff72830941de6ac39e43667052eaf34ce88f50f6e6 --authorized --save first-received.json
python -I -S -B tools/tabletop.py receive examples/tabletop/next/ticket.json examples/tabletop/next/causal.json 4f50fcd79d9df6b8a47528f3317918974f800d2db73c3ff3ee2cbf2fba81dea4 1a675bbc7985a233f9f6add78cb69c7cecff7c54644e7865acd7fbed0d70cd48 --authorized --previous examples/tabletop/first/ticket.json --previous-pin 85b37732f208413a55a6ccff72830941de6ac39e43667052eaf34ce88f50f6e6 --verify examples/tabletop/receipt.json
node tools/tabletop.mjs examples/tabletop/next/ticket.json examples/tabletop/next/causal.json 4f50fcd79d9df6b8a47528f3317918974f800d2db73c3ff3ee2cbf2fba81dea4 1a675bbc7985a233f9f6add78cb69c7cecff7c54644e7865acd7fbed0d70cd48 --authorized examples/tabletop/first/ticket.json 85b37732f208413a55a6ccff72830941de6ac39e43667052eaf34ce88f50f6e6
```

Windows 可用 py -3，Linux 可用 python3。Tk 界面选 next/ticket.json 与 next/causal.json，分别填写来源摘要和修订后的凭据摘要。选择之前独立保管的 first/ticket.json 并填上版摘要。确认仅用于获准的合成核查，再点「验收资料」。另存新的接收回执，关闭后重新选择同一批资料，点「重开复验回执」。原件、旧回执和上版凭据不得被新结果覆盖。首版验收不填上版信息。如果期待接续，必须填写上版，不能将对方重发的首版当作接续。选择文件对话框中的取消不会发布结果。

The first receipt covers 12 observations, the second 13 in total, not 13 additional observations. In the revision room0 loses its mapping at 4000 ms. Room1 loses source evidence at 3000 ms. Room2 first has mapping approval at 1500 ms. Room3 gets approval at 4100 ms but never has source evidence. Its 5000 ms frame remains unknown. The four sessions form three synthetic bench groups. Both bench1 sessions stay in development. Bench2 and bench3 stay in holdout. There is no fitting, prediction or evaluation.

For a Node-only station copy tabletop.mjs, desk_dataset.mjs and desk_projection.mjs from tools together. Supply only the two incoming files, locally retained previous ticket if applicable, and independent pins. Node writes canonical receipt bytes to stdout on success. Use Python --save for exclusive, no-overwrite saving. Python --verify recomputes against the original inputs. A refusal exits nonzero, reports unknown and supplies no successful receipt. Missing authorization, mismatched sources and corruption are not empty datasets.

## Send a new revision / 发送方复现

```sh
python -I -S -B tools/tabletop.py demo lab
python -I -S -B tools/tabletop.py issue lab/origin 4f50fcd79d9df6b8a47528f3317918974f800d2db73c3ff3ee2cbf2fba81dea4 lab/revision.json d4017d1743671e95dd238bb5fcba78549da307dcade20752ef2553f7f2477ed6 5000 reissued --prior lab/first/ticket.json --prior-pin 85b37732f208413a55a6ccff72830941de6ac39e43667052eaf34ce88f50f6e6 --authorized
```

The demo generates scripted synthetic decisions only. The sender replays [K54](DESK-DATASET.md) from the pinned original ledgers. A separate kinet.tabletop-approval/1 names the synthetic-tabletop-inspection scope and source digest. Each entry binds its session, group, split and clock digest, approved_ms and withdrawn_ms. Unknown is null. Start at the later of the two independent approvals and stop at the earlier withdrawal. An absent or empty overlap is never usable. Upon revision only new previously unknown policy times strictly after the previous cut may be appended. Replacing the raw source or correcting a prior fact requires a distinct, explicitly reviewed branch.

The 64 KiB kinet.tabletop-ticket/1 carries sources, approval and ordered cuts (at_ms and digest). Each digest covers an exact canonical kinet.tabletop-causal/1 file. Both readers reconstruct every earlier cut by trimming frames and hiding future state timestamps. The immediately previous independently pinned ticket must match all prior cuts and the source. Keep each verified predecessor. The receiver can detect inconsistent bindings, not coordinated replacement of the independent trust record, legal permission, truth, completeness, freshness or rollback to an older trusted branch. The ticket and kinet.tabletop-received/1 receipt contain review metadata and must never be fed back as causal records. A retrospective report is explicitly excluded. The receiver does not read raw records to prove their existence.

Use a fresh output directory. The causal file is published first and the ticket last. Never accept an incomplete directory. The directory as a whole is not a filesystem transaction. Store origin, policy and independent references separately. Reopen with the correct scope. The original cut remains historical evidence after withdrawal, not a renewed right to use it.

## Bounds and checks

Up to 16 sessions, 64 one-second frames per session, 512 included rows and 32 shared anchors per session. A cut may be at most 4 MiB. Files are validated in memory. Rechecking every earlier cut costs additional serialization and hashing. No streaming, peak-throughput or hardware claims.

```sh
python -I -S -B tools/tabletop_trial.py checks --tk
python -I -S -B tools/tabletop_trial.py checks-headless --python-only
```

The trial creates separate producer and receiver directories. Add --foreign followed by paths to data-only legacy fixtures to test old versions. K55 initially checked 19 negatives. The packaged trial adds the raw structural cut, its report and a truncated revision for 22 negatives before optional legacy files. With six additional fixtures each reader refused 25, including the older exchange manifest, climate mapping, Desk retrospective, Indoor history and window, and K54 retrospective. In a negative control a self-rehashed changed group passed K54 structural validation. K55 rejects it even after the sender-side cut hash is updated against an unchanged independent roster.

Windows Python and Node plus Ubuntu WSL x64 Python produced identical 977-byte receipts. First ticket and cut were 2114 and 6606 bytes. Revised ticket and cut were 2205 and 7741 bytes. A single WSL Python child verifying the revision and saved receipt took 185.2 ms including process startup, with a 22616 KiB child peak RSS. One Windows Node revision read reported 43516 KiB peak RSS. Different operating systems and work, no relative performance claim. WSL reported a configuration warning, unchanged. Windows Tk used mapped widgets with controlled filenames for cancel, save and reopen. Native file dialogs, Linux GUI, native Linux Node and ARM were not tested in this milestone. Local development only.
