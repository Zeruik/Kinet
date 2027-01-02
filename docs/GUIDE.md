# Kinet 0.12.1 preview · Operator guide / 使用说明

[Read-only recording preflight / 旧记录只读预检](HISTORY-PREFLIGHT.md) · [Install / 安装](BUILD.md) · [Rollback / 回退](RUNTIME.md)

[Import climate CSV and restore a report / 导入温湿度表与复验恢复](OBSERVATIONS.md) · [Research SDK / 研究交换](SDK.md)


[SDK and predictor replay / 增量交付与因果回放](DELIVERY.md)
[Archive, clock trials, journals, groups and rollback / 新版操作](RUNTIME.md)

[Install / 安装](BUILD.md) · [Examples / 样例](../examples/) · [Format / 格式](FORMAT.md) · [Validation / 验收](VALIDATION.md)

## First five minutes / 五分钟上手

**1 · Start locally / 启动**

Open the Windows x64 launcher `Kinet-Desktop.exe`. On the portable edition,
use `Kinet-Desktop.cmd` or `sh Kinet-Desktop.sh`. You can also open the portable
application with `python3 kinet.pyz desktop`. Use `py -3` on Windows. No account,
Internet connection or device is required. Leave the process running while you
use its private browser link. Use the language button in the upper-right corner.

Windows 独立版双击 `Kinet-Desktop.exe`。便携版可运行上面对应的启动器。
浏览器界面只访问本机。请保留控制台窗口，右上角切换语言。会话链接可访问这次的
本机数据，请勿将其发布或转发。若链接失效，重新启动并使用新链接。

**2 · Inspect a real packet in the simulation / 核对合成录制中的实际采样**

In S001, click the IMU name. The packet number, clock calibration, capture,
arrival and age explain the selected frame. Change the trace to Y acceleration.
Select the eye icon to hide or show its trace. Changes to the channels and the
Gray8/Ice palette affect display only.

在 S001 点击「惯性测量」，核对序号、时钟、源时间、校准采样时刻、接收时刻和帧龄。
图上的亮线表示已经过的轨迹，虚线是录制中后续的轨迹，推理不会使用这些未来点。
小方块代表视觉质心。将时间轴拖到 2.050 秒时，惯性帧龄约 37.533 毫秒，
超过 35 毫秒有效期，所以曲线留空。再前进一帧可看到丢包标记。

| Action / 操作 | Result / 结果 |
|---|---|
| Space / 空格 | Play or pause / 播放或暂停 |
| ← · → | Step one aligned frame / 逐帧移动 |
| Home · End | First or last frame / 首尾定位 |
| Drag the timeline / 拖动时间轴 | Pause and seek / 暂停并定位 |
| Click the trajectory / 点击轨迹 | Jump to the nearest plotted position / 跳至最近绘制点 |
| L | Mark a point or interval / 标记时间点或区间 |
| Esc | Cancel a dialog / 取消对话框 |

**3 · Save labels / 保存标注**

Use **Add label**, enter the interval in seconds and press Save. Equal endpoints
mark a point. Select **Labels** to search across sequences, jump, edit or delete.
Use **Export → Labels** before replacing a recording or stopping the service.
A browser refresh can recover labels while the same server remains active.
After restarting, open the same recording and use **Labels → Load labels**.

点击「添加标注」并输入以秒为单位的闭区间，起止相同表示一个时间点。标注保存在
本机会话内存中。页面刷新后可以重新读取；若结束服务，未导出的标注会丢失。
导入标注时会校验来源摘要。更换录制前请将录制和标注分别下载。手动标注供检索与
复核使用；当前位移模型使用未来时刻的编码器差值作监督信号。

**4 · Review the dataset / 查看数据集**

Open **Dataset** to see the split, missing data and source digest. Click a quality
record to inspect its time, or a sequence ID to switch tracks. The packet counts
above the replay header refer to the selected sequence. Dataset totals cover
the entire capture. Use **Open** to choose a Kinet CSV or JSON file, or create
another deterministic simulation. Files with unknown columns are rejected.

![Dataset split and quality log / 数据划分和质量记录](images/dataset.png)

