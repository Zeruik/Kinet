# SenML JSON · 温度与惯性数据交换

Development branch only. Use a verified checkout of this branch, Python 3.11+ and a new local directory. The published 0.4.0 binary has no SenML reader. Local development builds still use the base version number. Do not distribute them as 0.4.0.

仅开发分支。请使用本分支源码和新的本地目录。已发布的 0.4.0 只用于旧档案读回。测试包保留基线版本号，不作为发布物。

## Try it / 动手验证

Run from the checkout root. On Windows substitute `py -3` for `python3`. The MIT [generator](../examples/room.py) writes ten synthetic scalar readings and a separate timing file. All devices, times and delays are invented. No device, system clock or online service is queried.

在源码根目录运行。Windows 将 python3 换为 py -3。示例生成室温和桌面惯性数据，时间和观测均为合成。输入不改动，输出必须是已有目录下的新文件。

```sh
python3 -I -S -B examples/room.py room
python3 -B -m kinet senml inspect room/room.json --timing room/timing.json
python3 -B -m kinet senml export room/room.json -o room/normalized.json
python3 -B -m kinet senml replay room/room.json --timing room/timing.json --as-of-ns 1735689600024000000 -o room/early.jsonl
python3 -B -m kinet senml replay room/room.json --timing room/timing.json --after-ns 1735689600024000000 --as-of-ns 1735689600035000000 -o room/late.jsonl
python3 -B -m kinet senml imu room/room.json --timing room/timing.json --as-of-ns 1735689600024000000 --x desk:ax --y desk:ay --device desk --frame world_xy -o room/imu.json
python3 -B -m kinet inspect room/imu.json
```

```python
from pathlib import Path
from kinet import senml

raw = Path("room/room.json").read_bytes()
timing = Path("room/timing.json").read_bytes()
pack = senml.loads(raw, timing=timing)
early = list(senml.replay(pack, as_of_ns=1735689600024000000))
assert [item["n"] for item in early] == [7, 10, 10, 12, 12]
assert len(senml.loads(senml.export(pack)).readings) == 10
```

## Contract / 数据约定

- [RFC 8428 §§4–5](https://www.rfc-editor.org/rfc/rfc8428.html#section-4) and [IANA SenML units](https://www.iana.org/assignments/senml/senml.xhtml). This bounded numeric subset accepts one finite UTF-8 application/senml+json array with 1–4096 records. Each input file is limited to 1 MiB. The reader validates the complete pack before writing any output. Replay emits NDJSON incrementally to a new file published on success. No unbounded input stream or general SenML conformance is claimed.
- `bn`, `bt`, `bu`, `bv` persist until replaced. Resolve the name by concatenation, measurement seconds by addition and value by addition. Require numeric `v`, version 10 and a resolved RFC name of 1–128 characters. Supported units are Cel and m/s2. Reject relative times below 2^28 seconds, sub-nanosecond results, times above signed 64-bit nanoseconds, duplicate JSON keys, repeated name/time pairs, changes of unit, unsupported standard value types, update intervals and unknown critical fields. Ignore other unknown fields on read and count them. Normalization refuses to drop them. Numeric tokens are limited to 48 characters, parsed decimal exponents −24 through 18 and resolved magnitudes up to 10^9.
- `export` writes **all measurements**, in source order. Each object has a full name, unit, whole POSIX seconds in bt, fractional seconds in t and a resolved decimal v. It carries no predictor data. Preserve the original bytes and timing file together. Never reuse timing against a normalized, reordered or reformatted pack. Source binding uses SHA-256 of the exact bytes. It cannot certify the origin or truth of timestamps.
- `kinet.senml-timing/1` requires exactly source_sha256, schema, predictor, clock (posix), origin_ns and records. Supply one array per original row with a per-sensor unsigned 32-bit sequence number, receipt time and predictor-visible time or null. Times are unsigned POSIX nanosecond **strings** in the absolute range above. Origin ≤ capture ≤ receipt ≤ known visibility. Sensor sequence keys must be unique. Trust the timing source separately. A digest mismatch or damaged row fails the entire operation. Without evidence the measurements can be inspected but never replayed to a predictor.
- `kinet.senml-reading/1` uses decimal strings for value and all times. Replay sorts by visibility, receipt, name and sequence. The window excludes the start and includes the end. Send only these rows to a predictor. Source hashes, full pack counts and future fields stay in the offline audit context. Inspection, normalized exports and the complete in-memory pack can contain future values. This is offline gating with no process isolation.
- `imu` is a partial snapshot for the old Kinet/1 reader. Explicitly identify two axes already expressed in world_xy. No coordinate transform occurs. Only visible pairs sharing sequence, capture and receipt are eligible. Use the declared origin for relative times. Conflicting timestamps or values that cannot round-trip through the older numeric representation fail. Legacy duration and latency limits still apply. The projection excludes temperature and incomplete pairs. It cannot represent visibility. Never substitute it for earlier predictor windows.

只接收有界的 SenML JSON 数值数组。基准名称、时间、单位、数值按记录顺序继承，单条单位只覆盖本条。仅支持摄氏度 Cel 和加速度 m/s2，拒绝相对“现在”的时间、非整纳秒、重复键、损坏行、冲突单位和未知强制扩展。导出保留全部测量值，不带预测交付记录。归一化后字节改变，需保留原件及其时间文件。

交付文件按原始行序列出序号、接收时间、可见时间。未知可见时间写 null。时间统一为 POSIX 纳秒十进制字符串，命令行截点为整数纳秒。范围检查可拒绝示例中误填的秒和毫秒，无法识别全部单位错误。实际时钟必须已独立校准。摘要仅绑定原始字节，不能证明时间真实。预测器只应收到 replay 输出。左开右闭窗口按可见时间排序，不能把完整检查报告传入预测器。

旧格式 IMU 快照必须显式声明已处于 world_xy 坐标系的两个轴，不做坐标转换。只收录同序号、同采集时刻、同接收时刻且均已可见的轴对。时间相对明确原点保存。室温、缺轴和未知交付不填充为其他字段。旧档案不保存预测可见时间，不得用快照回答更早截点。

## Regression / 回归

With a verified branch installation and the public 0.4.0 pyz inside the checkout, run `python3 -I -S -B tools/senml_trial.py INSTALLED_PYZ OLD_PYZ`. The tool pins the old reader and checks the raw source and normalized JSON using independent rational arithmetic. Tests also change future values while holding the earlier predictor result fixed. The compact temperature test uses the example in RFC 8428 §2.

In the Windows trial, the old reader rejected the SenML array. Naive binary float addition collapsed a 1 ns difference to zero. Decimal parsing retained it. All ten readings survived normalization. Cutoffs at 5, 24, 35 and 600 ms returned 1, 4, 2 and 1 new rows. Two had unknown delivery. The public reader verified the two-event archive at 24 ms (10 and 12). Event 11 only reached the predictor at 35 ms. Truncation and overwrite attempts left the source intact.

Windows 已实测旧读取器拒绝原始 SenML。十进制转换保住浮点相加丢失的 1 纳秒。四个窗口合计八条，另两条未知。第 11 号在 35 毫秒才交付，24 毫秒快照只含 10 和 12。没有使用真实传感器，也没有将实测范围推广到第三方客户端。
