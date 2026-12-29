# K51 · 室内证据工作台 / Indoor evidence workbench

**本地开发工具，限定合成室内温湿度。** 用户必须从独立渠道核对预期会话、读者、整份证据簿摘要、校准来源和误差。软件不估计未知映射。Rove Preview 1 的历史归档和 Preview 2 的日志均缺少这套证据，仍产生零因果特征。工具不接受旧报告作为证据簿，也不改写任何旧档。

## 上手 / Quick start

在仓库根目录运行。使用 Python 3.10+，桌面另需 Tk。以下文件名须不存在。演示摘要只对应本例，不是外部身份或准确性证明。

```text
python -I -S -B tools/evidence_book.py demo room.json
python -I -S -B tools/evidence_book.py gui
```

1. 选择 room.json。独立 SHA-256 填入 `2466fd9c5d923e08b45a467b2ec31f845876762075e6baa4d0c799d2fda3a454`。会话为 `0123456789abcdef0123456789abcdef`，读者为 `desk-a`。
2. 旧锁窗留空。输入决策时间 6000000，点「预览新决策」。核查校准来源、区间、漂移和可知时间。表中「—」表示没有对应证据。确认后另存 first.json。
3. 将 first.json 选为旧锁窗，输入 6200000，预览并另存 second.json。首条回执已撤回。必须保留 first.json 和可信摘要。旧锁窗留空表示独立新建，不能证明接续。
4. 关闭后重新打开，重新选入原件、独立摘要、会话、读者和 second.json。点「复验旧锁窗」。此操作使用锁内决策时间，忽略新决策输入。核对第 1 条的撤回原因和时刻后，勾选确认，导出已锁窗口。只将该窗口用于合成对照，锁窗文件是回顾材料，可能包含在决策时尚不可知的拒绝信息。
5. 如需接续，选最新可信锁窗，按下表时间依次预览、另存。任何输入变更都要求重新核对。若证据簿后来追加了修订，须取得它的新独立摘要。原档和每个旧锁窗单独保留。

## Semantics

The canonical ASCII JSON book uses the [K50 encoding and evidence fields](CLOCK-EVIDENCE.md), one immutable base and at most 64 changes, up to 128 KiB. Root keys are schema (kinet.indoor-book/1), base and changes. Never retrofit a historical log as a base. Generate the fixture for an exact example. A trusted provider must issue a new independently pinned book for each amendment.

Each change repeats session, reader and epoch, carries strictly increasing at in sim_ns, and binds previous to SHA-256 of the canonical base or preceding change including LF. Use a new book for a clock reset. No measurement edits. A positive seq selects an existing row. withdraw clears its receipt, correct supplies a full same-row receipt with confirmed equal to at. Sequence zero targets calibration. suspend clears it, calibrate supplies an independent mapping with known equal to at. Clearing uses null. Revisions are effective at their observation time, inclusive. Gaps in evidence stay unknown. A later correction cannot claim an earlier confirmation.

A lock (kinet.indoor-lock/1) binds the base, applicable change chain, assessment, decision and window hash. The full book is checked before use. Invalid suffixes block import. Valid future changes never alter prior locks. Extend recomputes the previous lock byte for byte and requires a later decision. A conflicting prefix requires the original book for verification. A lock does not authenticate the newest branch, prevent coordinated replacement or certify the calibration. Keep the trusted original and external pins. New files use exclusive creation. No physical power-loss guarantee.

| Decision sim_ns | Eligible sequences | What changed |
|---:|---|---|
| 6000000 | 1, 6 | #2 confirmed one ns too late, #3 straddles cutoff |
| 6150000 | 1, 2, 3, 6 | #2 and #3 now confirmed |
| 6200000 | 2, 3, 6 | #1 withdrawn |
| 6300000 | 2, 6 | Wider calibration makes #3 latest readiness 6200400, after confirmation 6100000 |
| 6500000 | 1, 2, 6 | New #1 receipt |
| 6600000 | empty | Mapping suspended, no fallback |
| 7000000 | 1, 2, 3, 6 | New narrower calibration. #4 readiness and #5 receipt still missing |

## CLI and independent check

```text
python -I -S -B tools/evidence_book.py lock room.json PIN SESSION desk-a 6000000 first.json --accept-bounds
python -I -S -B tools/evidence_book.py extend room.json PIN SESSION desk-a first.json 6200000 second.json --accept-bounds
python -I -S -B tools/evidence_book.py verify room.json PIN SESSION desk-a second.json --accept-bounds
python -I -S -B tools/evidence_book.py window room.json PIN SESSION desk-a second.json window.json --accept-bounds
python -I -S -B tools/evidence_book_trial.py checks --tk
node tools/evidence_book_oracle.mjs checks --tk
```

Replace PIN and SESSION with the example values above. Omit both --tk flags for headless use. The independent Node 22 BigInt oracle checks only the frozen sample. It does not import Python logic or claim to validate arbitrary books.

Windows Python 3.12.10 and already-running Ubuntu WSL x86_64 Python 3.12.3 on the same Windows volume produced identical bytes across all seven locks and seven windows. Windows Node 22.23.2 independently matched both sets. Backfill, session, reader, epoch, duplicate time, changed predecessor, misbound correction, stale lock and overwrite checks passed. Windows Tk used mapped widgets with programmatic button actions and test paths substituted for native dialogs. Save cancellation, restart, lock recheck, rejection display, export and input invalidation passed. Native chooser, independent Linux desktop and ARM GUI untested. No performance or hardware inference.
