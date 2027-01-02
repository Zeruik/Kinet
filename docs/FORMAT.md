# Kinet 0.12.1 preview · Recording format / 记录格式

[Kinet/1 recording preflight and capture history / 记录预检与采集历史](HISTORY-PREFLIGHT.md)

[0.11.0 additions / 本版新增](OBSERVATIONS.md) · Earlier 0.1.0 evidence is retained below. / 历史结果按原版本保留。

Kinet reads and writes a versioned, in-memory sensor profile. Each sequence is an independent time domain starting at zero. Align and replay accept a single sensor or any subset of the four streams. Training needs multiple complete sequences with enough valid inputs. See [Learning](LEARNING.md) for the model's stricter contract.

Kinet 采用带版本的内存记录格式。每个序列独立从零计时。单传感器和多传感器记录均可对齐、回放。训练需要多段独立序列和足够的有效数据。模型另有更严格的输入条件。

## Try a two-packet capture / 两条消息即可试用

Save this UTF-8 text as `pulse.csv`. The gap in packet numbers is intentional. Keep the trailing commas.

将下方内容保存为 UTF-8 文件 `pulse.csv`，保留末尾逗号。示例故意跳过编号 1。

```csv
schema,source,stream,device,clock,origin_ns,drift_ppm,frame,seq,n,source_ns,received_ns,flags,x,y,vx,vy,ax,ay,cx,cy,battery,gray8
kinet.recording/1,import,encoder,test.encoder,local,0,0,world_xy,A,0,0,0,,0,0,0.25,1,,,,,,
kinet.recording/1,import,encoder,test.encoder,local,0,0,world_xy,A,2,100000000,100000000,,2,-2,0.25,1,,,,,,
```

From the project root, use `python3` on Linux or `py -3` on Windows. Choose new output filenames each time.

在项目根目录执行下列命令。Windows 下将 `python3` 换成 `py -3`。每次运行请选用新的输出文件名。

```sh
python3 -m kinet record --input pulse.csv -o pulse.json
python3 -m kinet inspect pulse.json
python3 -m kinet replay pulse.json --stream encoder --seq A --speed 0
python3 -m kinet align pulse.json --hz 20 -o frames.jsonl
python3 -m kinet search pulse.json --flag gap:encoder
```

At 20 Hz the three ticks are 0, 50 and 100 ms. The middle tick still uses packet 0 with a 50 ms age. The last tick carries `gap:encoder` and uses packet 2. The three undeclared sensors are marked missing throughout.

20 Hz 下会得到 0、50、100 毫秒三帧。中间帧仍采用编号 0，样本年龄为 50 毫秒。末帧采用编号 2，并出现 `gap:encoder`。其余三路一直标为缺失。

## Wire profile / 消息约定

The JSON equivalent of the CSV example is below. The profile uses exact field sets. `source` is a user-supplied provenance label of `synthetic` or `import`. Verify permissions and contents independently before sharing a recording.

对应的 JSON 如下，字段集合固定。`source` 表示声明的来源，可以是 `synthetic` 或 `import`。共享记录前需另行检查内容和数据权利。

```json
{
  "schema": "kinet.recording/1",
  "source": "import",
  "streams": {
    "encoder": {
      "device": "test.encoder", "clock": "local", "origin_ns": 0, "drift_ppm": 0,
      "frame": "world_xy", "units": {"x": "m", "y": "m", "vx": "m/s", "vy": "m/s"}
    }
  },
  "events": [
    {"seq": "A", "stream": "encoder", "n": 0, "source_ns": 0, "received_ns": 0,
     "flags": [], "values": {"x": 0, "y": 0, "vx": 0.25, "vy": 1}},
    {"seq": "A", "stream": "encoder", "n": 2, "source_ns": 100000000, "received_ns": 100000000,
     "flags": [], "values": {"x": 2, "y": -2, "vx": 0.25, "vy": 1}}
  ]
}
```

| Stream / 数据流 | Required numeric values and units / 读数与单位 | Frame / 坐标系 | Max age / 保质期 | Simulated rate / 合成频率 |
| --- | --- | --- | ---: | ---: |
| `encoder` | `x, y` in `m`, `vx, vy` in `m/s` | `world_xy` | 60 ms | 40 Hz |
| `imu` | `ax, ay` in `m/s^2` | `world_xy` | 35 ms | 80 Hz |
| `vision` | `cx, cy` in `m` | `world_xy` | 180 ms | 10 Hz |
| `telemetry` | `battery` in `%`, 0–100 | `base_link` | 500 ms | 4 Hz |

- Positions, velocity and inertial acceleration are already expressed in the shared planar frame, +x right and +y up. The producer handles calibration, units and gravity compensation before import. Telemetry attaches to the platform.
- `vision.values.gray8` is optional. It contains standard Base64 for 768 unsigned bytes, 32 pixels wide and 24 high, row-major from the top left. A missing preview does not erase valid `cx, cy`.
- CSV columns are fixed in the order shown above. Each event repeats its stream metadata. Units follow the table. Leave unrelated columns empty. Prefix CSV images with `b64:`. Use one physical line of up to 4096 characters per row. A declared stream with zero packets has one metadata row, blank from `seq` onwards.
- The canonical JSON writer sorts keys, preserves event array order and emits compact UTF-8 with one final LF. A recording ID hashes those bytes with SHA-256. Reordering raw rows changes the ID even when alignment gives the same result.

位置、速度、加速度统一到平面坐标，x 向右、y 向上。输入方负责标定、换算单位和重力补偿。视觉可附带 32×24 单通道预览，从左上角起逐行编码为 Base64。CSV 的图片列增加 `b64:` 前缀。列名、顺序和单位固定，无关列留空，每行最多 4096 个字符。已声明但没有消息的通道可单独写一行元数据，从 `seq` 起留空。规范 JSON 对键排序，保留原始消息顺序，末尾含一个 LF。调换原始行顺序会改变记录的 SHA-256 标识。

