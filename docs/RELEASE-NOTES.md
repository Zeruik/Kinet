# Kinet 0.2.3 · Stream receipts and recovery verification

[English](https://github.com/Zeruik/Kinet/blob/v0.2.3/README.md) · [简体中文](https://github.com/Zeruik/Kinet/blob/v0.2.3/README.zh-CN.md) · [Checkpoint guide / 采集回执指南](https://github.com/Zeruik/Kinet/blob/v0.2.3/docs/CHECKPOINTS.md)

Use archive ingest --receipts for opt-in checkpoints and archive verify-receipt to reconcile after stopping. Repeated recovery now preserves verified loss reports. The on-disk format is unchanged. Old readers remain usable. A receipt confirms a synchronized prefix. It cannot certify physical power loss or deduplicate a separate producer session.

新增可选落盘回执和断线核对，修复重复恢复时丢失截断原因的问题。旧版仍可读档。停流前需主动确认，跨连接去重由发送端负责。使用 0.2.3 的 lifecycle.py 并存安装和回退，不自动迁移原档。

Windows x64 users can extract the entire Windows ZIP and open Kinet-Desktop.exe. With CPython 3.11+ run `python3 -I -S -B kinet-0.2.3.pyz desktop`. Use install.py with the portable ZIP and SHA256SUMS or lifecycle.py for side-by-side versions. The demo ZIP is MIT licensed. Check these unsigned downloads before running.

Windows 独立版请完整解压，打开 Kinet-Desktop.exe。便携版需 Python 3.11 以上。运行前请核对未签名发布物的 SHA-256。仅独立样例和演示数据包采用 MIT，第三方许可保持原样。

Linux portable checks cover WSL and hosted Ubuntu including ARM64 CLI.
Native Linux desktops, physical power loss, cross-volume copies and real sensors
remain unverified. 实际跨盘、断电和实体设备尚未验证。

```text
a4b804dbe9d9757c46049568e2d88ebb91b5ccf0c39264cb9de8399da3f2e795  install.py
919f25a827886b2fae117613108bb48c36920f51f0ddcf4e956f9a88c36d5fc6  kinet-0.2.3-demo.zip
002176adfd5bf059cf891a6780ac9132a8a4f6ba1ae6efa6ee28da79b883ce9e  kinet-0.2.3-portable.zip
70fa3e569ba7decc19ff5b186d3312801a760319fd235b00adf7561a78379b2f  kinet-0.2.3-windows-x64.zip
28a638833a29478ad5d83e272c74c03fdf7e55c6d9ed0f720dfcc769c7c1a7fe  kinet-0.2.3.cdx.json
77f8241b183740a6f189f6b77a235e95db5a27e968fee5a963a26acfd7bbe575  kinet-0.2.3.pyz
7a1bc992f85fed8e218245f512b13dbef38514cb866cf3c9a588dfe0f054fb5e  lifecycle.py
```

© 2026 TechABJ · zeruik@qq.com
