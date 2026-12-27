# Kinet 0.1.0 · Offline replay and learning / 多模态回放与离线学习

Trace a prediction back to the sensor samples available at that instant. Replay a four-stream synthetic capture, inspect a missing IMU sample, mark an interval and compare a temporal model with constant velocity on held-out runs.

用四路合成数据追踪一次预测所用的观测，定位 IMU 缺口，标注异常，并用未参与拟合的完整轨迹对照恒速基线。全部推理在本机软件中完成。

[中文说明](https://github.com/Zeruik/Kinet/blob/v0.1.0/README.zh-CN.md) · [English](https://github.com/Zeruik/Kinet/blob/v0.1.0/README.md) · [Guide / 使用手册](https://github.com/Zeruik/Kinet/blob/v0.1.0/docs/GUIDE.md) · [Validation / 实测](https://github.com/Zeruik/Kinet/blob/v0.1.0/docs/VALIDATION.md)

![Kinet](https://raw.githubusercontent.com/Zeruik/Kinet/v0.1.0/docs/images/replay-labeled.png)

| File | Use / 用途 |
|---|---|
| `kinet-0.1.0-windows-x64.zip` | Extract all files, open `Kinet-Desktop.exe` or use `Kinet.exe`. Includes CPython. 完整解压后运行，无需另装 Python。 |
| `kinet-0.1.0.pyz` | Run `python3 -I -S -B kinet-0.1.0.pyz desktop` with CPython 3.11+. Windows 可用 `py -3`。 |
| `kinet-0.1.0-portable.zip` and `install.py` | Optional per-folder launchers and verified removal. Keep `SHA256SUMS` beside them. 自选目录安装，按清单卸载。 |
| `kinet-0.1.0-demo.zip` | MIT synthetic run with nine verifiable outputs. Extract into a new folder and run `verify` on it. 解压后对目录执行复算。 |
| `kinet-0.1.0.cdx.json` | Software bill of materials. Windows ZIP includes upstream notices and SPDX. 依赖与第三方许可见包内清单。 |

Project packages are unsigned. Check the source and the following SHA-256 digests. Use a short directory for Windows command wrappers. Recording limit 16 MiB. Export labels before stopping. Windows x64 and Ubuntu x86-64 software were exercised. No real hardware or OS-wide installer is included.

项目发布物未签名。运行前请确认来源、核对摘要。录制文件上限 16 MiB。Windows 批处理入口优先使用短路径。退出会话前请导出标注。此版本不连接硬件，不注册系统服务。

```text
40733df466355046a6d52e3e9c3aa4e723d51bf300407facf3b939dbe7e5f3e4  install.py
b3b7dbbf29990eb2ec34a5e8b274fb3016a4e3facec36657147fc813e6b4c680  kinet-0.1.0-demo.zip
dd141d19c1c0b2786d33cb70ecf8ed31e491f8b5dab2277d1c25966505b4d3c6  kinet-0.1.0-portable.zip
6931d20873a293d8cf0b92cfac9d66bb14d8ead52f82bb8415669592e7a9ad52  kinet-0.1.0-windows-x64.zip
0f1512405d0e5dd215f0afe2d0b3799cdc1cbe01c82cb853157aba913234138e  kinet-0.1.0.cdx.json
2e032cace6edd1cf41c29080079903d96ba72412f4d39ad369aca175b02e34d1  kinet-0.1.0.pyz
```

© 2026 TechABJ · zeruik@qq.com · [Terms / 授权](https://github.com/Zeruik/Kinet/blob/v0.1.0/LICENSE)
