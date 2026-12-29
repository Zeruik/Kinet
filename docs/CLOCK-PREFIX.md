# 断流后的跨时钟窗口 · Windows across delivery gaps

开发分支功能，原 0.6.0 读取器仍可读写同一收件箱。只对可信本地目录和合成数据运行。示例需要 Python 3.11+ 和[原版读取器](https://github.com/Zeruik/Kinet/releases/download/v0.6.0/kinet-0.6.0.pyz)。下载到源码根目录后执行，输出目录必须是新路径。

This source-branch example uses the original reader to write and verify a local inbox, then launches fresh processes for the new command. Run from the source root using Python 3.11+ and a new destination. The example checks the old PYZ digest before execution.

```console
python -B -S -X utf8 examples/clock_prefix.py example-gap kinet-0.6.0.pyz
python -B -m kinet clock prefix example-gap/queue --receipt 91f3ba0b385eee0ea3f67c315525e0a3dedc495e842d44e2ee1fa8b6c12b9135 --evidence example-gap/proof-2.json --evidence-sha256 9916c3783f8551f544377381a44a394967a0abb8c157bfd722a205c6f67fd7ef --seq first --epoch 0 --predictor pose --as-of-ns 2500000000
```

第二批只收到重试和未知交付。用 `inbox read` 查看本批新增事件为零。使用上面的命令能看到第一批仍有效的 IMU 和视觉各一条。第三批提交后重读第二批，字节应保持一致。窗口可重复包含尚未过期的观测，不能把多次窗口的行数相加当采集数量。完整三批共 5 条唯一交付。

The second batch has no fresh deliveries. Two older features remain valid. After the third batch, three features qualify and the second window remains byte-identical. Count unique deliveries with inbox status. Overlapping windows can reuse a feature.

### SDK

```python
from pathlib import Path
from kinet.clock_window import prefix

root = Path("example-gap")
view = prefix(root / "queue",
              "91f3ba0b385eee0ea3f67c315525e0a3dedc495e842d44e2ee1fa8b6c12b9135",
              (root / "proof-2.json").read_bytes(),
              evidence_sha256="9916c3783f8551f544377381a44a394967a0abb8c157bfd722a205c6f67fd7ef",
              seq="first", predictor="pose", epoch=0, as_of_ns=2500000000)
```

### 证据与恢复 · Evidence and recovery

- Keep the original [inbox request](INBOX-STREAM.md), acknowledged receipt, proof bytes and independently trusted proof digest for every decision. Recover a torn stream by reconciling the original request, then replay the identical request if needed. Never retime a rejected late packet. The example explicitly constructs a separate simulated case one nanosecond beyond the sealed boundary.
- `kinet.clock-prefix/1` uses the [clock evidence](CLOCK-WINDOW.md) fields with `run_id` and `receipt` replacing the recording digest. Each receipt also carries `known_ns`, the reference time at which its upstream proof became available. The local processor's `visible_ns` describes upstream feature availability. The inbox timestamp records actual downstream predictor delivery on the shared reference clock. Both proof availability and downstream delivery must fall between the upper endpoint of the upstream interval and the decision, inclusive. Missing times exclude the feature. Anchors must also be available by the cutoff.
- `kinet.confirmed-prefix/1` adds the first delivery batch index and distinguishes `upstream_visible_ns` (interval), `predictor_visible_ns` and `evidence_known_ns`. Pass the exact original cutoff. There is no latest-head fallback. Only the requested prefix is verified, in a single read transaction. This does not audit the remainder or authenticate timestamp provenance.
- 证据文件及摘要必须独立留存。上游特征可用区间的上界必须同时不晚于下游实际交付和证据取得时刻，两者都不能超过决策时间。锚点、证据或交付缺失时不能补用采集或接收时间。时钟重置后请换新序列、纪元和收件箱。回执摘要无法证明填写的时间真实。
- 每次从头验证到指定回执，成本随已确认前缀增长。每段最多 4096 条唯一交付，另受原收件箱 512 批、64 MiB 及证据 2 MiB 限制。保留上段原件。超限需另开段。仅验证本地离线回放，未验证硬件、硬实时或分布式交付。

[跨段恢复 / Continue across segments](CLOCK-ROLL.md)
