# K08 · 挂载卷延迟 / Linux storage controls

[Previous codec comparison](STAGES.md) · [Raw measurements](evidence/storage.json) · [CI](https://github.com/Zeruik/Kinet/actions/runs/52199110113)

Run `python3 -I -B -S tools/io_trial.py` on Linux with memfd support in the
project tree. One worker, one archive, no extra load generation, no concurrent
queries, retries, eviction, trimming or OS cache flush. Each trial builds the
same synthetic input, 3,208 events and 28 blocks, and hashes the concatenated
payload, receipts and index. Four independent runs alternate over 20 nonempty
one-second receipt windows. Even windows start with disk, odd with memfd.
Each query is immediately repeated. Every query reopens files without a Kinet
cache and compares all returned events with the reference outside timing.
The filesystem may already cache bytes after creation. Switch and repeat
measure application access patterns, not cold disk and warm disk.

WSL 使用现有项目所在的 v9fs 挂载卷。匿名 Linux 内存文件副本只替换合成样例的
打开与读取，路径、链接、文件属性检查仍落在原目录。数据逐字节核对，保留查询
时的摘要、回执、结构与时序检查。探针只在自己的单进程内临时替换读操作。
memfd 不是本地持久磁盘。项目目录内无独立 WSL 本地磁盘，因此另测云端
Ubuntu 虚拟机的工作目录。两台主机不构成只改变文件系统的严格对照。

## Serial measurements / 串行实测

Milliseconds per query, p50 / nearest-rank p95 (rank 19 of 20). File stages
are elapsed time inside the corresponding calls including waits and scheduling.
Metadata includes traversal, link and regular-file checks. I/O covers seek, tell,
read, readline and close. Remainder includes validation, parsing and instrumentation.
Thread CPU overlaps the stages. Do not sum percentiles.

| Host | File | Access | Elapsed | CPU | Metadata | Open | I/O | Remainder |
|---|---|---|---:|---:|---:|---:|---:|---:|
|wsl_one|disk|switch|49.38 / 83.00|10.78 / 14.57|17.49 / 66.03|6.36 / 17.73|13.19 / 30.31|8.19 / 11.51|
|wsl_one|disk|repeat|44.89 / 70.01|10.52 / 16.06|15.53 / 25.52|6.88 / 13.94|10.98 / 30.53|7.91 / 13.28|
|wsl_one|memfd|switch|26.33 / 56.28|8.55 / 12.49|17.48 / 50.84|0.21 / 0.28|0.11 / 0.19|7.04 / 9.98|
|wsl_one|memfd|repeat|27.54 / 81.70|9.00 / 13.27|18.35 / 75.05|0.19 / 0.34|0.12 / 0.20|7.14 / 11.91|
|wsl_two|disk|switch|160.74 / 407.52|11.20 / 16.02|71.52 / 152.28|29.85 / 93.76|59.86 / 165.16|6.96 / 13.24|
|wsl_two|disk|repeat|130.17 / 308.61|11.01 / 16.70|50.29 / 138.69|19.75 / 70.97|40.97 / 158.43|7.81 / 12.46|
|wsl_two|memfd|switch|76.99 / 181.21|8.68 / 10.64|69.69 / 175.84|0.19 / 0.21|0.09 / 0.14|6.24 / 8.18|
|wsl_two|memfd|repeat|103.86 / 294.76|10.39 / 18.60|94.83 / 285.55|0.22 / 0.40|0.11 / 0.18|8.09 / 16.60|
|hosted|disk|switch|3.85 / 3.95|3.85 / 3.96|0.08 / 0.09|0.04 / 0.05|0.04 / 0.05|3.69 / 3.79|
|hosted|disk|repeat|3.85 / 3.94|3.85 / 3.94|0.08 / 0.09|0.04 / 0.06|0.04 / 0.04|3.69 / 3.75|
|hosted|memfd|switch|3.86 / 3.90|3.86 / 3.91|0.08 / 0.09|0.04 / 0.04|0.04 / 0.05|3.70 / 3.75|
|hosted|memfd|repeat|3.85 / 3.87|3.85 / 3.87|0.08 / 0.09|0.04 / 0.05|0.04 / 0.04|3.70 / 3.72|

## 解释与边界 / Interpretation

All three archives matched SHA-256
`4a4b7aeb7ae6b16840937a30ade79094183ff6bdcc4a097d059f9da5fe482d8b`.
All runs used CPython 3.12.3 and four available logical CPUs. One-minute load
at completion was 0.58, 0.74 and 0.27 respectively. Interpreter version is
controlled here. Other Python versions were not benchmarked. The Ubuntu 24.04
x64 hosted VM reported the ext filesystem family via stat (ext2/ext3 label).
This does not distinguish ext4. Its virtual CPU, storage and scheduler differ
from the office laptop. No physical desktop or board is implied.

两轮 WSL 挂载卷查询中，路径检查、打开和文件读操作合计占单次耗时的中位比例为
83.26% 与 95.24%。每轮 40 次中分别有 18 与 34 次达到或超过 50 ms。
两轮换批的 20 对查询中各有 18 对使用匿名文件更快，配对差值中位数分别为
19.03 与 79.58 ms。匿名数据仍需访问挂载目录，第二轮最慢的匿名查询为
361.77 ms，其中 354.87 ms 发生在元数据检查内。两轮挂载卷换批查询的
自愿上下文切换中位数分别为 93 和 90，非自愿切换中位数均为零。
耗时集中在文件调用期间，不能据此将其全部归因于物理磁盘。

For the second WSL pass only, a separate Windows observer sampled aggregate
CPU with GetSystemTimes about every 250 ms. Busy percentage uses one minus
the idle delta divided by the sum of kernel and user deltas. Each query was
matched to the host interval containing its start, assuming aligned wall clocks.
The 40 mounted queries started at 45.84–86.39% aggregate busy. Pearson r with
elapsed time was 0.15 (memfd 0.02). These short, overlapping observations
cannot isolate host contention. The observer and changing load confound
comparisons between passes. Neither pass retries slow requests.

No changes to runtime, cache policy, package dependencies, release assets or
verification rules. Keep the direct reader. For Linux work, measure on the
intended local filesystem before setting a latency target. A future same-host
persistent-volume comparison needs a project-scoped Linux volume. Treat an
explicit bounded verified snapshot as a separate design requiring invalidation,
memory limits, interruption and corruption tests before adoption.

原始样本字段依次为介质、访问方式、窗口编号、实耗、线程 CPU、路径元数据、
打开、读取与关闭、其余时间、自愿切换、非自愿切换、ru_inblock。时间以毫秒计。
第二轮末尾另有宿主 CPU 百分比。ru_inblock 是系统计数，不能当作实际磁盘字节。
日志未包含本机路径、进程名称、用户信息或绝对时间戳。
