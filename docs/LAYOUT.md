# K08 · 离线分块实验 / Offline packing experiment

Development branch only. Use a fresh output directory. The installed 0.2.0 reader
deep-verified all 1,490 events in 15 blocks from the first command.

```sh
python -B -m kinet archive pack sample-archive examples/figure-eight.csv --block-events 128
python -B -m kinet archive inspect sample-archive --deep
python -I -B -S tools/layout_trial.py
```

仅开发分支支持此打包参数。SDK 用 archive.create(..., block_events=128)。
离线上限为 1 至 1024，每块仍受 256 KiB 和序列边界限制。显式选择后取消按时切块，
慢速输入可能更久才写出回执。默认打包和实时 ingest 仍在下一条记录到达时检查
250 ms 间隔。没有后台定时器。相同输入前期试验的索引出现 2655 和 2124 字节两种大小，
因此改用与写入速度无关的块边界。原有读者与共享因果夹具保持兼容。

## Windows · synthetic results / 合成对照

Four single-sequence six-second runs with seeds 101–104, 3,208 events in each layout.
Fixed 1,024 and 128 caps produced 4 and 28 blocks, 150,311 and 171,381 bytes.
Both omit the timer to isolate block size. Same warmed filesystem, one process,
no intentional competing load, no OS cache purge or host isolation. We alternated
the order of eight modes and reversed it on pass two. Each pass rotates through
four runs for 20 nonempty one-second windows. The second pass repeats the same
windows. Each timed result matched the independently sorted reception reference
exactly. The 40 observations per mode include repeats. The two p95 values show
run variability, not confidence limits. Overall p95 uses rank 38 of 40.
[Raw samples](evidence/layout.json) include coarse process CPU time, which can
round to zero on Windows. Timings cover synchronous retrieval, excluding setup.

| Cap | Mode | p50 ms | p95 ms | Pass p95 ms | Hits / misses | Python peak B |
|---:|---|---:|---:|---|---|---:|
|1024|direct|93.14|168.42|175.94 / 128.54|—|1708321|
|1024|cold|122.85|204.87|211.27 / 171.03|0 / 40|1922094|
|1024|repeat|39.12|62.48|72.14 / 50.28|40 / 0|1921892|
|1024|rotate|131.01|207.12|216.77 / 186.12|0 / 40|4572469|
|128|direct|34.07|52.61|54.23 / 45.78|—|517193|
|128|cold|46.42|88.53|89.15 / 69.06|0 / 80|686050|
|128|repeat|16.93|29.04|27.57 / 29.04|80 / 0|686552|
|128|rotate|48.97|75.36|75.36 / 70.03|0 / 80|897336|

Direct bypasses the experimental two-block LRU. Cold clears it before each
query. Repeat primes that exact window outside timing. Rotate keeps the LRU
between runs. Memory uses tracemalloc over four separate queries including
priming where applicable. It excludes native allocations and is not RSS.

跨四批轮换时，两个缓存槽在重访前已被替换。未命中还需构造键和复制事件，
因此不默认启用缓存。128 条直接读取的 p95 两轮相差 8.45 ms，未稳定低于 50 ms。
写入的字节数增加约 14%。在各自临时副本末尾截掉一个字节后，深检恢复的完整前缀
分别是预期的 2406 和 3174 条，状态均为 recovered。未模拟真实断电。
下一步在负载可控的独立主机上增加独立轨迹，并区分解压、校验、复制和索引耗时。

逐窗配对时，128 条直接读取比 1024 条直接读取快 39/40 次，差值中位数
58.42 ms。128 条直接读取仍有 4/40 次达到或超过 50 ms。相对 128 条直接读取，
轮换缓存有 34/40 次更慢，配对耗时增加的中位数为 15.95 ms。
