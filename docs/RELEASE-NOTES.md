# Kinet 0.6.0 · Cross-clock causal windows

[English](https://github.com/Zeruik/Kinet/blob/v0.6.0/README.md) · [简体中文](https://github.com/Zeruik/Kinet/blob/v0.6.0/README.zh-CN.md) · [Clock walkthrough / 跨时钟实操](https://github.com/Zeruik/Kinet/blob/v0.6.0/docs/CLOCK-WINDOW.md)

Use `clock audit` to explain uncertainty offline and `clock window` to export confirmed values. Keep independently pinned evidence alongside Kinet/1 recordings. A delivery interval spanning the decision stays out until its upper endpoint. Unknown delivery remains excluded. Existing 0.5.0 projects retain their producer identity.

跨时钟窗口按完整交付区间判断，未知交付不会成为特征。提供双表和三时钟合成样例、重置分段、旧工程迁移与回退。原始录制格式不变。

Portable CLI requires Python 3.11+. Windows x64 includes CPython. ARM64 checks cover portable CLI only. Synthetic examples assume bounded affine drift. No device or hard real-time guarantee. All Kinet artifacts are unsigned. Verify SHA-256 before use.

便携版需 Python 3.11+，Windows x64 独立包内置解释器。ARM64 图形桌面待验。仅用合成数据，未验证硬件或硬实时性。发行物未签名，请核对摘要。

```text
4c714e6cbbbd4339a19c94925bd09978becc72f6f38f33dc875be1148f6759ac  install.py
d0d04b0d438833f14531d7e0889a60052017de2466316c86177fc99bd3447209  kinet-0.6.0-demo.zip
13f8f8efd2f947bedbf4190dd384b1dd0e1501fb81678736f781400734758625  kinet-0.6.0-portable.zip
8a1f0be854a9d884c1b10bbee949e6f79604dd529effbc7f854b205ef6d571bb  kinet-0.6.0-windows-x64.zip
16af336d38a92e42b53c90cfccc19f3bbc120e86da0793db1a8dd285d2cebded  kinet-0.6.0.cdx.json
8daf5487a89c82af96d6fdf466f51dd2da615f294202f918fe162238504eae18  kinet-0.6.0.pyz
2f4b9abd8aaed0c0b806e73869d7e7080edabbcace385e80d8107c0c41f9fd18  lifecycle.py
```
