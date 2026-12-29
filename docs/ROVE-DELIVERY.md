# K49 · 核对单读者历史 / Review one closed synthetic journal

[Preview 2 guide](https://github.com/Zeruik/rove-runtime/blob/cae7786bd8b334e75f8da869e55b8a87fe17a4c1/docs/ROOM-SDK.md) · [Fixed acceptance](https://github.com/Zeruik/rove-runtime/blob/cae7786bd8b334e75f8da869e55b8a87fe17a4c1/evidence/room-preview2.jsonl) · [RN1 archive](ROVE-HISTORY.md)

Rove Observation SDK v1 Preview 2 (TechABJ, MIT) is a source preview. Kinet independently implements a restricted reader from the published format. No upstream package was executed or bundled. The upstream fixed archive and outcomes inform the example. Session, offer clock values, markers, gap grouping and packet bytes here are independently synthetic. These are not captured SDK traces. No live interop claim.

| Evidence / 证据 | Accepted meaning | Limits |
|---|---|---|
| Sealed RN1 file, fixed lab body | Nine observations recorded, six temperatures and three humidity readings | No session identity or delivery implied. Same bytes recur across sessions. |
| RDJ1 header and markers | One initial reader, generation 1. Each marker binds a big-endian uint32 end offset and 32-byte SHA-256 of one LF-terminated frame. | Require a separately trusted combination digest and expected session and slot. Neither proves authorship, authorization, latest state or absence of common rollback. |
| RFM1 observation | Simulated reader handoff of an exact row at or after source visibility, strictly before capture + 8 ms | The source visible time and handoff are in sim_ns. Cannot infer prediction readiness. |
| RDR1 processed | Only the immediately preceding unmatched observation with the same session, reader, generation, kind and sequence | Packet elapsed ns is measured from the evidence owner's local timer. Submission after processing gives no exact completion instant or mapping into simulation time. |
| Expired, gap and revoked | Source age at least 8 ms takes precedence over queue age. Gap and expiry skip processing. Rows beyond revocation stay unknown. | No fill, automatic retry or inference from history. History packets are outside this journal subset. |
| RQS1 progress and RLC1 counts | Out of scope. Counters include log frames and can be missing. | Neither joined status nor a confirmation count identifies all processed rows. No recovery of uncertain admissions. |

## 离线复验 / Offline reproduction

Use Python 3.10+ and Node 22+ in a trusted offline workspace. Use a fresh directory and immutable regular files. Run from the Kinet repository root. The trial generates five controls, negative cases and the offline page. The second command explicitly confirms historical use and writes a new report. The third independently verifies it.

```sh
python -I -S -B tools/rn_delivery_trial.py room2
python -I -S -B tools/rn_delivery.py room2/normal abcdef0123456789abcdef0123456789 ordinary 3d1f90ce67d6b42a060ab2a62b6ed89b890f637cf545e2f492aa40c03a79ef46 review.json --history-only
node tools/rn_delivery.mjs room2/normal abcdef0123456789abcdef0123456789 ordinary 3d1f90ce67d6b42a060ab2a62b6ed89b890f637cf545e2f492aa40c03a79ef46 review.json
```

打开 room2/review.html。选择 normal/archive.rn1、normal/ordinary/events、normal/ordinary/marks，填入上方会话编号、读者及组合摘要，勾选仅核查历史后验证并下载。换文件、换读者或修改摘要会清空结果。固定示例的第 2 条送达后没有处理确认，第 4 条源端已过期，其余 4 条处理已确认。slow 的慢读者报告 6 条缺口。stop 的湿度读者撤销后第 3 条未知。before 和 limit 的第 1 条分别在队列年龄 7,999,999 和 8,000,000 ns 时核对。均不生成因果特征。

Only this synthetic profile is supported. The reader accepts ordinary or lagging (kind 1) or humidity (kind 2), one terminal end or revoked packet and no unmarked tail. At most 16 KiB events and 14 markers. All packet clocks are nonnegative safe JSON integers below 2^53. Canonical ASCII JSON has sorted keys, no spaces and one LF. The independent Kinet pin is SHA-256 of the canonical array below. Hashes are lowercase hex, file hashes include every byte. It is a Kinet trust input, not an upstream signature.

```text
["RDJ1",body_sha256,session,reader,kind,file_sha256,events_sha256,marks_sha256]
```

无独立摘要、未封口、缺失文件、时钟倒退、记录冲突或跨会话混用时拒绝导入。只有归档请使用 K48，所有交付仍未知。示例目录的 pin 文件只用于测试，不能用同目录中自算的摘要代替独立来源。保留原件供复算。kinet.rdj1-review/1 不可代替 0.10 研究交换、0.11 温湿度报告或 0.12 时钟审核回执。未实现跨读者联合封存核验、硬件或实际处理时延测量。
