# Continuous replay / 连续窗口交接

The [single-cut reader](REPLAY-PAIR.md) accepts any independently pinned decision, including a final empty cut. Use **advance** for consecutive decisions. This source SDK adds no runtime package to Kinet 0.7.0. Use Node 22+ and Python 3.11+. No npm or pip install.

### Try a restart / 跨进程恢复

Download the [published 0.7.0 PYZ](https://github.com/Zeruik/Kinet/releases/download/v0.7.0/kinet-0.7.0.pyz) into this checkout. The trial checks its known digest before execution. Choose an unused destination. Each step launches a fresh process.

    python -I -S -B tools/sequence_trial.py lab kinet-0.7.0.pyz
    node tools/replay.mjs --advance lab/base/state-0 a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf corridor first pose trial-host 0 3200000000
    python -I -S -B tools/replay_receipt.py lab/base/state-0 a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf lab/base/ack-0
    node tools/replay.mjs --advance lab/base/state-1 fe29bc1850f306258110204ccac212ae1654a45f4b4ca07e63c01453de9611b8 corridor first pose trial-host 0 3240000000 lab/base/ack-0 882b69adc99c22d685965708aa49ee0b38577e1f69a66fc18a5ba73ffef36ad1

The printed Python digest covers the exact saved receipt bytes, including whitespace. The sample pins above apply only to this fixture. At sealing, keep the checkpoint SHA-256 returned by the trusted producer's clock roll command separately. For archived material, [verify the sealed catalog and originals](CLOCK-RECOVERY.md) first. Never accept pins derived solely from incoming files. An untrusted caller could fabricate a matching receipt.

命令参数依次为检查点、独立摘要、运行代号、序列、预测器、参考时钟、重置代次和纳秒决策点。从第二窗开始追加上一份已提交回执的文件与独立摘要。不能把当前文件重新散列当作可信来源。示例把每次返回的 receipt 对象单独保存为 UTF-8 JSON，再由 Python 与可信检查点核对，最后保留回执原始字节及其摘要。

### SDK

```js
import {advance} from './tools/replay.mjs'
import {readFileSync} from 'node:fs'
const step = advance(readFileSync('lab/base/state-1'), {
  sha256: 'fe29bc1850f306258110204ccac212ae1654a45f4b4ca07e63c01453de9611b8',
  run_id: 'corridor', seq: 'first', predictor: 'pose', reference: 'trial-host',
  epoch: 0, as_of_ns: 3240000000
}, {bytes: readFileSync('lab/base/ack-0'),
    sha256: '882b69adc99c22d685965708aa49ee0b38577e1f69a66fc18a5ba73ffef36ad1'})
console.log(step.status, step.receipt.index)
```

```python
from pathlib import Path
from tools.replay_receipt import verify
pin = verify(Path('lab/base/state-0').read_bytes(),
             'a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf',
             Path('lab/base/ack-0').read_bytes())
```

### Contract / 协议

- A kinet.replay-step/1 response has status, receipt and window. Start at index 1. Exactly one next index and a later decision are required. Verify the previous checkpoint link, entire source identity including clocks, epoch, units and streams, plus counter and source-time high water marks. Only the current checkpoint and last verified receipt are needed. The original rolling window rules still apply.
- accepted includes a full decision snapshot. Rows retained across adjacent decisions are expected. Key downstream work by decision digest. duplicate returns the same validation receipt and a null window. A genuine gap in observations still advances with an accepted empty rows array. Missing steps, older retries, conflicting branches and invalid cursors fail without stdout. Restore missing cuts in order.
- kinet.replay-receipt/1 binds index, as_of_ns, identity, high, checkpoint_sha256, previous digest, inbox_receipt, proof_sha256 and count. The cursor is bounded to 64 KiB. The Python verifier checks its correspondence to the trusted producer checkpoint. It cannot prove who processed it, whether a consumer persisted results, or that the latest cursor was presented.
- Save the receipt and its pin atomically with your own successful result, or use idempotent downstream writes. After failure reuse the last committed cursor. Reverting both a receipt and its trusted pin can repeat work. This API has no global cursor, signature, physical power-loss or distributed transaction guarantee.
- 采集、处理完成与上游可见区间独立。IMU 37 在 3189 ms 交付，3195 ms 才有证明。两者较晚者只用于窗内排序，时钟锚点可能更晚才获知。决策时点必须精确匹配。未知交付不补值。回执表示校验通过，不能把回执生成时刻当作传感时间或业务完成时刻。
- 本例两条合成链仅改变第二段一个值，首窗及回执逐字节相同。四窗分别有 9、10、0、7 条。空窗之后重新收到数据。重放同一决策不再下发窗口。真实设备、多年持续运行及第三方应用接入均未在此验证。

The paired benchmark alternates 100 warm calls per method after 10 warm-ups, using identical 6437-byte second-cut input plus an 825-byte cursor for advance. Timing excludes storage and process startup. Peak RSS covers both methods in one process. On one Windows x64 development run, single-cut p50/p95 was 0.211/0.517 ms and continuous 0.300/0.668 ms, combined peak 44532 KiB. These figures describe the cost of additional checks on this fixture only.

K29 · [Save local application results / 本地持久化](LOCAL-CONSUMER.md)
