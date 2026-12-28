# Kinet · Streaming experiment / 流式采集实验

**Status / 状态** · Proposed work after 0.1.0, following [K08–K12](MASTER-PLAN.md). All thresholds below are trial targets. See [0.2.1 implementation](RUNTIME.md) for current behavior. The experiment below preserves the initial proposal. The implementation uses a sparse binary index and private SQLite key tracking.

**现状** · 0.1.0 的[录制流程](FORMAT.md)将整个文件读入内存，上限为 16 MiB、40,000 条消息和 80,000 帧。原始回放按校正后的采样时间排序，对齐帧只使用届时已收到的样本。[逐帧预测器](LEARNING.md)只保留前四帧。以下均为后续实验设计，未实测。

**Question.** Can a recorder seek into a long run and reproduce exactly what was knowable at that tick, with memory independent of run length? [Incremental prediction](LEARNING.md) already works. The [v1 importer](FORMAT.md) still materializes up to 16 MiB, 40,000 packets and 80,000 aligned frames. Raw replay uses corrected capture time. Alignment checks receipt time.

## K08 · One small comparison / 首个对照实验

Feed the same four-stream CSV rows one at a time. Start with the [seed 42 reference](FORMAT.md), 8,020 events and 1,210 ticks at 20 Hz. Then prepare 8 and 32 separate batches with seeds starting at 42, ten six-second sequences per batch. Give each batch a distinct run ID. Prepare inputs separately and read only one row at a time during measurement. Keep each original batch eligible for a v1 round trip.

| Variant / 方案 | Change one factor / 每次只改一项 | Decision / 取舍 |
|---|---|---|
| A | Raw chunks, sequential read / 原始分块，顺序扫描 | Correctness reference and recovery reader / 对照与恢复入口 |
| B | A plus local SQLite time indexes / 增加本地时间索引 | Keep if warm query p95 ≤50% of A at 32 batches / 热查询 P95 耗时至多为 A 的一半 |
| C | B plus independent zlib level 1 blocks / 逐块压缩 | Keep if total bytes ≤80% of B and p95 ≤125% of B / 含索引占用和延迟同时达标才启用 |

### Write and recover / 写入与恢复

