# Match asynchronous observations / 跨频率采集配对

Use the source branch with Python 3.11+ and Node.js 22+. The released 0.8.0 latest-pair consumer keeps the last confirmed observation of each stream independently. Those observations may be far apart. This optional source interface answers a different question. For the newest confirmed vision coordinate at **one exact decision**, which already available IMU observation is closest under conservative clock error bounds?

### Reproduce / 从合成原档到配对

Download the [public 0.8.0 producer](https://github.com/Zeruik/Kinet/releases/download/v0.8.0/kinet-0.8.0.pyz) into the source root. The trial checks its digest before execution. Choose a fresh destination. Use both JS files from this source revision together.

    python -I -S -B tools/interval_trial.py lab kinet-0.8.0.pyz
    python -I -S -B tools/interval_pair.py lab/clean lab/clean/catalog-0.json 079b37d2cf5b8fea192076d5f56b54ea9b292d7e57a53d9752547474cb760d90 5200000000 2000000
    node tools/interval_pair.mjs lab/clean/cut-0 4be5d41a832256915a8e852ac039e9c4bb51ecba6056dedaa84136d8a85c2ae8 bench first pose trial-host 0 5200000000 2000000

最后两个参数是决策纳秒和允许的最大采集时间差（纳秒）。Python 通过独立清单摘要重建原始收件箱及证明。Node 通过生产端封存的检查点摘要核对来源和可见性，不重新拟合时钟。这里的两个摘要仅适用于示例。实际使用时分别保存受信任的原始摘要，不从收到的陌生文件自行推断可信性。只能使用当次截点，不能把后续证据带回早窗。

### SDK

```python
from pathlib import Path
from tools.interval_pair import match
root = Path("lab/clean")
report = match(root, (root/"catalog-0.json").read_bytes(),
    catalog_sha256="079b37d2cf5b8fea192076d5f56b54ea9b292d7e57a53d9752547474cb760d90",
    as_of_ns=5200000000, max_skew_ns=2000000)
print(report["status"], report["skew_ns"])
```

```js
import {match} from './tools/interval_pair.mjs'
import {readFileSync} from 'node:fs'
const report = match(readFileSync('lab/clean/cut-0'), {
  sha256: '4be5d41a832256915a8e852ac039e9c4bb51ecba6056dedaa84136d8a85c2ae8',
  run_id: 'bench', seq: 'first', predictor: 'pose', reference: 'trial-host',
  epoch: 0, as_of_ns: 5200000000
}, 2000000)
console.log(report.status, report.skew_ns)
```

### kinet.interval-pair/1

Use only confirmed world_xy coordinates cx/cy in metres and ax/ay in m/s². See the [clock and receipt requirements](REPLAY-PAIR.md). Restrict inputs to safe integer nanoseconds. Choose the greatest confirmed vision counter. For its closed capture interval [a,b] and an IMU interval [c,d], report absolute separation in [max(0,a−d,c−b), max(b−c,d−a)]. This envelope treats clock errors conservatively without assuming cancellation. Prefer guaranteed pairs, then possible pairs, then definite misses. Within a class minimize the upper bound, breaking ties by greatest IMU counter. No older vision substitution or interpolation.

| status | Meaning / 使用限制 |
|---|---|
| matched | Upper bound ≤ tolerance. 保留完整两行及各自来源、单位、采集区间、接收、完成、可用与获知证据时间。 |
| uncertain | Only some admissible times meet the tolerance. 区间跨界，配对值为空。 |
| outside | Even the lower bound exceeds tolerance for every candidate. 没有可行组合。 |
| missing_confirmed | At least one stream lacks confirmed observations. 无法据此区分丢包、过期或缺证。 |

Only matched yields pair. Candidate counters and latest_skew_ns are diagnostics. The actual sample times may straddle the visual capture. Both must already be available at the decision. Do not treat this as prediction at the earlier capture time. No image decoding, interpolation, model training or external application certification.

在合成 125 Hz IMU 和 40 Hz 视觉流中，5200 ms 决策的最新两条采样相差 16.765047–17.234953 ms。保持视觉 7 不变，选择 IMU 22 的间隔为 0.766571–1.233429 ms。2 ms 可通过，1 ms 不确定。IMU 22 在 5180 ms 交付，5199 ms 才获知证据。证据未知或晚于决策 1 ns 时排除该行。此时 2 ms 无匹配，8 ms 可选择真实存在的 IMU 21。只改下一段数值，首窗在每种语言中逐字节不变。跨语言比较解析后的 JSON，字段顺序和空白可以不同。这些数据只说明此样例的时间匹配，不衡量速度或模型精度。

Both CLIs emit UTF-8 JSON with one final LF. The fixture checks byte stability per implementation across platforms. The two languages use distinct JSON formatting. Compare parsed fields between them.

See [versioned pairing and audit](PAIR-POLICY.md) for evidence margins and fixed-denominator coverage.