点击「数据集」中的质量记录即可跳回对应时刻。可筛选过期、丢包、迟到等状态。
选择「打开」可读入 Kinet CSV 或 JSON，或重新生成指定种子、数量和时长的仿真。
可直接载入[开源样例](../examples/figure-eight.csv)。数据集导出只保留模型所需的
输入和时间信息；需要完整图像及遥测时请同时导出原始录制。

**5 · Train and deploy / 训练与部署**

Choose **Learning → Train & evaluate**. Read the baseline and the held-out
metrics. Lower errors are better. Use **Try deployment** to inspect the software
model, choose **Next valid window** and run inference. Export a bundle, open it
again and repeat. Corrupted bundles and unusable input windows are rejected.
The recorded future displacement is displayed separately for comparison only.

![Deployment and held-out comparison / 部署及对照](images/deployment.png)

在「学习」中点击「训练并评估」。若缺少样例，换用默认数据或增加有效序列。
进入「部署」选择有效窗口，运行离线推理。预测给出 200 毫秒后的 ΔX、ΔY，
单位为米。下方的记录位移仅供对照。可以导出软件部署包，再载入重复验证。
没有控制接口，所有开发板适配仍待实机验收。

## Reproducible terminal run / 可重复的终端操作

Run these from the source root. With a packaged build, replace `python3 -B -m kinet`
by its executable or `python3 kinet.pyz`. Each output must be new.

以下命令在源码根目录运行。Windows 可用 `py -3`，也可将命令前缀替换为
`.\Kinet.exe`。所有写入命令均使用新文件或新目录，避免覆盖原有数据。

```sh
python3 -B -m kinet demo --out first-run
python3 -B -m kinet verify first-run
python3 -B -m kinet inspect first-run/recording.json
python3 -B -m kinet replay first-run/recording.csv --seq S001 --stream imu --limit 6
python3 -B -m kinet align first-run/recording.json -o aligned.jsonl
python3 -B -m kinet label first-run/recording.json --seq S001 --start-ns 2050000000 --text outage -o labels.json
python3 -B -m kinet search first-run/recording.json --labels labels.json --text outage
python3 -B -m kinet dataset first-run/recording.csv -o dataset.json
python3 -B -m kinet train dataset.json -o model.json
python3 -B -m kinet evaluate model.json dataset.json
python3 -B -m kinet convert model.json -o bundle.json
python3 -B -m kinet infer bundle.json first-run/window.json
python3 -B -m kinet benchmark
```

`record` writes a new deterministic capture. With `--input` it validates and
transcodes a Kinet recording. It never opens a sensor. For custom producers see
[the independent writer](../examples/figure_eight.py). To resume a replay, select
the same sequence and pass `--start-ns`. The start is inclusive.

`record` 直接生成合成录制，或用 `--input` 校验并转换现有 Kinet 文件。回放中断后
使用同一序列与 `--start-ns` 重新定位，指定时间点包含在内。若多条消息时间戳相同，
恢复后请按序列、流和序号去重。较长数据暂请分成独立序列，保留原始文件。

## Leaving / 退出

Stop from **Kinet → Stop session** or use Ctrl+C. Exporting to a browser
initiates a download. Verify the file reached the chosen directory before
closing the service. Back up personal data separately. A desktop restart
creates a fresh session.

点击左上角的 Kinet 可查看署名与快捷键，进入「结束会话」后再次确认。浏览器发起
下载后请核对文件已保存再退出。重新启动服务会建立新会话。

可按[时间质量练习](QUALITY.md)核验分组和三种导出。 See the [timing exercise](QUALITY.md) for independent readback.

[采集回执与断点核对 / Checkpoints and reconnect](CHECKPOINTS.md) · CLI and SDK only. 仅命令行和开发接口提供。

[Kinet 0.12.1 local inbox / 预测器收件箱、回执丢失与恢复](INBOX.md) · [Streaming / 逐批确认与取消](INBOX-STREAM.md)

[SenML JSON · 温湿度和惯性数据 / Measurement exchange and delivery windows](SENML.md)

[历史窗口恢复 / Recover historical windows](CLOCK-RECOVERY.md) · 0.12.1 CLI and Python SDK.

[Offline SDK / 独立离线 SDK](SDK.md) · Extract the separate ZIP and keep the database outside the application directory.
