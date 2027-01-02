<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/kinet-dark.svg">
  <img src="assets/kinet-light.svg" width="232" alt="Kinet">
</picture>

**[0.12.1 预览候选 · 只读历史](docs/HISTORY-PREFLIGHT.md)** · [构建](docs/BUILD.md) · [升级与回退](docs/RUNTIME.md)。下方保留旧预览与稳定版下载。

**[0.12.0 安装候选 · 三来源审核](docs/DESK-SYSTEM.md)** · 从安装包启动，人工确认时钟与复位。下方正式下载仍为 0.11.0。

**[研究交换 SDK](docs/SDK.md)** · 接收方凭两份文件和独立可信摘要离线复核。[查看三个合成样例](examples/exchange/)，包括零配对。

[跨频率配对指南](docs/SDK.md#cross-rate-pairing--跨频率配对)。明确选择策略，同一组 24 个合成窗口同时比较覆盖率与采集差上界。


[离线温湿度观测](docs/OBSERVATIONS.md) · 选择 CSV，校正时钟与单位，检查缺测，再用原表复验并恢复报告。请使用主程序，研究交换 SDK 只接受平面加速度和视觉坐标。

**Kinet 0.11.0** · 多模态机器人数据与离线学习运行时 · [English](README.md)

[下载](https://github.com/Zeruik/Kinet/releases/tag/v0.11.0) · [操作手册](docs/GUIDE.md) · [开源样例](examples/) · [验收记录](docs/VALIDATION.md) · [施工书](docs/MASTER-PLAN.md)

[下载独立 Python 与 Node.js SDK](https://github.com/Zeruik/Kinet/releases/download/v0.11.0/kinet-0.11.0-sdk.zip) · [四个合成窗口与断流重启演练](docs/SDK.md)

[恢复历史决策窗口](docs/CLOCK-RECOVERY.md) · 用原始分段和清单核验缓存，损坏后可以另建索引。

[双表视觉延迟实操](docs/HANDOFF.md) · 用合成 CSV 和已发布的读取器检查采集、特征完成和实际交付时刻。

[Cross-clock windows · 跨时钟交付窗口](docs/CLOCK-WINDOW.md)

[SenML JSON 使用指南](docs/SENML.md) · 读取温度、相对湿度和加速度。凭独立保存的时间文件摘要，按预测可见时间导出窗口。
[本地交付收件箱](docs/INBOX.md) · [流式批次与取消](docs/INBOX-STREAM.md) · 先保存请求，丢失回执后可只读核对再重试。


[按预测器可见时间回放](docs/DELIVERY.md)，支持 Python 增量交付和独立队列记录。

[采集回执与重连核对](docs/CHECKPOINTS.md)可在停流前确认已同步的事件，并在中断后核对实际保留的前缀。

[合成时间质量练习](docs/QUALITY.md)展示可见时间、标注与分组核验，以及三份导出文件的离线复算。

[档案存储](docs/COPY.md)可查看可用容量，按需创建和复核合成档案副本，不自动迁移。可选[离线固定分块](docs/LAYOUT.md)避免打包速度影响分块边界。

想知道某一刻模型实际能看到哪些传感器数据，可以在 Kinet 中打开录制，选中编码器、惯性测量、视觉或电量采样，逐项查看源时钟、校准后的时间和接收时刻。用完整轨迹划分训练和测试集后，能在本机训练、评估，导出模型并重新载入推理。

[项目主页](https://zeruik.github.io/Kinet/) · [0.2 操作指南](docs/RUNTIME.md) · [因果回放夹具](examples/causal.csv)

在「时钟」中逐点检查同步锚点、误差区间与未放行比例。时钟页单独运行合成实验，不改变当前录制。通过「数据集 → 分组设置」把同一主体的多段记录放进同一分区。

![合成时钟中断实验](docs/images/timing.png)

![Kinet 真实回放界面，含人工标注区间与四路合成传感器](docs/images/replay-labeled-zh.png)

## 启动

**Windows x64** 可直接下载[独立运行包](https://github.com/Zeruik/Kinet/releases/download/v0.11.0/kinet-0.11.0-windows-x64.zip)，对照 [SHA256SUMS](https://github.com/Zeruik/Kinet/releases/download/v0.11.0/SHA256SUMS) 校验后完整解压。双击 **Kinet-Desktop.exe** 进入工作台，命令行入口是 `Kinet.exe`。无需另装 Python。自研启动器未签名。

**Linux 或已有 CPython 3.11+ 的 Windows** 可下载[便携应用](https://github.com/Zeruik/Kinet/releases/download/v0.11.0/kinet-0.11.0.pyz)。校验后运行以下命令。Windows 请把 `python3` 换成 `py -3`。

```sh
python3 -I -S -B kinet-0.11.0.pyz desktop
```

从源码运行时，在仓库根目录执行以下命令。只使用 Python 标准库。

```sh
python3 -B -m kinet demo --out first-run
python3 -B -m kinet verify first-run
python3 -B -m kinet desktop first-run/recording.json
```

每次演示选择新目录。客户端通过本机浏览器显示。若未自动打开，可使用终端给出的会话专用链接，请勿分享。结束前记得导出标注。在界面点击 **Kinet → 结束会话**，或在终端按 Ctrl+C。可选安装路径、无桌面使用、迁移和卸载见[安装说明](docs/BUILD.md)。

## 从一条消息到一次预测

```mermaid
flowchart LR
    A[异步原始消息] --> B[单位、坐标与设备校验]
    B --> C[时钟域校准]
    C --> D[按接收时刻判断可用性]
    C --> E[原始事件定时回放]
    D --> F[20 Hz 因果对齐帧]
    F --> G[时间轴与标注]
    F --> H[按完整轨迹划分]
    H --> I[残差模型训练]
    H --> J[独立留出评估]
    I --> J
    I --> K[软件推理包]
    K --> L[离线预测]
```

[Kinet/1 格式](docs/FORMAT.md) 支持具备明确字段的 CSV 与 JSON。时间戳为整数纳秒。只有在当前时刻已经收到的采样才会进入特征。缺失和过期的位置会在波形上留空。单条序列即可回放、检索和标注，学习至少需要两条可用的独立序列。

| 可以这样操作 | 观察什么 |
|---|---|
| 把默认 S001 拖到 2.050 秒 | 惯性采样已经过期。点击传感器名称查看帧龄与时钟域。 |
| 按 L，指定起止点并导出标注 | 标注文件与当前录制的规范摘要绑定。 |
| 打开「数据集」 | 搜索序列，查看时钟漂移，点击质量记录跳回对应帧。 |
| 选择「学习 → 训练并评估」 | 在同一组留出窗口上比较模型与恒速基线。 |
| 打开「部署」 | 使用五帧输入进行软件推理，导出部署包并重新载入。 |

![程序实际生成的留出评估图](docs/images/learning.png)

## 默认样例的结果

种子 42 生成十条独立合成轨迹，共 8,020 条事件、1,210 个对齐帧。其中 S005 与 S006 完整留出。用五帧历史及当前观测预测 200 毫秒后的二维位移。只用 757 个训练窗口拟合模型及归一化参数。两种方法都在相同的 187 个测试窗口上评分。

| 方法 | 位移均方根误差 | 平均欧氏误差 |
|---|---:|---:|
| 恒速基线 | 45.014 毫米 | 43.139 毫米 |
| 时序岭回归 | 1.237 毫米 | 1.089 毫米 |

只提供两条各一秒的样本时，模型曾落后于恒速基线。以上指标仅适用于对应的合成数据。[学习与输入约束](docs/LEARNING.md) · [可重算演示包](https://github.com/Zeruik/Kinet/releases/download/v0.11.0/kinet-0.11.0-demo.zip)

## 已验范围

- 已运行 Windows x64 和 Ubuntu x86-64 软件路径，使用 Canvas 2D 显示与 CPU 参考推理。
- 当前录制有明确内存及文件边界，输入上限为 16 MiB。另有[独立的 8 字轨迹样例](examples/)，可以脱离 Kinet 生成。
- 该版本没有设备发现或控制功能。ROS 传输、开发板部署、macOS、移动端和 ARM64 均未实测。详见[平台矩阵](docs/PLATFORMS.md)、[流式设计](docs/STREAMING.md)和[图形评估](docs/GRAPHICS.md)。
- [历史问题与实测证据](docs/VALIDATION.md) · [安全说明](SECURITY.md) · [软件物料清单](SBOM.md) · [版本记录](CHANGELOG.md)

**© 2026 TechABJ** · [zeruik@qq.com](mailto:zeruik@qq.com)。独立开源样例和合成演示包采用 [MIT 许可](examples/LICENSE)，其余原创内容适用[项目条款](LICENSE)。[第三方声明](NOTICE)单独保留。
