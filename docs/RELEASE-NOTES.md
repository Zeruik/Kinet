# Kinet 0.3.0 · Causal replay and predictor delivery

[English](https://github.com/Zeruik/Kinet/blob/v0.3.0/README.md) · [简体中文](https://github.com/Zeruik/Kinet/blob/v0.3.0/README.zh-CN.md) · [Python SDK](https://github.com/Zeruik/Kinet/blob/v0.3.0/docs/DELIVERY.md) · [CLI](https://github.com/Zeruik/Kinet/blob/v0.3.0/docs/PREDICTOR.md)

Replay the readings actually delivered to a predictor by a chosen cutoff. Use `archive bind` and `archive predict` with sealed runs, or the in-memory Python `DeliveryGate` for incremental batches. Unknown deliveries stay out of model inputs. Capture and reception clocks, the archive format and the recorder's opt-in acknowledgement policy are unchanged.

按预测器实际可见时间回放。已封口档案支持独立交付记录，Python SDK 可增量接收整批事件。交付未知时不把接收时间当作预测器可见时间。保留旧档案、采集时钟和可选落盘回执。

Windows x64 users can extract the complete Windows ZIP and open Kinet-Desktop.exe. With CPython 3.11+ run `python3 -I -S -B kinet-0.3.0.pyz desktop`. Use the included installer with the portable ZIP, or lifecycle.py for side-by-side activation and rollback. Keep older releases and data until verified. Check the unsigned downloads against these SHA-256 digests. The standalone demo ZIP uses the MIT License. Third-party terms are preserved.

Windows 独立版完整解压后运行 Kinet-Desktop.exe。便携版需要 CPython 3.11 以上。使用本版 lifecycle.py 并存安装及回退。保留旧版和数据，先核对未签名文件摘要。增量截点不跨重启保存。未验证硬实时、物理断电、攻击者隔离或真实传感器性能。

```text
d092326d9f4f8a9f4534afa301b01b039c12ea152d31dc48ee170355b051cf21  install.py
06ef6b5b89070385b912ca14a10d93053e184d07a56e155adc233957fdc85a69  kinet-0.3.0-demo.zip
5aac05b894219f40e61a81252943bf8cc5ae16ec6e07b2e211ec18ba7ffcd88e  kinet-0.3.0-portable.zip
8e7767efc66fbc796fcaed6479c5e475db683564cd0fc7f3a6a07b8d321a6847  kinet-0.3.0-windows-x64.zip
12c4a77b902e07118a93e6d0208180a94559372c7fc6aa826468a45bb7fde106  kinet-0.3.0.cdx.json
f98217700c655666668a57874b5f6b22ac5ed2ab51f57bb1a9167aa2def51e72  kinet-0.3.0.pyz
ef7d91ce30337d73d7ae0bcaa32074f01b57c51c8093021ef966aff545034052  lifecycle.py
```

© 2026 TechABJ · zeruik@qq.com
