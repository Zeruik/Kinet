# Kinet 0.2.1 · Verified archive copies and storage diagnostics

[English](https://github.com/Zeruik/Kinet/blob/v0.2.1/README.md) · [简体中文](https://github.com/Zeruik/Kinet/blob/v0.2.1/README.zh-CN.md) · [Storage / 档案存储](https://github.com/Zeruik/Kinet/blob/v0.2.1/docs/COPY.md)

Open Archive → Archive storage to see space and volume hints. An explicit
`--copy-to` offers a verified synthetic copy. Nothing migrates automatically.
Use `archive pack --block-events 128` for repeatable offline boundaries.
The existing 0.2.0 archive reader remains compatible. Per-thread JSON codecs
retain validation. Use the new lifecycle.py to manage 0.2.0 and 0.2.1 together.

在「档案 → 档案存储」查看卷提示与可用空间。明确指定目标并确认后才复制合成档案。
支持取消、冲突保护和副本复核。使用新版 lifecycle.py 进行并存安装和回退。
旧版 0.2.0 发布包保持不变。WSL 挂载卷可能较慢，无跨平台 50 ms 保证。

Windows x64 users can extract the entire Windows ZIP and open Kinet-Desktop.exe. With CPython 3.11+ run `python3 -I -S -B kinet-0.2.1.pyz desktop`. Use install.py with the portable ZIP and SHA256SUMS or lifecycle.py for side-by-side versions. The demo ZIP is MIT licensed. Check these unsigned downloads before running.

Windows 独立版请完整解压，打开 Kinet-Desktop.exe。便携版需 Python 3.11 以上。运行前请核对未签名发布物的 SHA-256。仅独立样例和演示数据包采用 MIT，第三方许可保持原样。

Linux portable checks cover WSL and hosted Ubuntu including ARM64 CLI.
Native Linux desktops, physical power loss, cross-volume copies and real sensors
remain unverified. 实际跨盘、断电和实体设备尚未验证。

```text
cc3436523f6a5c5d809c54e8ecc2e52c552078285c3c263f30aaf6c0c2f619c6  install.py
e163b61a6215d7c47d6e24d1ae55588fd17659cb85d024ff9e26b8df16c57692  kinet-0.2.1-demo.zip
cea66b34044c6b7fd7a8a18dbef167befa45ca64cf87ee0eb51036bbad0c2749  kinet-0.2.1-portable.zip
85ace89aadae0c89830310c496eb21e2a10e5ac0bd6e23747c14bd511b862363  kinet-0.2.1-windows-x64.zip
c2703c9bc374d9ff907cbf5adf90c58c294dd292b8a50b6c52f0714fe6e78fcb  kinet-0.2.1.cdx.json
b28136319ae53d35c952467c255eb66ee58b2a468a9eb77b495ad4706ce2cb81  kinet-0.2.1.pyz
a2b2666764972d6bc6d5de5cc524d78351ce940c2d92fadac3d981e89b71adea  lifecycle.py
```

© 2026 TechABJ · zeruik@qq.com
