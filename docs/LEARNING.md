# Kinet 0.12.1 preview · Offline motion prediction / 离线运动预测

[0.11.0 additions / 本版新增](OBSERVATIONS.md) · Earlier 0.1.0 evidence is retained below. / 历史结果按原版本保留。

Kinet by TechABJ · Software simulation only / 仅限软件仿真

## Reproduce / 复现

Use Python 3.11+ at the repository root. The following code creates the synthetic capture in memory, fits the predictor, evaluates it and checks every held-out prediction after conversion. It uses the Python standard library and opens no devices.

在项目根目录使用 Python 3.11 及以上版本。以下示例直接生成合成数据、训练、评估，再用导出包逐窗核对留出集。全过程在内存中完成，无需网络或实体设备。

```python
import hashlib
import math
from kinet import core, dataset, learning, runtime, synthetic

recording = synthetic.generate(seed=42, sequences=10, seconds=6)
source_id = hashlib.sha256(core.dumps(recording).encode("utf-8")).hexdigest()
data = dataset.build(core.align(recording, hz=20), source_id)
model = learning.fit(data)
report = learning.evaluate(model, data)
bundle = runtime.convert(model)
adapter = runtime.SoftwareAdapter(bundle)

errors = [
    math.dist(learning.predict(model, window), adapter.predict(window))
    for window, target in dataset.windows(data, "test")
]
assert len(errors) == report["test_samples"]
assert max(errors) < 1e-12
print(data["split"], data["counts"])
print(report)
print(source_id, data["sha256"], model["sha256"], bundle["sha256"])
print("Maximum conversion discrepancy in metres", max(errors))
```

Run `python -B -m unittest tests.test_learning -v` for an independent numeric check. The tests include a hand-calculated feature vector, the stationarity equations of the ridge fit and a separate calculation of every test prediction and error metric. They also alter future values, remove frames, reverse clocks, relabel duplicate sequences and corrupt artifacts.

可用 `python -B -m unittest tests.test_learning -v` 运行核验。测试独立手算特征、检查岭回归最优条件、重算每个测试窗口的输出与误差，并覆盖篡改未来帧、丢帧、时钟回退、复制序列与文件损坏。

## What is measured / 预测目标

At 20 Hz, an input at aligned tick `t` spans `[t − 200 ms, t]` in five consecutive frames. The target is the encoder displacement `p(t + 200 ms) − p(t)` in metres, with `p = (x, y)`. These positions are the **latest available aligned observations**. With irregular delivery the separation of the two underlying capture times can differ from 200 ms. See [capture and alignment](FORMAT.md) for the source clocks, coordinates, release times and quality semantics.

每个输入窗口包含连续 5 帧，覆盖当前时刻及过去 200 毫秒。监督目标为 200 毫秒后与当前的二维编码器位置差，单位为米。两端都取对应网格上当时可用的最新观测，异步传输可能导致原始采集时差偏离 200 毫秒。时间域、坐标和到达时间见[采集与对齐](FORMAT.md)。

- The input channels are encoder `x,y,vx,vy`, IMU `ax,ay` and image-derived centroid `cx,cy`. Maximum ages are 60, 35 and 180 ms respectively, inclusive. Age must be a nonnegative integer in nanoseconds and cannot place a capture before sequence time zero. The upper absolute numeric bound is `10⁶` in the corresponding SI unit.
- Null values, absent ages, excessive age and `missing`, `stale`, `invalid`, `gap` or `suspect` flags on those streams disqualify a window. A `late` observation is usable once released if still fresh. Battery telemetry, preview pixels and manual labels stay out of the features. A target needs a valid encoder position only. The intervening four future ticks supply no features.
- Tick reversals, off-grid steps and backwards observation times fail validation. A whole missing tick skips every example that would span it. The software adapter raises `ValueError` for a bad input window. Wait for five new valid consecutive ticks before retrying.
- `counts.skipped` counts rejected candidates after reserving the first four and last four frames of each sequence. Sequences with no eligible examples fail the build. At least two training examples are required.

输入需要编码器位置与速度、IMU 加速度和图像质心。三路观测的新鲜度上限分别为 60、35、180 毫秒。缺值、过期、失效、丢包和可疑标记会淘汰对应窗口。迟到但已到达且仍在有效期内的观测可以使用。未来只读取目标时刻的合格编码器位置。电量、灰度预览、人工标注均不参与拟合。时钟回退或非整步跳变会触发错误，整帧丢失时不会跨缺口造样本。序列开头与结尾各 4 帧不计入候选窗口。每条序列至少需 1 个合格样本，训练集至少需 2 个。

## Partition and provenance / 划分与追溯

