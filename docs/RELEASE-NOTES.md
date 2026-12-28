# Kinet 0.2.2 · Synthetic timing review and offline exports

[English](https://github.com/Zeruik/Kinet/blob/v0.2.2/README.md) · [简体中文](https://github.com/Zeruik/Kinet/blob/v0.2.2/README.zh-CN.md) · [Timing exercise / 时间质量练习](https://github.com/Zeruik/Kinet/blob/v0.2.2/docs/QUALITY.md)

Import the synthetic figure-eight CSV, mark a time interval and group related sequences by subject. Dataset → Review timing and export shows missing ticks, delayed and reordered packets, and receipt latency. Export the selected timing report without label text or signal values. Run examples/readback.py from the tagged source for the documented exercise.

导入合成八字轨迹，添加标注并按主体分组。在「数据集 → 时间质量与导出」核对缺测、迟到、乱序和可见延迟。导出的报告省略标注正文和信号值。按指南用源码中的独立脚本复算。使用新版 lifecycle.py 并存安装 0.2.1 和 0.2.2，再按需回退。不会自动迁移原档。

RVR1 conveys encoder receipt times with a constant synthetic 20 °C probe. The angle CSV is a separate fixed fixture. Offline format checks only. Neither Rove nor MotriLoom was run. 仅验证离线格式，未验证两个外部客户端。角度夹具的 4° 与 0° 对照展示未来数据泄漏，不代表硬件精度。

Windows x64 users can extract the entire Windows ZIP and open Kinet-Desktop.exe. With CPython 3.11+ run `python3 -I -S -B kinet-0.2.2.pyz desktop`. Use install.py with the portable ZIP and SHA256SUMS or lifecycle.py for side-by-side versions. The demo ZIP is MIT licensed. Check these unsigned downloads before running.

Windows 独立版请完整解压，打开 Kinet-Desktop.exe。便携版需 Python 3.11 以上。运行前请核对未签名发布物的 SHA-256。仅独立样例和演示数据包采用 MIT，第三方许可保持原样。

Linux portable checks cover WSL and hosted Ubuntu including ARM64 CLI.
Native Linux desktops, physical power loss, cross-volume copies and real sensors
remain unverified. 实际跨盘、断电和实体设备尚未验证。

```text
18784d8d3853c41c5e12898c417892628cff79600406726dc0cad9ecc4f26c4b  install.py
c3f0da113490dcfc0597ae700e186584276469da401dc6ab0ecaef213f429a03  kinet-0.2.2-demo.zip
ae3ad93834f84382fe9cafd76b748941a10ec6cea04ac749b2816d753d31fce6  kinet-0.2.2-portable.zip
da91998f1bc21747323a34cf05396fe0df34fda5716f7abef7a133a152400cf9  kinet-0.2.2-windows-x64.zip
02209dc19c2014de9c2adcec586d74b2d9a4b5559487990128c3560f5dd843e4  kinet-0.2.2.cdx.json
1782d730d24c20ccd88581f901a01649438ec6a060b7b73e9c94d3544db5e260  kinet-0.2.2.pyz
fcd0ec48cf56db1d340f2022b208f4297c295390de4d76b493f96152c9a52d14  lifecycle.py
```

© 2026 TechABJ · zeruik@qq.com
