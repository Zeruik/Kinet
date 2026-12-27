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