`kinet.dataset/1` stores the digest of the canonical recording, a compact projection of up to 80,000 aligned frames, timing, counts and a fixed partition. Supply 2–512 independent sequences. Sequence IDs are sorted by the SHA-256 digest of compact JSON `["kinet.split/1", id]`. The first `ceil(sequence_count / 5)` IDs form the holdout. Membership uses no signal values, labels or sample counts. Exact copies of the same numeric sequence with a different ID or shifted time origin are rejected. Adjacent examples inside one partition can overlap.

Keep every episode or subject independent **before** building. The software cannot infer shared subjects, transformed copies or repeated subsets from an ID. Avoid splitting a single run into new IDs. If tuning is needed, reserve separate validation sequences from training and hold the test set back. This release uses a fixed model configuration.

`kinet.ridge/1` stores training IDs, sample count, digest of training projections, learned moments and coefficients. The held-out signals and recording digest are excluded from the fit. Evaluation checks the training lineage and canonical split again. The data, model and deployment bundle each carry a body checksum. Compute it over sorted, compact ASCII JSON with `sha256` omitted using `json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False)`. Preserve numeric types when round-tripping artifacts. A raw file digest can differ because it also covers the checksum field and formatting. These unkeyed checksums detect changes but do not authenticate origin. Load trusted inputs only.

数据集保存原始录制摘要、最多 80,000 帧的紧凑投影、采样参数、统计与划分。按序列 ID 的固定哈希排序，前五分之一向上取整作为测试集。划分与信号数值无关。软件会拒绝改名或仅平移时间原点的完整重复序列，无法自动识别同一主体的不同片段。请在录入前保证 2–512 条序列相互独立，避免把同一次实验切开分别加入训练和测试。模型只记录训练侧的来源与参数，评估时复核划分和训练摘要。校验值用于发现内容改变，无法证明文件来源。

## Predictor / 预测器

The constant-velocity baseline is `0.2 × (vx, vy)`. Kinet fits a correction to this baseline using a two-output ridge regression. For each axis, first x then y, let `p, v, a, c` denote position, velocity, acceleration and visual centroid. The subscript `0` denotes the oldest frame and unsubscripted values denote the current frame. Let `e` and `q` be the current ages of the encoder and image in seconds.

| Feature order per axis / 每轴特征顺序 | Formula / 计算 |
| --- | --- |
| `velocity` | `v` |
| `accel` | `a` |
| `dv` | `v − v₀` |
| `mean_accel` | Mean of all five acceleration samples / 五帧加速度均值 |
| `vision_shift` | `c − c₀` |
| `vision_residual` | `c − p + v(q − e)` |
| `velocity_age` | `ve` |

For each of the 14 columns, compute the population mean `μ` and standard deviation `σ` on the training set alone. Use unit scale where `σ < 10⁻⁶`. With `z = (features − μ) / σ` and residual label `r = target − baseline`, minimize `mean(‖r − b − Wz‖²) + 0.001 ‖W‖²`. The intercept `b` is unpenalized. A Cholesky solve gives the two rows of `W`. No model search or test-driven feature selection occurs during fitting.

恒速基线为当前速度乘以 0.2 秒。模型依次对 x 和 y 轴提取上表的 7 个特征，以训练集均值和总体标准差完成标准化。近似常量列使用单位尺度。对真实位移与恒速结果之间的残差拟合双输出岭回归，正则项系数固定为 0.001，不惩罚截距。训练时不会使用测试集均值、方差或目标。

## Evaluation / 评估

For each held-out example let `d` be the Euclidean norm of the difference between predicted and observed displacement. `rmse_m = √mean(d²)` and `mae_m = mean(d)`. Each window has equal weight and the constant-velocity baseline uses the same windows. The report also gives per-sequence results.

On the default synthetic capture, Windows CPython 3.12.10 and Linux CPython 3.12.3 under WSL produced 757 train, 187 test and 186 skipped candidates. The test sequences were `S005` (93) and `S006` (94). The maximum discrepancy between the original and converted predictor across the test set was `1.13 × 10⁻¹⁶ m`. Application-level body digests matched across those two runs.

| Synthetic run / 合成样例 | Model RMSE (m) | Velocity RMSE (m) | Model MAE (m) | Velocity MAE (m) |
| --- | ---: | ---: | ---: | ---: |
| Seed 42, 10 × 6 s | 0.00123737 | 0.04501408 | 0.00108902 | 0.04313857 |
| Seed 42, 2 × 1 s | 0.07307796 | 0.06738882 | 0.07299982 | 0.06721383 |

On Windows, repeating the 10 × 6 s recipe with seeds 0 through 4 produced model RMSEs between 0.00131 and 0.00186 m, versus 0.02867–0.05272 m for constant velocity. In the short run above, the model lost to the baseline. These smooth synthetic episodes share a generator. Overlapping windows are correlated. The result gives no estimate of real sensor performance.

