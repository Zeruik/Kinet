# K10 · 批量回执与恢复 / Batch receipts under load

Kinet v0.2.3 · `d096699` · `kinet.archive/1` · `kinet.receipt/1`

仅供开发复核，沿用原始写入器、同步顺序与可选回执。每 64 条发一批，批前等待 25 ms。每轮 16 个独立时钟段，每段取 16 秒生成器的前 2,048 条，最后追加 13 条。四路合成数据包括编码器、IMU、视觉特征和遥测。按可见时间重排，部分 IMU 额外迟到 95 ms。每段重发第 17 条数据，开启时还重发首次检查点。每轮只终止测试子进程，核对恢复后每条事件的原始编码、序号、采集与可见时间、流元数据和每个已收到的回执。无回执时，写入端未获确认，仍可恢复完整块。

Each worker streams 32,781 distinct events with a single synchronous producer. A fixed pause before each burst applies backpressure. This is an accelerated multi-minute trace with burst pacing, not a real-time device or endurance certification. The last run stays open. The parent kills the waiting worker after the last packet has been consumed, before end or close. It does not interrupt an in-flight fsync. Each run gets fresh directories. No cache purge or independent volume. The two systems share a laptop and the same volume. Trials run serially in mirrored order, with no retries or outlier exclusions. Background load and the 250 ms arrival-triggered flush can affect block counts and tails.

## 复核 / Reproduce

Run from a development checkout with unused project-local directories. Allow 180 seconds per writer plus recovery and verification. Only the new synthetic worker is killed. The second command uses the standard library without Kinet imports to check the receipt chain, source prefix, block bytes, ordinals, callback counts, sync counts and nearest-rank summaries. Use only local trial output.

```sh
python -I -S -B tools/receipt_soak.py .work/trial --epochs 16
python -I -S -B tools/read_soak.py .work/trial
```

[Per-run counters / 各轮计数](evidence/soak.json) · [Timing samples in ns / 原始计时](evidence/soak-times.json)

Throughput includes fixture generation, pauses, duplicates, end markers for completed runs, instrumentation and synchronous callbacks. Memory is the combined generator and writer process peak before exporting measurements. Recovery is timed separately. Each burst spans the first producer copy through consumption of packet 64 and any marker and retry, excluding the pre-burst pause. Marker latency ends after the callback returns. Oldest spans the first event in the group through its first confirmation and includes intervening pauses. The last partial burst and repeated markers are excluded from quantiles. Sync includes flush and fsync. Logical writes include buffered archive data, index and receipt log, excluding SQLite, recovery and experiment logs. Physical device I/O and cache effects are unknown.

吞吐含合成、等待、重试和埋点。突发耗时从首条拷贝到第 64 条及相关控制消息处理完毕。标记耗时只计首次请求至回调返回。最早事件等待含组内暂停。内存取导出统计前子进程峰值。写入量是应用请求字节，未测物理设备流量。拷贝指生产端字段快照，JSON 列分别为生产端编码、写入端解码和写入端编码。同步含刷新与 fsync。各项为独立计时，校验、压缩、调度等仍占时间。

## 单轮结果 / Individual trials

p95 / p99 in ms. A dash means no callback. Confirmed counts refer to producer callbacks. All recovered runs have an unknown tail.

|Host · trial|Batch|Events/s|Burst|Marker|Oldest|Peak MiB|Confirmed|Recovered|Missing|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|win 1|0|1177.24|15.35 / 245.65|—|—|26.93|0|32576|205|
|win 2|64|865.91|235.32 / 661.39|228.70 / 655.53|235.31 / 661.38|27.27|32768|32768|13|
|win 3|256|1047.15|59.36 / 500.29|292.52 / 921.93|418.86 / 1059.91|26.85|32768|32768|13|
|win 4|256|1016.57|43.29 / 298.08|277.13 / 898.02|405.87 / 1016.49|27.27|32768|32768|13|
|win 5|64|1040.58|51.80 / 229.81|23.10 / 220.62|51.78 / 229.80|26.71|32768|32768|13|
|win 6|0|1146.96|33.63 / 85.03|—|—|26.59|0|32704|77|
|wsl 1|0|1332.45|56.76 / 111.85|—|—|25.64|0|32320|461|
|wsl 2|64|1154.96|49.87 / 134.44|43.82 / 129.42|49.85 / 134.42|25.61|32768|32768|13|
|wsl 3|256|1370.22|54.53 / 90.81|70.54 / 234.94|169.26 / 333.08|25.61|32768|32768|13|
|wsl 4|256|1620.22|28.94 / 62.89|53.12 / 204.86|152.43 / 303.91|25.67|32768|32768|13|
|wsl 5|64|1423.23|32.99 / 216.11|27.71 / 213.27|32.98 / 216.10|25.43|32768|32768|13|
|wsl 6|0|1098.5|54.84 / 270.82|—|—|25.66|0|32768|13|

