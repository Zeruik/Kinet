# Read a sealed decision in Node.js / 跨语言回放

Use Node.js 22+ with no npm packages. The [reader](../tools/replay.mjs) consumes one trusted Kinet 0.7.0 checkpoint. Keep original inboxes, proofs and separately sealed catalog digests. First [inspect and rebuild](CLOCK-RECOVERY.md) on the producer. Give the consumer the exact checkpoint digest from the verified report and the expected identity and decision through a trusted channel. A digest supplied by an unknown file owner cannot authenticate that owner.

### Synthetic walkthrough / 合成演练

From this source tree download the [published 0.7.0 producer](https://github.com/Zeruik/Kinet/releases/download/v0.7.0/kinet-0.7.0.pyz). Use an unused output directory. The trial checks its pinned digest before launching it with Python 3.11+.

    python -I -S -B tools/replay_trial.py lab kinet-0.7.0.pyz
    node tools/replay.mjs lab/original/state-0 a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf corridor first pose trial-host 0 3200000000

参数依次为文件、独立摘要、运行代号、序列、预测器、参考时钟、重置代次、决策纳秒。标准输出仅含单个已验证窗口。失败返回非零且无部分输出。0.7.0 的旧 CSV 示例将窗口发布时刻记入 visible_ns，无法从中推断逐行实际交付时间。此处直接使用检查点。工具无需读取其他项目。

```js
import {readFileSync} from 'node:fs'
import {replay} from './tools/replay.mjs'
const window = replay(readFileSync('lab/original/state-0'), {
  sha256: 'a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf',
  run_id: 'corridor', seq: 'first', predictor: 'pose', reference: 'trial-host',
  epoch: 0, as_of_ns: 3200000000
})
console.table(window.rows.map(({stream,n,predictor_visible_ns,evidence_known_ns}) =>
  ({stream,n,predictor_visible_ns,evidence_known_ns})))
```

### Contract / 契约

- Input is producer-generated UTF-8 JSON `kinet.clock-checkpoint/1` containing `kinet.rolling-window/1`. Limit 16 MiB, 4096 rows, nonnegative safe integer nanoseconds. Only paired world_xy IMU ax/ay in m/s² and vision cx/cy in m. No images, encoder, labels, targets or custom fields. Use a trusted producer. The reader does not recompute clock fits, recheck the original receipts or validate arbitrary third-party JSON encodings.
- Output `kinet.replay-pair/1` preserves window metadata and rows, adds checkpoint_sha256 and per-row delivery_evidence_ns. Order by max(predictor_visible_ns, evidence_known_ns), then stream and n. This ordering key does **not** establish when clock anchors were known. Use the **exact** as_of_ns only. Never filter a later checkpoint to reconstruct earlier decisions.
- source_ns belongs to its device. capture_ns, ready_ns and upstream_visible_ns are closed reference intervals. The latest capture must precede or equal reception, reception must precede or equal the earliest ready time. Ready and upstream visibility use the same monotonic processor clock. Their intervals may overlap. The upper visibility bound cannot exceed either delivery or evidence time. Both must be known by decision. Maximum age uses the earliest capture and is 35 ms for IMU and 180 ms for vision.
- 合成样例在 3200、3240、3440 毫秒分别得到 9、10、0 行。首窗 IMU 37 在 3189 毫秒交付，3195 毫秒才有证明。38 缺证据，生产端排除。消费者无法从空窗判断是断流、过期或缺证，不得补零。索引内交付时间为空、跨界、重复、身份或摘要错误均拒绝整个输入。只改第二段的一个值，第一窗输出逐字节不变。
- Benchmark measures 100 warm in-memory SDK calls after 10 warm-ups including hashing, parsing, validation and sorting. Process peak RSS includes Node. CLI startup, storage, recovery and streaming latency are outside these timings. Synthetic only. No hardware or external application certification.

K28 · [Continuous decisions and validation receipts / 连续窗口与回执](REPLAY-SEQUENCE.md)

[Bounded capture skew / 采集时间差区间](INTERVAL-PAIR.md)