误差为预测与观测位移之差的二维欧氏距离。对相同窗口计算距离的均方根与均值，每个窗口权重相同。默认样例的两套运行环境均得到 757 个训练样本、187 个测试样本和 186 个淘汰候选。仅用两条 1 秒序列时模型落后于恒速基线。样例来自同一组合成运动方程，重叠窗口也存在相关性，结果无法外推到真实设备。

## Deployment SDK / 部署接口

`runtime.convert(model)` produces `kinet.affine/1`, a data-only JSON bundle. It divides each weight column by its training scale, subtracts the corresponding weighted mean from the intercept, then adds 0.2 to the matching velocity coefficient of each output. The resulting 2 × 14 matrix and 2-vector bias map raw features directly to `[dx_m, dy_m]`. The export omits training IDs and recordings.

Implement `runtime.Predictor` with `predict(window: list[dict]) -> list[float]` in trusted application code. `runtime.SoftwareAdapter(bundle)` validates and snapshots the bundle once. `runtime.predict(bundle, window)` also verifies it on each call. Each call takes exactly five chronological frames from a single sequence. Use `dataset.checked_window` to validate raw input. Keep only the latest five eligible frames per sequence and clear the buffer on discontinuities. A result is a displacement estimate in metres. No execution or actuator interface exists.

Only the `software` conversion target is implemented. No plugins are discovered or loaded from data. Future RK3588, K230 or ESP32 adapters require separate platform conversion, explicit authorization, independent test vectors, memory and latency measurements and hardware acceptance. No physical hardware, mobile or macOS results are claimed here.

部署包把标准化、残差回归与恒速项折叠成一个 2 × 14 的仿射变换，仅保留数据和摘要。`runtime.SoftwareAdapter` 加载时校验一次，每次预测仍需检查输入帧。适配器接收单条序列连续 5 帧，返回二维位移估计，单位为米。数据文件不能指定可执行插件。当前只支持 `software`。RK3588、K230 和 ESP32 仍需另行授权、转换、逐向量核对和实机验收。

## Incremental replay / 逐帧回放

`runtime.StreamPredictor` accepts aligned frames in replay order. Instantiate one runner per independent stream of frames. A runner keeps at most four past frames, so it has no access to future observations or labels. A valid five-frame window can exist at the end of a sequence even when its 200 ms target is unavailable. The default example produced 984 predictions. All 944 windows with labels matched the direct adapter exactly. The other 40 occurred in the final four ticks of the ten sequences.

按回放顺序逐帧传入对齐数据，每条独立数据流各用一个实例。运行器最多保留过去 4 帧。默认样例返回 984 个预测，其中 944 个具有未来标签，与逐窗推理逐一相等。其余 40 个位于十条序列末尾各 4 帧，仍能推理，但没有对应真值用于评估。

```python
# Continue the reproducibility example above.
runner = runtime.StreamPredictor(adapter)
predictions = {}
for frame in core.align(recording):
    delta = runner.push(frame)
    if delta is not None:
        predictions[frame["seq"], frame["t_ns"]] = delta

for part in ("train", "test"):
    for window, _ in dataset.windows(data, part):
        end = window[-1]
        assert predictions[end["seq"], end["t_ns"]] == adapter.predict(window)
print("Eligible ticks with or without target labels", len(predictions))
runner.reset()  # Explicit seek or a fresh replay.
```

| Event / 事件 | `runner.push(frame)` | `adapter.predict(window)` |
| --- | --- | --- |
| First four valid ticks / 首 4 个合格时刻 | `None` while collecting history | Rejects any list shorter than 5 |
| `gap:imu`, `gap:encoder` or `gap:vision` even with finite values / 有效数值仍带丢包标记 | Drops the flagged tick, clears history and returns `None` | Rejects each window containing that flag |
| `gap:telemetry` only / 仅电量丢包 | History retained | Allowed |
| Missing or stale required value / 必需观测缺失或过期 | Clears history and returns `None` | Raises `ValueError` |
| New sequence or skipped grid tick / 新序列或跳过整数个采样点 | Starts again with the current valid tick | Rejects mixed or discontinuous windows |
| Repeated, backward or off-grid step / 重复、回退或非整步跳变 | Clears history and raises `ValueError` | Raises `ValueError` |
| Deliberate seek / 主动跳转 | Call `runner.reset()` before the next tick | Supply a fresh complete window |

For a concrete gap at tick 5, streaming output is absent at ticks 5–9. Tick 10 can predict using fresh ticks 6–10. The stateless adapter raises on the five candidate windows ending at 5 through 9. The runner discards its history if a custom adapter fails or returns invalid displacement values.

例如第 5 号时刻出现 IMU 丢包标记，即使数值仍然齐全，运行器也会清空历史。第 5 至 9 号时刻均返回 `None`。若后续帧有效，第 10 号时刻可凭 6 至 10 号帧恢复预测。直接对前面 5 个含失效标记的候选窗口调用单次推理，都会触发异常。适配器报错或输出非法时，运行器同样丢弃历史。
