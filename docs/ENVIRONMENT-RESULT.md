# K59 · 归档查询交接 / Verified selection handoff

仅合成室内台面资料，使用 [K57 归档](ENVIRONMENT-PAGES.md) 和 [K58 独立检查点](ENVIRONMENT-READER.md)。无外部服务。使用新目录运行，不替换原有文件。Windows 用 py -3，Ubuntu 用 python3。

## 演示 / Walkthrough

```sh
python -I -S -B tools/environment_pages.py sample raw 1025
python -I -S -B tools/environment_pages.py import store PIN raw plain
python -I -S -B tools/environment_index.py inspect store PIN --save pages.json
python -I -S -B tools/environment_index.py gui
python -I -S -B tools/environment_result.py save store PIN raw pages.json KEY bench-a day1 mass 2700 3300 3300 result.json
python -I -S -B tools/environment_result.py verify store PIN raw pages.json KEY bench-a day1 mass 2700 3300 3300 result.json --expected RESULT
```

Replace PIN, KEY and RESULT with these separately retained example digests. Only use them for this exact synthetic case.

| Item | SHA-256 |
|---|---|
| PIN | 5044c90560db08b7d13bb7cbf5c535079d2144d6c4d88724f6d0152a40890367 |
| KEY | c1b381d00d7ffaa8d24b2829cfbe7bb88272d4cd8af5e1e156dc99720deb9a05 |
| RESULT | 8ef2a2f06c72d3dae1b9534249239168585d74bb6689aa1f8f9029aeffb96da4 |

1. 在 Tk 界面选择 store，填 PIN。选择 pages.json，填 KEY。组填 bench-a，会话填 day1，来源选择 mass，采集起止和可见截止依次填 2700、3300、3300。单位是模拟毫秒。
2. 点「索引查询」。得到 16 条质量记录，单位 g。页码从 0 开始，定位页 1，未核实页 0、2–4。核对原件并另存时选择 raw，再选归档和原件之外的新结果文件名。取消可重试。单独保管结果摘要。
3. 重开时重新填写相同条件及独立保存的三个摘要，点「重开并复验结果」，选择原件和保存的结果。必须能访问原件、归档、检查点和结果。错误时不显示旧数据。不得将拒绝解释为空查询。
4. 检查点异常时先核实来源和归档。使用「另存检查点」在其他位置重建，再与独立保管的旧摘要比较。若无法还原可信检查点，不得替换旧摘要继续接收。更换来源、查询条件或存储版本请另存新结果。

## Read-only result contract

The preview reads only selected pages. Saving and reopening require a full pass over the archive, reconstruction of the directory, and a separate bounded pass over the original JSONL. Each original page is checked against the pinned manifest. Every eligible record is compared with the selection in sequence order. Unknown visibility, missing values and late records do not qualify. Times are inclusive. Inputs must be trusted local, quiescent folders.

kinet.environment-result/1 contains the source manifest SHA-256, original JSONL SHA-256, index SHA-256, lookup page numbers, full verified page count and a kinet.environment-selection/1 object. The latter binds the group, session, source, units, clock, capture bounds, visibility cutoff and selected rows. Verification regenerates and compares exact canonical bytes using independently supplied query parameters. No file paths or wall clock timestamps are persisted. The file is published without replacement and opened read-only for verification. No filesystem permission changes. Digests cannot establish identity, rights, truth or freshness. Never trust a digest recalculated from incoming files alone.

Only compare the selection when checking invariance under changes to future data. Full provenance digests intentionally change. This format requires the originals for acceptance. No automatic conversion, model input, retrospective import or third-party support.

## Evidence

```sh
python -I -S -B -X utf8 tools/environment_result_trial.py new-test --tk
```

Omit --tk for headless CLI. Windows Tk with mapped controls and controlled dialog paths exercised source selection, one-page display, cancel, save, close, reopen, original mismatch, correction and stale result clearing. Native file pickers were not tested. Windows and Ubuntu WSL CLI each refused 22 cases. Independent filtering of the raw records confirmed all 16 rows. Windows Tk and both CLIs produced identical 1623-byte files. Same-size damage outside the lookup page, altered original bytes, rehashed version changes and a structurally plausible wrong index were refused. A separately rebuilt matching index passed. Original and archive hashes were unchanged. The first stale-index test assumed a mass reading on the one-row tail page and raised KeyError. The corrected test removes the mass summary on unselected page 3.

For 1025 rows, a single fresh Python process per operation measured tracemalloc peaks after imports. Preview including index load and full reopen respectively used 141043 and 170190 bytes on Windows, 136817 and 165963 on Ubuntu WSL on the same mounted drive. Excludes native allocations and GUI. K58's larger benchmark and index overhead remain recorded separately. No new hosted CI, native Linux desktop or ARM verification. WSL configuration warning left unchanged.
