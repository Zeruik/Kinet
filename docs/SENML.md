# Kinet 0.11.0 · SenML JSON / 温湿度和惯性数据

Use the [0.11.0 source archive](https://github.com/Zeruik/Kinet/releases/tag/v0.11.0) with Python 3.11+ for these examples. To run the installed CLI, replace each `python3 -B -m kinet` with your installed `kinet.sh` (run via sh), `kinet.cmd`, `Kinet.exe` or `python3 -I -S -B kinet-0.12.1.pyz`. The SenML commands are CLI and Python interfaces. Import the projected imu.json in the desktop client.

示例从 0.11.0 源码目录运行。也可将命令中的 python3 -B -m kinet 替换为已安装的 Kinet.exe、kinet.cmd 或 sh 加 kinet.sh 的实际路径。桌面端可读取投影后的 imu.json。原始 SenML 使用 CLI 或 Python 接口。

## Try it / 动手验证

Run from the checkout root. On Windows substitute `py -3` for `python3`. The MIT [generator](../examples/room.py) writes twelve synthetic scalar readings and a separate timing file. All devices, times and delays are invented. No device, system clock or online service is queried.

在源码根目录运行。Windows 将 python3 换为 py -3。示例生成室温、相对湿度和桌面惯性数据，时间和观测均为合成。输入不改动，输出必须是已有目录下的新文件。

```sh
python3 -I -S -B examples/room.py room
python3 -B -m kinet senml inspect room/room.json --timing room/timing.json
python3 -B -m kinet senml export room/room.json -o room/normalized.json
python3 -B -m kinet senml replay room/room.json --timing room/timing.json --timing-sha256 0edc28b27af8c8443f7fdbd812400388f3f64dd3a4f0ab1375814820274e2d54 --as-of-ns 1735689600024000000 -o room/early.jsonl
python3 -B -m kinet senml replay room/room.json --timing room/timing.json --timing-sha256 0edc28b27af8c8443f7fdbd812400388f3f64dd3a4f0ab1375814820274e2d54 --after-ns 1735689600024000000 --as-of-ns 1735689600035000000 -o room/late.jsonl
python3 -B -m kinet senml imu room/room.json --timing room/timing.json --timing-sha256 0edc28b27af8c8443f7fdbd812400388f3f64dd3a4f0ab1375814820274e2d54 --as-of-ns 1735689600024000000 --x desk:ax --y desk:ay --device desk --frame world_xy -o room/imu.json
python3 -B -m kinet inspect room/imu.json
```

```python
from pathlib import Path
from kinet import senml

raw = Path("room/room.json").read_bytes()
timing = Path("room/timing.json").read_bytes()
pin = "0edc28b27af8c8443f7fdbd812400388f3f64dd3a4f0ab1375814820274e2d54"
pack = senml.loads(raw, timing=timing, expected_timing_sha256=pin)
early = list(senml.replay(pack, expected_timing_sha256=pin, as_of_ns=1735689600024000000))
assert [item["n"] for item in early] == [7, 10, 10, 12, 12]
assert len(senml.loads(senml.export(pack)).readings) == 12
```

The room file contains two temperature readings, two relative humidity readings and eight scalar accelerometer readings. Only ten have delivery evidence. A fully unknown log yields zero replay rows. Window export and IMU projection fail when there are no eligible measurements or complete pairs, respectively. Use full export only for offline exchange.

示例含 2 条温度、2 条湿度和 8 条加速度分量，其中 10 条有可见时间。完全未知的交付记录不会产生预测输入。没有可见测量时 window 拒绝输出，没有完整轴对时 imu 拒绝输出。完整导出仅供离线交换。

## Contract / 数据约定

- [RFC 8428 §§4–5](https://www.rfc-editor.org/rfc/rfc8428.html#section-4) and [IANA SenML units](https://www.iana.org/assignments/senml/senml.xhtml). This bounded numeric subset accepts one finite UTF-8 application/senml+json array with 1–4096 records. Each input file is limited to 1 MiB. The reader validates the complete pack before writing any output. Replay emits NDJSON incrementally to a new file published on success. No unbounded input stream or general SenML conformance is claimed.
- `bn`, `bt`, `bu`, `bv` persist until replaced. Resolve the name by concatenation, measurement seconds by addition and value by addition. Require numeric `v`, version 10 and a resolved RFC name of 1–128 characters. Supported units are Cel, %RH and m/s2. This application accepts resolved relative humidity from 0 through 100 percent. A bare % is ambiguous and rejected. Reject relative times below 2^28 seconds, sub-nanosecond results, times above signed 64-bit nanoseconds, duplicate JSON keys, repeated name/time pairs, changes of unit, unsupported standard value types, update intervals and unknown critical fields. Ignore other unknown fields on read and count them. Normalization refuses to drop them. Numeric tokens are limited to 48 characters, parsed decimal exponents −24 through 18 and resolved magnitudes up to 10^9.
- `export` writes **all measurements**, in source order. Each object has a full name, unit, whole POSIX seconds in bt, fractional seconds in t and a resolved decimal v. It carries no predictor data. Preserve the original bytes and timing file together. Never reuse timing against a normalized, reordered or reformatted pack. Source binding uses SHA-256 of the exact bytes. It cannot certify the origin or truth of timestamps.
- `kinet.senml-timing/1` requires exactly source_sha256, schema, predictor, clock (posix), origin_ns and records. Supply one array per original row with a per-sensor unsigned 32-bit sequence number, receipt time and predictor-visible time or null. Times are unsigned POSIX nanosecond **strings** in the absolute range above. Origin ≤ capture ≤ receipt ≤ known visibility. Sensor sequence keys must be unique. Trust the timing source separately. A digest mismatch or damaged row fails the entire operation. Without evidence the measurements can be inspected but never replayed to a predictor.
- `kinet.senml-reading/1` uses decimal strings for value and all times. Replay sorts by visibility, receipt, name and sequence. The window excludes the start and includes the end. Send only these rows to a predictor. Source hashes, full pack counts and future fields stay in the offline audit context. Inspection, normalized exports and the complete in-memory pack can contain future values. This is offline gating with no process isolation.
- `imu` is a partial snapshot for the old Kinet/1 reader. Explicitly identify two axes already expressed in world_xy. No coordinate transform occurs. Only visible pairs sharing sequence, capture and receipt are eligible. Use the declared origin for relative times. Conflicting timestamps or values that cannot round-trip through the older numeric representation fail. Legacy duration and latency limits still apply. The projection excludes temperature, humidity and incomplete pairs. It cannot represent visibility. Never substitute it for earlier predictor windows.

只接收有界的 SenML JSON 数值数组。基准名称、时间、单位、数值按记录顺序继承，单条单位只覆盖本条。仅支持摄氏度 Cel、相对湿度 %RH（本应用限定 0 至 100）和加速度 m/s2，拒绝相对“现在”的时间、非整纳秒、重复键、损坏行、冲突单位和未知强制扩展。导出保留全部测量值，不带预测交付记录。归一化后字节改变，需保留原件及其时间文件。

交付文件按原始行序列出序号、接收时间、可见时间。未知可见时间写 null。时间统一为 POSIX 纳秒十进制字符串，命令行截点为整数纳秒。范围检查可拒绝示例中误填的秒和毫秒，无法识别全部单位错误。实际时钟必须已独立校准。摘要仅绑定原始字节，不能证明时间真实。需要交付时间的预测器只接收 replay 输出。左开右闭窗口按可见时间排序，不能把完整检查报告传入预测器。

旧格式 IMU 快照必须显式声明已处于 world_xy 坐标系的两个轴，不做坐标转换。只收录同序号、同采集时刻、同接收时刻且均已可见的轴对。时间相对明确原点保存。室温、湿度、缺轴和未知交付不填充为其他字段。旧档案不保存预测可见时间，不得用快照回答更早截点。

## Deliver a SenML window / 仅交付可见测量

Use `window` when the receiving application accepts SenML JSON. `export` always emits **all** measurements. With the exact synthetic example above the independently recorded SHA-256 for timing.json is shown below. For other files, obtain the expected digest from a trusted acquisition record kept separate from the two inputs. Recomputing a pin from a candidate file at replay time cannot detect substitution.

接收方只读 SenML 时使用 window。export 始终导出全部测量。下列摘要只适用于上述固定合成示例。实际工作应在采集时独立保存可信时间文件摘要，回放时不能从待核对文件临时计算期望值。

```sh
python3 -B -m kinet senml window room/room.json --timing room/timing.json --timing-sha256 0edc28b27af8c8443f7fdbd812400388f3f64dd3a4f0ab1375814820274e2d54 --as-of-ns 1735689600024000000 -o room/early.senml.json
```

```python
pin = "0edc28b27af8c8443f7fdbd812400388f3f64dd3a4f0ab1375814820274e2d54"
pack = senml.loads(raw, timing=timing, expected_timing_sha256=pin)
limited = senml.window(pack, as_of_ns=1735689600024000000, expected_timing_sha256=pin)
assert len(senml.loads(limited).readings) == 5
```

Window export, replay and IMU projection require a pin in both CLI and SDK. Inspection accepts one optionally. The log binds the original Pack. The trusted pin binds the log including the predictor identity. Neither check authenticates who measured a timestamp. Inspection alone cannot authorize predictor delivery. A changed delivery time that follows receipt may be plausible even if false. For the room example, moving both deliveries of sample 11 from +35 to +13 ms changes the unpinned +24 ms count from five to seven. The original pin rejects the replacement.

A window uses the same exclusive start and inclusive end as replay. It emits independent objects with n, u, bt, t and v only. Time denotes **measurement**, even when a later sample is delivered first. Empty windows fail without publishing a file. Use replay for an empty NDJSON result or for sequence numbers and delivery times. No timing evidence survives SenML normalization. Only feed the selected output to a downstream reader. The full original Pack must pass validation first. Errors, exit status and processing time do not offer process isolation.

window、replay 和 imu 均强制核对时间文件摘要，inspect 可选。时间文件又绑定原始测量文件。摘要不能证明时间戳真实。在保持测量不变的情况下，把序号 11 的两轴交付时间从 35 毫秒改为 13 毫秒，未固定摘要的 24 毫秒窗口会从 5 条变成 7 条。使用原摘要则拒绝替换。窗口左开右闭，按交付顺序排列，SenML 中仍保存采集时间。空窗口拒绝生成文件。需要空结果、序号或可见时间时使用 replay。全包会先完整验证，不能据此声称进程隔离。

### Independent implementation / 独立核对

Run `node tools/senml_peer.mjs python3 ".work/installed package/kinet.pyz"` with Node 22+ and an installed test build inside .work. On Windows use python or a Python executable path as the first argument. This local test uses only Node built-ins and runs the installed Python CLI as a separate process. It reads the original JSON number tokens with JSON.parse and evaluates the known fixture fields using BigInt at 24 decimal places. It also generates absolute decimal times with no bt. The five-record fixture covers name, value, time and unit inheritance, negative offsets, unit overrides, 1 ns separation and a measurement of 10⁻²⁴. The twelve-record room fixture is exported, independently parsed, re-encoded and read back. Future and unknown values are changed together with valid new evidence. The early window stays byte-identical. A stale source binding, a substituted log and truncation fail without output.

This is an independently written fixture reader and encoder for the documented subset. It is not an external product test or a general-purpose standards validator. No third-party SenML package is installed. Registered content-format and object-link fields (ct, bct, vlo) are outside this numeric profile and rejected. See the [IANA field registry](https://www.iana.org/assignments/senml/senml.xhtml).

独立核对脚本使用 Node 22 以上的标准库和定点整数运算。它验证已知数值样例，不能代替第三方产品认证。未安装第三方 SenML 依赖。注册字段 ct、bct、vlo 超出本子集，明确拒绝。

## Regression / 回归

With a verified branch installation and the public 0.4.0 pyz inside the checkout, run `python3 -I -S -B tools/senml_trial.py INSTALLED_PYZ OLD_PYZ`. The tool pins the old reader and checks the raw source and normalized JSON using independent rational arithmetic. Tests also change future values while holding the earlier predictor result fixed. The compact temperature test uses the example in RFC 8428 §2.

In the Windows trial, the old reader rejected the SenML array. Naive binary float addition collapsed a 1 ns difference to zero. Decimal parsing retained it. All twelve readings survived normalization. Cutoffs at 5, 24, 35 and 600 ms returned 1, 4, 2 and 3 new rows. Two had unknown delivery. The public reader verified the two-event archive at 24 ms (10 and 12). Event 11 only reached the predictor at 35 ms. Truncation and overwrite attempts left the source intact.

Windows 已实测旧读取器拒绝原始 SenML。十进制转换保住浮点相加丢失的 1 纳秒。四个窗口合计十条，另两条未知。第 11 号在 35 毫秒才交付，24 毫秒快照只含 10 和 12。没有使用真实传感器，也没有将实测范围推广到第三方客户端。
