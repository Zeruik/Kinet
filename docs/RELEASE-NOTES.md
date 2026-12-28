# Kinet 0.5.0 · SenML JSON and verified delivery windows

[English](https://github.com/Zeruik/Kinet/blob/v0.5.0/README.md) · [简体中文](https://github.com/Zeruik/Kinet/blob/v0.5.0/README.zh-CN.md) · [CLI, SDK and sample](https://github.com/Zeruik/Kinet/blob/v0.5.0/docs/SENML.md)

Exchange temperature, relative humidity and acceleration in bounded SenML JSON packs. The new CLI and Python API retain decimal nanosecond precision. Use senml export for all measurements. Use senml window to share only measurements delivered to the specified predictor by a cutoff. Window export, replay and IMU projection require an independently saved SHA-256 of the timing file. Unknown deliveries stay out. Keep the original Pack and timing evidence together.

支持温度、相对湿度和加速度的有界 SenML JSON 数值交换。完整导出保留所有测量。按可见时间导出、回放和 IMU 投影须核对独立保存的时间文件摘要。未知交付不会进入预测输入。旧版可读 Kinet/1 投影，不能直接读 SenML。

Extract the entire Windows x64 ZIP or run the portable edition with CPython 3.11+ and SQLite. Use the matching lifecycle.py for side-by-side install and rollback. Back up your data and verify the unsigned downloads. Examples use MIT. Original third-party terms remain in effect. The included tests use synthetic inputs and an independent Node reader. No full SenML support, third-party certification or hardware validation is claimed.

Windows x64 请完整解压后运行 Kinet.exe 或 Kinet-Desktop.exe。便携包需含 SQLite 的 CPython 3.11 以上。使用本版 lifecycle.py 并存安装与回退。下载未签名，请核对摘要。仅验证合成数据和本文档规定的数值子集。

```text
2a73ca4329d1a82fc81e2fe291d072f7b6931d8464c5edb914fe027c1ee9dbf6  install.py
4d943afd365a9503d2787305b906bd0b89046b758f2a95c025985e946eb2d53b  kinet-0.5.0-demo.zip
94a38d37ddc6e4bb69510f3cb76922b8cdede9eb9d020bb7d732d4312d0148ca  kinet-0.5.0-portable.zip
cd63a9e6ae1dcc764b38702b07c149fd8e7e134a1a28bb5025542e76762fe882  kinet-0.5.0-windows-x64.zip
4bb4acfb090489aa42ff13ad26578d65b7975f799dcdc0c5f3e1a88327284987  kinet-0.5.0.cdx.json
a4d551711544b35d832bca146a31f049840d8e925e7fbc6e2e088d241f8a5604  kinet-0.5.0.pyz
31853e89fc3d64ca69e24e4ca6123ac8e2bc457b8fb0917adf66506dd0e85db5  lifecycle.py
```

© 2026 TechABJ · zeruik@qq.com
