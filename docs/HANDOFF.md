# 两张表检查视觉延迟 · Check visual latency with two tables

[主表 / Observations](../examples/observations.csv) · [视觉特征 / Visual features](../examples/visual.csv) · [回放样例 / Replay](../examples/handoff.py)

### 不写代码先看一次

在上方两个 CSV 页面分别选 **Download raw file**。用表格软件按 UTF-8、逗号分隔打开副本，代号按文本读入。模板只有虚构数据，12 条主表记录，7 条视觉记录。保留原件。无需视频、联网服务、训练或设备。

1. 两表都筛选 `subject=P1`、`session=S1`、`segment=A`。第一帧在 100 ms 采集，120 ms 到达处理端，160 ms 完成计算并交付预测端。检查主表的 140、160、180 ms 三行。140 ms 只能在事后看到这帧，160 和 180 ms 才能把它用于预测。第二帧即使已完成，交付时间空白也必须排除。
2. 换到 P2。160 ms 处理完，190 ms 才交付。180 ms 不能用，190 ms 可用。换到 P3，主表交付未知，整行不产生预测输入。
3. 回到 P1 的首段。260 ms 才交付的 170 ms 旧帧不能覆盖已交付的 200 ms 新帧。断流后按采集年龄检查，240 ms 时限含边界。440 ms 仍可用，441 ms 必须空缺。换会话或实验段后从空状态开始。

### 两表怎么填

| 字段 / Field | 含义与选择 / Mapping |
|---|---|
| `subject`, `session`, `segment` | 匿名分组代号、会话、实验段。两表三列全同才能配对。时钟重置换段。Split by subject only. The sample has 3 subjects and 5 sequences. |
| `n`, `time_base`, `time_unit` | 每源每段从 0 编号。trial 是同一段共用的相对零点，单位 ms。Source counter, shared trial origin, integer milliseconds. |
| `timestamp_ms`, `received_ms` | 采集时刻、处理端接收时刻。主表采集时刻也是这里的决策时刻。Capture and receiver arrival. Use the main capture as the decision tick in this example. |
| `ready_ms`, `visible_ms` | 特征完成、预测端实际可用。两表选择后者作可见列。Feature completion and actual predictor visibility. Map the latter on both tables. |
| `motor_deg`, `imu_ax_m_s2`, `imu_ay_m_s2` | 主表同步输入，角度 °，世界平面加速度 m/s²。Angle in degrees and planar acceleration in m/s² share one delivery. |
| `cx_m`, `cy_m` | 世界平面质心坐标，单位米。Calibrated synthetic planar coordinates in metres. |
| `target_deg` | 仅作预测标签的模拟参考角度 °，不作输入。Synthetic reference angle in degrees, label only. No forecast horizon is inferred. |

按 [MotriLoom Core v0.1.8 源码预览说明](https://github.com/Zeruik/motriloom/tree/v0.1.8/MotriLoom-Core) 对照时，选「导入主表和视觉特征表」，先主表再视觉表。两边都选 `timestamp_ms`、ms、人员、会话、实验段及 `visible_ms`。仅勾选上表的角度、加速度和质心坐标作特征。核对时间与分组后停在预览。P1 的两次会话必须在同一分组内划分。样例用于检查字段和时序，长度不足以评估模型。未实测该外部客户端。

没有可见列就只做离线采集配对。已映射列的空格或空值不能补成采集或接收时间，本例用空字段表示未知。只有确认接收即完成且同步交付时才能用接收时间代替。不同源先核对时钟锚点和误差，本例假定已精确对齐。时钟关系不明时不要输出因果结论。

### English walkthrough

Download both raw CSVs above and open copies as comma-separated UTF-8 text. Use text IDs. Filter both sheets to P1 / S1 / A. At 140 ms the frame captured at 100 and received at 120 is still processing. At 160 and 180 it is usable. Ignore the next frame with blank delivery. P2 finishes at 160 and reaches the predictor at 190, so it misses 180. P3 lacks a main delivery and yields no decision. At P1's 260 tick keep capture 200 despite the older frame arriving last. With a 240 ms inclusive age limit it expires after 440. Never carry state across a reset or session.

For the linked source preview, open the two-table import, observations first. Map capture, ms, subject, session, segment and visibility on both sides. Select only the five physical inputs and the separate target above. Stop at the grouping preview. Keep P1 together across sessions. Missing visibility mapping permits only retrospective capture pairing. Blank mapped cells provide no evidence. Arrival is usable only with immediate processing and delivery. Verify clock offsets and uncertainty first. This lesson assumes an exact common clock. External GUI interoperability and real-time behaviour remain unverified.

### 复核固定样例 · Reproduce the fixed example

保留分支中的两张原表和样例脚本，下载 [Kinet 0.5.0 读取器](https://github.com/Zeruik/Kinet/releases/download/v0.5.0/kinet-0.5.0.pyz) 到本地。用 Python 3.11+ 从源码根目录运行。Replace the last argument with the local path to the original reader. No build is required.

    python -I -S -B examples/handoff.py kinet-0.5.0.pyz
    python -I -S -B examples/handoff.py kinet-0.5.0.pyz --age-ms 79

默认输出 11 个决策，其中 6 个有视觉输入。第二条命令让 180 ms 的 80 ms 旧帧过期。脚本先校验读取器和两表原始字节，再核对独立写定的模拟交付记录。门控器只接收截至当时已交付的 IMU 与视觉包。角度随同一条主表记录在门控后附加。完整文件校验需要读全表，不能据此声称物理隔离未来数据。

The default output has 11 decisions and 6 visual matches. At a limit of 79 ms the 80 ms old frame misses 180. The script checks the reader and CSV digests, matches a separately specified synthetic delivery log and advances one Kinet DeliveryGate per sequence. Only current gated main rows unlock their angle. Labels stay out. Validation reads the full fixture offline. This source example makes no changes to the archive or installed app. Full SenML exports and old IMU snapshots alone cannot establish delivery. No generic video, motor or SenML import is provided.
