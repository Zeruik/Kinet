# 时间质量与导出 / Timing review and export

Kinet 0.2.2 · 截图来自 Windows x64 独立包的新会话。请从同版本源码解压 examples 目录。
Screenshots show a fresh session in the Windows x64 package. Extract examples from the matching source archive.

## 亲自验证 / Try it

1. 打开 [合成八字轨迹](../examples/figure-eight.csv)，选择 F01。在 1.300 至 2.000 秒添加一条标注，正文任意。
   Open the synthetic figure-eight CSV. Label F01 from 1.300 to 2.000 seconds with any text.
2. 在数据集页下载分组模板，将 subjects 中 F02 的值改为 F01 的值，保留 source_id，导回模板。两条轨迹应同属训练集，另一主体留出。无主体表时只按轨迹隔离。拒绝训练的输入显示未分配。
   In Dataset, export the group template. Give F02 the same subject as F01, preserve source_id and import the edited template. Both belong to train. One independent subject is held out. Without a map, isolation is by sequence only. Rejected learning inputs show Unassigned.
3. 在「时间质量与导出」中逐个下载 JSON、RVR1 和角度 CSV 到同一空目录。每次下载后重新打开面板。在仓库根目录运行下方命令，将路径替换为该目录。
   Reopen Review timing and export for each download. Put all three files in one empty folder. From the repository root, substitute that folder below.

```sh
python -I -S -B examples/readback.py "my exports"
```

脚本只校验上述练习，使用标准库，直接从原始 CSV 复算。不会连接其他应用或访问硬件。
The standalone checker covers this exact exercise. It recomputes from the source CSV using the standard library. No device or external app is involved.

![时间质量面板](images/quality-zh.png)
![Timing review](images/quality-en.png)

## 如何读数 / Interpretation

- `kinet.quality/1` 仅限声明为 synthetic 的录制。纳秒时间来自各时钟的 source_ns，扣除原点并按漂移校正为 capture_ns。收到时才对预测可见。每 50 ms 取当时已收到的最新样本，恰好在边界到达也可用。缺测指尚无样本，过期另计，不可用还包含无效样本。
  The synthetic declaration is supplied by the producer. Per-clock origin and drift convert source_ns to capture_ns. Receipt defines predictor_visible_ns. Each 20 Hz tick considers only packets already received, including ties. Missing means no sample yet. Stale counts expired samples. Unusable includes missing, stale or invalid samples.
- past_first_tick 统计错过采集时刻及其后首个网格点的包。after_grid 指最后一个回放时刻后才收到。乱序和序号跳跃分别计数，跳跃不能证明永久丢包。p95 为可见减采集的最近秩分位数，无包时为 null。
  Delayed packets arrive strictly after the first tick at or after capture. after_grid counts arrivals beyond the final tick. Reordering differs from a sequence gap, which may be filled later. Delay p95 uses nearest rank on receipt minus capture, null for an absent stream.
- F01 共 298 包、81 帧。惯性测量 159 包中 80 包错过首个网格时刻，缺测与过期各一帧，p95 为 3 ms。这是合成输入的设定。
  F01 has 298 packets and 81 ticks. Of 159 IMU packets, 80 missed their first tick. One tick is missing and one stale. The 3 ms p95 describes the fixture only.
- 仅包含所选序列的标注区间。正文、主体号、信号值不导出。主体分组是用户提供的，程序核对训练与测试的主体交集。分享前检查序列号、时钟名、源摘要和时间。导出不会迁移或覆盖原录制。
  Label intervals are scoped to the selected sequence. Text, subject IDs and signals are omitted. Subject membership is user-supplied. Kinet checks split overlap. Review clock and sequence IDs, source hash and timing before sharing. No automatic migration or source rewrite.

## 外部接口边界 / Interchange limits

- `kinet-probe.rvr` 遵循 [Rove RVR1](https://github.com/Zeruik/rove-runtime/blob/main/docs/PROTOCOL.md)。将编码器接收时刻从首包归零，使用恒定合成温度 20 °C，方差字段为零。无编码器则不提供。报告含原点及 SHA-256。
  Only encoder receipt cadence is preserved. Each 48-byte frame carries a constant synthetic 20 °C with unknown variance. Time starts at first receipt. The report supplies origin and digest. The checker verifies the header, frame CRCs, lengths and timestamps. No encoder means no probe.
- `kinet-causal.csv` 是面向 MotriLoom / Rove 的独立固定 `causal.angle/1` 夹具，不从轨迹推导角度。1000 ms 预测时只能看到 985 ms 到达的 20°。990 ms 采集的 24° 到 1008 ms 才可见。保留未知行。1010 ms 真值为 24°，持续值误差 4°，仅按采集时间筛选会泄漏并误报 0°。
  This separate fixture preserves the unknown row. At 1000 ms the last visible value is 20° at 985 ms. The 990 ms sample becomes visible at 1008 ms. Against 24° at 1010 ms, persistence errs by 4°. Capture-only selection leaks and yields 0°. Neither external client was run. No public MotriLoom import contract was verified. 未验证两端客户端导入或实机性能。
