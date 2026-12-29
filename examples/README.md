# Independent CSV producer / 独立 CSV 生成器

These open-source examples are copyright 2026 TechABJ, released under
[MIT](LICENSE). They can be regenerated using only the Python standard library.
All inputs are simulated. No ROS or device software is used.

独立样例采用 [MIT 许可](LICENSE)，归 TechABJ 个人所有。只需 Python 标准库即可
重新生成，无需连接设备、安装应用或使用 ROS。以下命令在仓库根目录执行。

    python examples/figure_eight.py sample.csv
    python -m kinet inspect sample.csv
    python -m kinet replay sample.csv --seq F01 --stream imu --speed 0 --limit 3
    python -m kinet desktop sample.csv

The checked-in [figure-eight.csv](figure-eight.csv) has five four-second
episodes with analytic velocity and acceleration, camera centroids, 32 × 24
Gray8 frames, and battery telemetry. The periods are 50, 25, 100 and 250 ms.
Two IMU packets are deliberately omitted per episode. The fixture SHA-256 is
`734426fc25eda1c80f2b8f02398d0f8ccbf911d73baaad81b5bee523cf25c6b0`.

[figure-eight.csv](figure-eight.csv) 含五条四秒的 8 字轨迹。编码器、惯性测量、
视觉及电量的周期分别为 50、25、100 和 250 毫秒。每条轨迹刻意丢弃两个惯性包。
测试使用生成器单独保存的模拟时间，逐包核对校准后的时间，并检查丢包标记。

The [release demo](DEMO.md) is a second, different fixture. It packages nine
interoperable files with the default in-app simulation and a checksum manifest.
[发布演示包](DEMO.md) 使用应用内默认仿真器，是另一套独立样例。

## causal.angle/1 · 可见时间夹具

Run `python3 causal.py` alongside [causal.csv](causal.csv). At 1,000 ms only 20° is available. The 24° sample was captured at 990 ms but becomes visible at 1,008 ms. Persistence against the 1,010 ms target yields 4° error. The deliberately leaky capture-only comparison yields 0°. Keep the unknown row, clock domain, epoch, sequence and synthetic provenance intact. This MIT fixture needs no runtime installation.

运行 `python3 causal.py`。980 毫秒采集的 20° 在 985 毫秒可见。990 毫秒采集的 24° 到 1008 毫秒才可见。1000 毫秒预测、1010 毫秒目标为 24°，持值误差 4°。只按采集时间切分会造成泄漏，得到虚假的 0°。未知行保留，不能补成零。纯合成夹具，可供独立软件离线读入。

[独立读回 / Independent readback](../docs/QUALITY.md) uses readback.py with three downloaded synthetic exercise files.

[两张表检查视觉延迟 · Visual latency walkthrough](../docs/HANDOFF.md) · [主表 / Main](observations.csv) · [视觉 / Vision](visual.csv). This fixed example also requires the public Kinet 0.5.0 reader.

[Clock-window example / 跨时钟样例](../docs/CLOCK-WINDOW.md) · Generate two reset segments and compare the audit to confirmed features on the 0.10.0 candidate.

[恢复断流后的历史窗口 · Replay across gaps](../docs/CLOCK-PREFIX.md) · Development source and a pinned 0.10.0 reader.

[Research exchange / 研究交换](../docs/EXCHANGE.md) · Synthetic walk and cart manifest + CSV fixtures. MIT, see LICENSE.

[Expired / 过期样例](exchange/expired/) keeps six decisions and zero eligible pairs. MIT synthetic data.
