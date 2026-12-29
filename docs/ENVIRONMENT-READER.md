# K58 · 环境观测归档查询 / Environmental archive reader

只读 [K57](ENVIRONMENT-PAGES.md) 合成环境观测，不迁移旧版。使用新目录生成样例。以独立记录核对来源摘要，完整核验后把检查点文件与摘要分开保管。索引损坏时在新位置重建，不要把来件重算的摘要当成可信凭据。

```sh
python -I -S -B tools/environment_pages.py sample raw 4099
python -I -S -B tools/environment_pages.py import store PIN raw plain
python -I -S -B tools/environment_index.py inspect store PIN --save pages.json
python -I -S -B tools/environment_index.py query store PIN bench-a day1 mass 2400 2700 2700 --index pages.json KEY
python -I -S -B tools/environment_index.py inspect store PIN --index pages.json KEY
python -I -S -B tools/environment_index.py restore store PIN raw new-copy
python -I -S -B tools/environment_index.py gui
```

Use py -3 on Windows or python3 on Linux. For this exact fixture PIN is `0633c48545ab3202c52ebd499a6970335026ac4c6c875af73473a436145e3d6e`. The independently reproduced plain KEY is `4985a71b60acaec76df813e1ee1615face27ca63b2ccb6462cb12bd5d00e1748`. Compressed sizes can vary by zlib implementation. The GUI uses the same fields. 另存检查点 always rebuilds from the archive. 完整核验 with both index fields checks against the retained checkpoint. 全读查询 ignores the index. 索引查询 requires both fields. Choose the original raw folder and a new directory name for recovery. No repair in place.

## What the results mean

An index is a detached, canonical kinet.environment-index/1 object. It binds the exact manifest digest, codec, total and verified prefix and ordered page sizes. For each source the bounds are minimum and maximum capture and earliest visible time over rows with both value and visibility. No monotonic time assumption. Use only a locally built or independently verified index with a separately retained digest. A fabricated but self-pinned directory can omit records. Digests do not prove identity, permission or completeness of source observations.

Full inspection verifies contiguous pages against the independent manifest. partial means a missing suffix without proof of previous completion. A retained checkpoint can show truncation. gap means missing interior pages. damaged means a page could not be validated. Unreadable or mismatched metadata is refused as unknown. Temporary files count separately and never advance progress. Prefix checkpoints cannot serve queries. The archive and source must be trusted, quiescent local directories.

Bounded query checks inventory and sizes, hashes and validates every selected page. Same-size damage outside selection can go undetected. The result explicitly reports unchecked pages unknown. Full query validates all pages. The data-only kinet.environment-selection/1 result includes only the exact group, session and source with capture in the inclusive interval and known visibility no later than the cutoff. Null values and unknown delivery are excluded. No imputation or historical report input. Limit 512 matches, narrow the window on refusal. Compare only data for early-window invariance. Page numbers and verification scope are diagnostics, never observation features. Neither mode physically isolates future records. This is not a Tabletop handoff, a training set or evidence of delivery to another application.

Restore builds a new plain archive from the independently pinned raw folder, even if the damaged store is unreadable. The store argument protects its location. It is not a data source. Existing destinations are refused. A failed rebuild may leave a partial new directory. Use K57 status to inspect it, then resume only with the matching source. No automatic deletion or power-loss guarantee.

## Reproduction and local evidence

```sh
python -I -S -B tools/environment_checkpoint_trial.py sync-test
python -I -S -B tools/environment_index_trial.py checks --tk
python -I -S -B tools/environment_read_cost.py timings
```

Omit --tk on headless systems. Windows Tk used mapped buttons with controlled dialog returns. Cancellation, detached rebuild, bounded results, complete rejection of damaged data and restore to a fresh directory passed. Native choosers and Linux/ARM GUI untested. Windows CLI recorded 39 refusals including eight additional K57 legacy probes. Plain and compressed pages were independently reassembled and checked against the source. Both were compared to direct source filtering for three channels and four windows. Same-size corruption of page 10 preserved a scoped result over pages 0 and 1 with unknown remaining integrity. Full read failed. A child exited just after syncing page two and before publishing it. Verification counted one temporary file and 256 committed records. Resume reached 1025 without changing page one. A different final measurement changed the later selection while preserving the earlier bytes.

Windows x64 local synthetic sample, 16384 rows, plain codec, 64 pages. The mass query over 49800–50800 ms at 50800 returned 28 matching rows. Fresh processes in ABBA BAAB order including startup. Full wall ms 504.6, 506.5, 785.5, 646.1. Indexed wall ms 214.6, 212.7, 282.4, 251.6. One initial build took 1311 ms and 7471 bytes. Separate Python allocation peaks were 134564 and 166588 bytes, excluding native allocations and process RSS. Only one page of payload was read with the index. Directory work still scales with page count. Caches and host load uncontrolled. Index build cost, additional memory and weaker coverage can outweigh gains, especially for a single query. No throughput or platform-wide claim.
