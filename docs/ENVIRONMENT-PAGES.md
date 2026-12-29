# K57 · 本地环境观测页 / Local environmental observation pages

开发检查点。仅合成台面光照、物体表面温度、质量。原始数据导入与 Tabletop 的研究切片交接相互独立。此工具不提供跨时钟校准、人员数据处理、训练、控制或旧格式迁移。Python 3.10+，图形入口另需本机 Tk。

## 离线实操 / Offline walkthrough

Use a fresh working directory for outputs. Run from the repository root. On Windows use py -3 and on Linux python3. No downloads. Use the trusted exercise pin below independently of the incoming directory. For other data keep an independent trusted record. A digest cannot establish accuracy, identity, ownership or permission.

```sh
python -I -S -B tools/environment_pages.py sample room 2051
python -I -S -B tools/environment_pages.py gui
python -I -S -B tools/environment_pages.py import lab PIN room plain --pause-after 512
python -I -S -B tools/environment_pages.py status lab PIN
python -I -S -B tools/environment_pages.py import lab PIN room plain
python -I -S -B tools/environment_pages.py asof lab PIN bench-a day1 240
```

将 PIN 换成 `6555a39e62c71705b2c43d0d556c665824d639adfca09f2db5ac8aeb6286b661`。用界面时选择 room 和另一个全新的空目录，粘贴摘要，选原文或压缩。导入中点取消，可在另一进程核对已提交页。重开时填写相同目录、摘要与存储方式，点击核对进度再续传。已提交页只读。核对中断不代表原件已被删除。CLI 的 --pause-after 使用整页边界，示例在 512 行后主动退出，返回码 2。Ctrl+C 可直接中断。界面与 CLI 使用不同测试目录。

## Contract

- A closed, single-session snapshot has manifest.json and raw.jsonl. Canonical sorted ASCII JSON with LF, integer values only, no extra fields. kinet.environment-pages/1 binds group, session, clock sim-ms, units light/lx, surface/mCel and mass/g, count and an ordered array of SHA-256 digests of exact page bytes. 1–65536 rows, 256 per page except the last, maximum 256 bytes per row including LF. Absolute sequence starts at zero across the three streams. No mixing of groups, sessions or clock domains. A different source or codec needs a new directory.
- Rows contain seq, source, capture, visible and value. Synthetic capture and first usable time are integer milliseconds in the same clock. Null visibility stays unknown. Null value is a missing measurement. Counts may overlap. asof requires a complete verified archive, exact group and session. For each stream choose the greatest capture then seq among visible times no later than the decision. Preserve a selected null, omit streams without a visible record. At 240 ms mass is null. No interpolation, expiry assumption or historical fill. This data-only observation lookup provides no proof of actual delivery. It scans all pages for integrity. It does not physically isolate later records.
- kinet.environment-store/1 stores the pinned manifest plus codec in archive.json. Sequential NNNN.page files contain exact source lines or one bounded zlib level-1 member each. Status revalidates a contiguous prefix without opening the source. Resume compares every earlier page to the pinned source before appending. Missing interior pages or corruption require a separate new archive. A lost suffix is indistinguishable from an incomplete import and can be restored only from matching input. The header can exist with zero rows. No completion claim from a header alone.
- Trusted local directories, single writer. A temporary file is flushed and synced before no-replace publication. A killed writer can leave a .kinet-*.partial file. It is ignored and never automatically deleted by recovery. Page publication requires no-replace rename on Windows or hard links on Linux. No power-loss or hostile filesystem guarantees. GUI cancellation is cooperative between pages, individual synchronous filesystem calls can stall. No unbounded live tail or random-access index.

## Reproduce

```sh
python -I -S -B -X utf8 tools/environment_trial.py check --tk
python -I -S -B tools/environment_cost.py costs
```

Omit --tk on headless systems. The independent reader reconstructs raw bytes and checks all page digests, compares seven decision times against a direct source scan, and exercises restart, retry, group/session mismatch, wrong digest, invalid sequence, missing pages, truncation, unknown time, wrong domain, future changes and trailing data. Only its own synthetic import child is terminated. The base run has 26 refusals. Additional --foreign files were the 0.10 exchange manifest, 0.11 climate mapping, 0.12 retrospective, two K52 records, Tabletop cut and ticket and K54 retrospective. These eight were passed with their actual hashes and rejected before archive creation. No other project required.

Windows x64 Python and Ubuntu WSL x64 Python on a Windows mount each refused 34 cases. Both stopped at 256 committed rows and recovered to 8192. The 2051-row sample preserved 90 missing measurements and 121 unknown visibility times. Windows Tk used mapped widgets with paths entered programmatically. Cancellation, status from another process, reopen, wrong digest and corrected resume succeeded. Native choosers, Linux GUI and ARM untested. WSL configuration warning unchanged.

## Matched costs

8192 rows, 32 pages, manifest 9b22680680b72a71d2ebf57b7bfb90293cb3a3aa860416a63c2c4d13d404e097. Alternating ABBA BAAB, fresh directories and processes, identical sync and verification requirements. Import and full asof 50000 wall milliseconds include interpreter startup. Four trials per codec on a shared machine, no cache flush or load isolation. Disk is logical archive file bytes, excludes original input and filesystem allocation. Peak Python allocations from one separate tracemalloc import exclude native allocations and process RSS. Both formats returned identical query bytes per platform.

| Host / codec | Archive B | Import ms | Read ms | Peak traced B |
|---|---:|---|---|---:|
| Windows plain | 613156 | 341.8, 216.7, 216.2, 226.5 | 609.5, 592.5, 586.1, 565.0 | 143660 |
| Windows zlib | 108558 | 240.6, 210.7, 239.4, 228.3 | 393.4, 209.0, 210.6, 218.2 | 375087 |
| WSL plain | 613156 | 780.4, 636.1, 622.3, 577.1 | 890.8, 1061.9, 1455.2, 762.2 | 154833 |
| WSL zlib | 108558 | 766.8, 767.8, 672.5, 637.8 | 713.8, 764.4, 622.4, 732.9 | 387278 |

Median import changed from 221.6 to 233.85 ms and 629.2 to 719.65 ms. Median full scan changed from 589.3 to 214.4 ms and 976.35 to 723.35 ms. Compression saved about 82% of logical archive bytes on these repetitive inputs while increasing traced allocations. Keep plain as GUI default. No general throughput or native Linux claim. An earlier exploratory run before preserving the latest null gave different timings and remains in local logs.
