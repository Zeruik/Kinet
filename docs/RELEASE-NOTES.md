# Kinet 0.2.0 · Causal timing and indexed archives

[English](https://github.com/Zeruik/Kinet/blob/v0.2.0/README.md) · [简体中文](https://github.com/Zeruik/Kinet/blob/v0.2.0/README.zh-CN.md) · [Walkthrough / 操作](https://github.com/Zeruik/Kinet/blob/v0.2.0/docs/RUNTIME.md)

Inspect clock uncertainty and arrival times, seek compressed recordings, audit label revisions and split by subject. Includes an offline version manager and a synthetic late-arrival counterexample. No device connections. The timing experiment is synthetic.

新增按到达时刻检索、分块压缩与故障恢复、独立时钟实验、标注撤销与重做、主体分组和离线回退。保留 0.1.0 演示复算。合成实验不代表硬件结果。

![Timing](https://raw.githubusercontent.com/Zeruik/Kinet/v0.2.0/docs/images/timing.png)

Windows x64 users can extract the entire Windows ZIP and open Kinet-Desktop.exe. With CPython 3.11+ run `python3 -I -S -B kinet-0.2.0.pyz desktop`. Use install.py with the portable ZIP and SHA256SUMS or lifecycle.py for side-by-side versions. The demo ZIP is MIT licensed. Check these unsigned downloads before running.

Windows 独立版请完整解压，打开 Kinet-Desktop.exe。便携版需 Python 3.11 以上。运行前请核对未签名发布物的 SHA-256。仅独立样例和演示数据包采用 MIT，第三方许可保持原样。

```text
bbdb46f23a3a94619d36ddcfd536f32eb42098e0adb92012477dfb4dd5a7032f  install.py
7510ecabf21c56eb65e4585db88a18d1090e5d112dd8a17bdce78053e5f328e0  kinet-0.2.0-demo.zip
8ad5cd6af1d11a46ae8fa7c0874de2eb6fc8e50ac6b4d72c5c8f776972b7376c  kinet-0.2.0-portable.zip
ee28c322d4d7651c1353cf53717040ab5ddd6ac8f04985ee9c3a39a9ac1376fa  kinet-0.2.0-windows-x64.zip
2c9c59680cf133e5230269f653730ef6395f3e21e09c49647aed1e77378be746  kinet-0.2.0.cdx.json
64234089f683f893fdb84b714b7f4483739c157becf34983319cdab224a9470e  kinet-0.2.0.pyz
c4a50b71987899b83ca8a33df0c4d230ea3d76a819b75ae1385bb69e57593a6f  lifecycle.py
```

© 2026 TechABJ · zeruik@qq.com

## Unreleased / 开发中

[Archive storage / 档案存储](COPY.md) adds read-only diagnostics and explicit, verified synthetic copies. Existing 0.2.0 readers can open these archives. 尚未发布，原版附件不变。