## 分项 / Measured costs

Totals in ms except counts and logical bytes. Quantiles and CPU time are also available in the counters.

|Host · trial|Batch|Copy|Producer JSON|Decode|Encode|Write|Sync|Sync calls|Logical bytes|Recovery|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|win 1|0|60.1|475.8|824.4|433.4|2401.8|4966.8|186|1540482|4218.7|
|win 2|64|63.9|487.7|837.8|463.5|5.3|16496.9|1056|1912344|4249.5|
|win 3|256|69.8|536.8|890.1|497.5|12.1|9319.6|288|1596565|8003.6|
|win 4|256|79.0|762.6|1278.8|662.6|15.1|7690.8|294|1599140|5449.5|
|win 5|64|97.6|757.5|1356.2|759.1|8.5|6385.1|1056|1912344|7469.4|
|win 6|0|113.4|895.6|1487.1|792.8|12.2|2406.8|212|1557811|12527.6|
|wsl 1|0|73.1|363.4|518.4|290.5|1385.7|4045.7|158|1516272|6071.2|
|wsl 2|64|71.4|365.3|572.4|342.7|80.8|9165.4|1056|1912344|8998.0|
|wsl 3|256|66.9|342.4|504.7|287.1|1472.8|3757.0|288|1596565|6828.8|
|wsl 4|256|51.6|297.1|448.4|256.1|496.6|2152.9|288|1596565|2252.5|
|wsl 5|64|33.5|230.0|374.1|221.7|32.6|6593.6|1056|1912344|12155.1|
|wsl 6|0|73.0|413.3|629.5|365.7|244.1|10078.5|164|1539178|4297.8|

## 结论 / Decision

Windows 11 x64 and Ubuntu WSL on a mounted volume, two trials per policy per system. All twelve input hashes match. Eight enabled trials verified 2,560 distinct receipts covering 262,144 events across repetitions. Each retained exactly 32,768 unique events with 13 unconfirmed events missing. The fixed crash position aligns both policies at the same checkpoint. It does **not** bound loss to 13 at arbitrary interruption times. Between markers as many as 256 events can await a callback, and waiting for a count alone has no idle deadline. Off means no explicit producer receipt. Internal block syncing continues.

Compared with 64, groups of 256 took 288–294 sync calls instead of 1,056 and requested about 16.5% fewer logical bytes. WSL throughput increased 18.6% and 13.8% in paired order. Windows changed by +20.9% and −2.3%. The first event's p99 wait exceeded one second in both Windows 256 trials. Sync time exceeded producer copy time in every trial. There are only 128 first acknowledgements per 256 trial, so the second largest sample determines p99. Avoid treating this as a stable service level. Keep the current defaults. For a producer with tight latency requirements, send explicit markers before idle and enforce a separate deadline rather than relying on a large count.

两端同一批输入，开启回执的八轮共核对 2,560 份不同请求的回执，覆盖 262,144 条事件（含各轮重复输入），已确认丢失为零。两种策略在同一检查点后终止，不能把 13 条解释为任意中断时的丢失上限。关闭时仍有内部同步，四轮缺失 205、77、461 和 13 条。256 条一组逻辑写入减少约 16.5%，Windows 吞吐两组分别变化 +20.9% 与 −2.3%，WSL 为 +18.6% 与 +13.8%。两端最早事件的 p99 等待都上升。保留原默认行为。生产端应在停流前主动请求确认，并按等待预算另设截止时间。

Independent checks rejected four modified receipt fields (ID, cumulative count, within-run count, digest) and a truncated payload on disposable copies. An earlier two-epoch smoke output lacked the epochs field. It was excluded from the measurements. The final script includes that field. No real hardware, power interruption, native Linux volume or network tests. No runtime, dependency, archive format or external interface changes.