[MCAP](https://mcap.dev/spec) separates channels, compressed chunks and message offsets. [Prometheus](https://prometheus.io/docs/prometheus/latest/storage/) separates durable blocks, indexes and recovery of recent samples. [rosbag2](https://github.com/ros2/rosbag2) documents cache bounds and separate loss reporting. Test these ideas with a Kinet-specific local archive. No dependency on these systems is planned for the trial.

1. **Ingest.** Start with one writer, one active sequence and receipt-ordered input. Preserve original row ordinal. For unsorted v1 files use the existing bounded importer. Cap each input row at 8 KiB before parsing, the queue at 2 MiB and each decoded block at 256 KiB or 1,024 events, whichever comes first. Flush at sequence end, after 250 ms pending or on clean stop. Pause the source when the queue fills. If pausing fails, report the rejected count and stop.
2. **Identify.** Register versioned schema, pseudonymous device, clock domain, units, frame, calibration revision and data rights. Retain raw counter, source and receive times in integer ns, typed values and source flags. Key each packet by `(run, seq, device, clock_epoch, stream, n)`. Use a disk-backed key table plus one pending block. Count identical retries once. Halt on conflicting content, including timestamps. Preserve the original v1 order and canonical digest separately from the archive checksum.
3. **Commit.** Append block number, lengths, codec, count, time bounds, previous digest, payload and a closing digest over the header and stored bytes. Flush and sync before acknowledgement. A final record seals the count and digest. Keep receipts independently so an interrupted acknowledgement can be reconciled. Checksums detect corruption against trusted records. They cannot establish authorship.
4. **Read.** Update a locally built SQLite index after each sync. Budget 4 MiB for its page cache and keep unresolved gap ranges on disk. Index receipt and corrected time separately by run, sequence, epoch, stream, time and ordinal, retaining block and decoded offsets. Merge the four ordered cursors for an all-stream view. Check the [query plan](https://www.sqlite.org/eqp.html) against [SQLite index ordering](https://sqlite.org/queryplanner.html). An SQLite transaction covers its database changes. Confirm archive sync separately. [SQLite atomic commit](https://sqlite.org/atomiccommit.html)
5. **Recover.** Scan read-only and verify contiguous block numbers, digest chain, sizes, counts and exact decode termination. Cap both the stored and decoded payload at 256 KiB before allocation and limit cumulative output during [decompression](https://docs.python.org/3/library/zlib.html#zlib.Decompress.decompress). Reject unknown codecs and trailing data. Rebuild a missing, stale or inconsistent index from verified blocks. Stop at the first bad block. Report the verified prefix, missing seal, uncertain acknowledgements and any discrepancy with receipts. Resume into a new archive linked to the verified prefix. Preserve the damaged original.

先逐行读取四路合成数据，再分别测试顺序扫描、双时间索引和逐块压缩。原始记录、来源、单调编号与提交回执分开保存。按字节和条数限流，队列满时暂停。完全相同的重试只计一次，内容冲突立即停止。归档同步落盘后才能确认，索引可重建。发生截断时只读核验连续前缀，保留原件，明确列出未确认和缺失范围，另建关联档案续写。

## K09 · Clock evidence and replay / 时钟证据与回放

[rosbag2](https://github.com/ros2/rosbag2/blob/rolling/rosbag2_storage/include/rosbag2_storage/serialized_bag_message.hpp) distinguishes reception and publication. The publication field can fall back to receive time. [ROS message_filters](https://github.com/ros2/message_filters/blob/rolling/doc/index.rst) matches header timestamps under several policies. Keep physical capture, publication and first availability distinct. Store a missing source time as unknown.

- **Calibrate per device and clock epoch.** For an event, freeze the last eight sync anchors already available in receipt order. Each anchor carries device tick `s`, reference tick `h`, error bound `u`, arrival and ordinal. Intersect the constraints `|a(s − s₀) + b − h| ≤ u` with `1/(1+q) ≤ a ≤ 1/(1−q)` for a declared fractional oscillator tolerance `q`. Minimize and maximize that affine map at the event tick to obtain `[lo, hi]`. Record anchor IDs, slope and offset ranges, bounds and revision. The interval assumes bounded drift and anchor error. Distinguish offset, jitter and uncertainty growth. [RFC 5905 §4](https://www.rfc-editor.org/rfc/rfc5905.html#section-4)
- **Qualify.** With no anchors mark time unknown. Require at least three spanning 1 s, a newest anchor no more than 2 s old and interval width ≤2 ms. Otherwise mark provisional. An empty feasible set or clock reversal in increasing source-counter order requires isolation and a fresh epoch. Clear selected samples and model history across resets. Never refit earlier decisions with later anchors.
- **Replay.** Keep v1 fixed calibration as the exact reference. For the experimental causal view at tick `t`, require qualified time, `received_ns ≤ t`, `hi ≤ t` and `t − lo ≤ stream TTL`. Sort a sequence by receipt time, breaking ties by stream, packet number and ordinal. An older late packet cannot displace a newer capture. A counter jump opens a gap. Reconcile subsequent late arrivals at closure. Report unresolved holes, recorder drops and unknown tails separately. Never infer sensor loss from a recorder-assigned counter.

每台设备每次时钟重置均单独分段。只用事件到达前可见的同步锚点推算误差区间。锚点不足、约束矛盾或时间回退时暂停相应推理。只有已收到、最晚可能采样时间不晚于当前帧、最早可能采样时间仍在保质期内的合格观测才可参与。迟到、编号缺口和已知采集丢失分开统计。

## K10–K11 · Seeking, labels and plots / 定位、标注与图表

- Restore the last verified checkpoint strictly before a requested range `[a,b)`. Include the cursor, clock evidence, packet counters, held samples, pending flags, last tick and up to four prior consecutive valid frames. Reprocess silently up to `a`. Rebuild from epoch start if the checkpoint or model revision disagrees. Preserve the existing CLI's inclusive end convention at its boundary.
- Append label edits, undo and redo as revisions with a parent revision and immutable source references. Reject stale concurrent writes. Pin the archive prefix, calibration, label revision, feature definition and independent subject grouping before building a dataset. Keep reset segments from one subject in one partition.
- For a scalar plot of width `W` in 1–4096 pixels, bucket by `floor((t−a)W/(b−a))` with `b > a`. Retain original first, minimum, maximum and last points per bucket, sorted by time with duplicates removed. Track missing values and resets with per-bucket counts and break markers. Suppress connections across mixed buckets. Inspect exact raw samples on zoom. Training, labels and replay use full data. Compare with the [Chart.js peak-preserving approach](https://www.chartjs.org/docs/latest/configuration/decimation.html).

跳转时从区间前的检查点恢复并静默预演，缺少可信状态则从本段开头重放。标注以新修订实现撤销和重做，数据集固定来源与主体划分。每像素最多保留四个真实点，断流和重置处断线。缩放查看原始值，训练、标注和回放始终使用完整数据。

## K12 · Proposed offline projections / 离线映射边界

Use synthetic, predecoded fixtures first. Pin each schema revision and report all omitted fields. [MCAP](https://mcap.dev/spec) log and publish times alone cannot establish acquisition time. Unknown encodings or missing transforms block conversion. No MCAP reader, CDR codec, live ROS transport or device access is implied.

| Upstream definition / 上游定义 | Accept only with explicit evidence / 映射条件 |
|---|---|
| [Odometry](https://github.com/ros2/common_interfaces/blob/rolling/nav_msgs/msg/Odometry.msg) | Transform pose from the parent frame and velocity from the child frame into the same planar frame. Keep the estimator identity. / 位姿、速度分别变换，保留估计来源。 |
| [Imu](https://github.com/ros2/common_interfaces/blob/rolling/sensor_msgs/msg/Imu.msg) | Require m/s², known axes and gravity handling. A leading −1 in acceleration covariance means absent, all zeros mean unknown covariance. / 明确方向及重力处理，区分缺失与未知方差。 |
| [Image](https://github.com/ros2/common_interfaces/blob/rolling/sensor_msgs/msg/Image.msg) | Check mono8, shape, stride and payload length. A metric centroid requires a versioned detector and calibrated projection. / 校验灰度图布局，像素质心须经标定才可换算为米。 |
| [BatteryState](https://github.com/ros2/common_interfaces/blob/rolling/sensor_msgs/msg/BatteryState.msg) | Multiply a present finite fraction in [0,1] by 100. Leave unknown charge missing. Omit serial and location. / 有效比例换算为百分数，未知值留空，排除序列号与位置。 |

## Proposed acceptance / 拟议验收

Run each variant five times in fresh processes on Windows and independent Linux. Publish inputs, digests, versions, storage type, per-run values and medians. Distinguish first open, warm reads and recovery. Separate peak working set or RSS from Python allocations, and report browser memory independently.

| Check / 检查项 | Target / 目标 |
|---|---|
| Equivalence / 一致性 | Zero differences in canonical v1 batches, selected packets, flags, frames and fixed-model predictions. Mutating future packets or anchors must leave the prefix unchanged. / 原有结果逐项一致，修改未来不影响此前输出。 |
| Recovery / 恢复 | Interrupt before and after sync and index commit. Inject short writes, full disk, torn blocks, bad indexes and conflicting retries. Recover every acknowledged event after process interruption. Detect deliberate corruption and report losses. / 中断后已确认事件零丢失，损坏必须明示。 |
| Capacity / 容量 | Sustain ≥670 events/s, five times nominal input. Target peak process memory ≤128 MiB and growth ≤16 MiB from 8 to 32 batches. Report archive, index and temporary bytes separately. / 衡量吞吐、内存增量和全部存储成本。 |
| Seek / 定位 | Compare 100 seeded one-second queries with a full scan, including empty and boundary cases. Report p50/p95, bytes read and blocks decoded. Target warm p95 ≤50 ms. Preserve each bucket’s true extrema, gap count and reset markers, including isolated spikes. / 对照全量扫描，核验边界、尖峰和断点。 |
| Calibration / 校准 | Simulate −250, 0 and +250 ppm within ±500 ppm tolerance, anchors every 0.5 s with ±100 µs error, then outages, resets and a 50 ms outlier. For clean data after 2 s target ≥95% qualified, p95 absolute midpoint error ≤1 ms and truth inside every qualified interval. Report withheld fraction on fault cases. / 正常段核验覆盖率和误差，故障段报告不可判定占比。 |

Introduce the archive through an opt-in CLI, then read-only desktop queries after equivalence and recovery pass. If a target fails, keep v1 as default, retain the measured counterexample and fall back to verified sequential reads. A process interruption test cannot certify power-loss durability.

先开放可选命令行入口，通过一致性和恢复验收后再接入桌面只读查询。未达标时保留原流程，记录反例并回退到已验证的顺序读取。进程中断实验不能证明断电安全。