## Clock correction and availability / 时钟与可用性

For each device, `origin_ns` is its local counter at sequence time zero. Positive `drift_ppm` means that counter runs fast. A clock name shared by multiple streams has one calibration. Supply measured calibration explicitly. Imported counters must use sequence-relative origins for this profile.

```text
D = 1_000_000 + drift_ppm
t_ns = ((source_ns - origin_ns) * 1_000_000 + floor(D / 2)) // D
frame_tick(i) = floor(i * 1_000_000_000 / hz)
age_ns = frame_tick(i) - t_ns
```

1. Use integer nanoseconds. `n` starts at zero and increases per sequence and stream. Validate by packet number, allowing rows to arrive out of order. Reject duplicate numbers, equal or decreasing corrected capture times, and arrival times outside `[t_ns, t_ns + 2 s]`. Split resets into fresh sequences. A legitimate long pause and a forward jump on both clocks can look identical. The freshness limits still apply.
2. `events()` returns corrected capture order by `(seq, t_ns, stream, n)`. A raw event carries either `[]`, `["suspect"]` or `["invalid"]`. A gap is identified as a forward skip from the highest packet number seen at receipt. A lower number arriving afterwards is late. A gap may therefore indicate reordering or loss.
3. `align()` considers packets only once `received_ns <= frame_tick`. It holds the newest available capture per stream. A late, older packet cannot overwrite a newer one. Each sequence starts with empty state. The grid runs through the last corrected capture time, inclusive when on a tick. Arrivals beyond the final tick remain in the raw recording.
4. Each frame has `seq`, `t_ns`, nine numeric or null `values`, optional preview data in `gray8`, per-stream `latest_n` and `ages_ns`, and sorted flags. `missing`, `stale` and `invalid` produce null values and a null packet reference. Age stays visible except when there has been no observation. The lifetime boundary is inclusive. `suspect` retains the value. The selected sample retains its quality flags. New gap and late arrivals within the tick also appear, even if superseded.
5. `replay()` schedules raw events by corrected capture time. Playback uses a high-resolution monotonic performance counter and absolute deadlines per sequence to avoid accumulating handler delays. The first event of each sequence is immediate. Speed 0 bypasses the clock, otherwise use 0.001–1024×. Filter by sequence, stream or an inclusive time interval, then replay again to seek. Scheduling jitter varies with the host and load. Use causal frames for prediction.

时钟以整数纳秒表示。`origin_ns` 为序列起点对应的设备读数，正漂移表示设备钟偏快。收到消息前不会采用其中的观测。编号跳过时标记 `gap`，较小编号后来到达时标记 `late`，旧值无法覆盖新值。时间重复、回退或到达延迟越界时拒绝整份录制，时钟重置需另起序列。若两个时钟同时向前跳，单凭消息可能无法区分跳变与停顿，过期规则仍然生效。

帧保留所用编号和样本年龄。未收到、已过期、明确无效分别对应 `missing`、`stale`、`invalid`，将读数及引用置空。`suspect` 的读数仍可用于查看。回放依据校准后的采样时间，采用高分辨率单调计时器，以每段序列的首条消息为起点。速度 0 表示立即发出。可按序列、通道和时间区间重新定位。预测应使用按接收时间约束的对齐帧。

## Reproducibility and limits / 复现与边界

- `synthetic.generate(seed=42, sequences=10, seconds=6)` models ten separate planar trajectories. Each combines a varying ellipse with a second harmonic. Analytic derivatives supply velocity and acceleration. IMU measurements include a small periodic perturbation. Vision computes the centroid of a rendered target after subtracting a fixed grid background. Local clocks have offsets and signed drift. The generator adds jitter, delayed delivery, a short IMU outage, one dropped image per sequence and quality flags.
- At 20 Hz the default generates 8,020 events and 1,210 ticks. The canonical JSON digest is `72cf526d2d681fb499b0794959281c08071f6de89bc9962046e410688a28adf5`. The CSV digest is `677709b0601c00c2fcb71b8be2c9edddfa53d2ee9d38802a73ca5aa120db994f`. These are reference outputs for this simulated workload. Run `python3 -B -m unittest tests.test_core` to check clock math, image centroids, loss, delayed arrivals, file validation and playback.
- Limits apply together. Use 1–40,000 packets, up to 512 sequences, at most 600 s of corrected capture time per sequence, 1–1000 Hz for alignment and up to 80,000 total frames. Files must fit 16 MiB of UTF-8 text. For generation, use a signed 64-bit seed and 0.05–300 seconds per sequence. The combined event budget includes every nominal sample before simulated losses.
- `device`, `clock` and `seq` match `[A-Za-z0-9][A-Za-z0-9_.-]{0,63}`. Use a nonnegative 32-bit packet number, drift within ±10,000 ppm and nonnegative device timestamps up to 2⁵³−1. Numeric sensor magnitudes are bounded by 10⁹. JSON and CSV numbers follow JSON numeric syntax with at most 32 characters. Timestamps, counters, drift and origins must be integer literals. The reader rejects duplicate JSON keys, non-finite numbers and nonzero decimals that underflow to zero.

默认样例为十段独立的合成平面运动，包含解析速度和加速度、图像质心、遥测、采样抖动、时钟偏移与漂移、丢包和迟到。文件上限 16 MiB，最多 40,000 条消息、512 段序列、80,000 帧，每段采样时间不超过 600 秒。生成时按丢包前的总样本数检查上限。标识符、时间精度和数值范围见上表和约束。所有结果仅代表软件仿真。
