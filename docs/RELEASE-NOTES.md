# Kinet 0.8.0 · Offline replay SDK / 离线回放 SDK

[SDK quick start / 双语上手指南](https://github.com/Zeruik/Kinet/blob/v0.8.0/docs/SDK.md) · [Desktop installation / 桌面安装](https://github.com/Zeruik/Kinet/blob/v0.8.0/docs/GUIDE.md)

Download kinet-0.8.0-sdk.zip for the Python and Node.js consumer. Extract it into a new folder. With Python 3.11+ including SQLite and Node.js 22+ on PATH, run the following from that folder.

    python -I -S -B sdk_demo.py ../trial-results --through 3
    python -I -S -B sdk_demo.py ../trial-results --resume

Four pinned 0.7.0 synthetic decisions demonstrate a gap and restart. The local consumer checks ordering and evidence, then saves the selected IMU and vision observations, output digest and cursor together. Recheck against independent producer pins after an uncertain reply. A validation receipt alone does not confirm application persistence.

独立 SDK 包含四个合成窗口。首次运行到空窗，第二次重启后复核前面三份结果并继续保存。可信来源、决策时刻和时钟区间必须匹配。未知交付不进入窗口。请将结果保存在程序目录之外，保留旧包、原档和独立摘要。桌面版与 SDK 分开下载，桌面程序无需 Node.js。

Unsigned. Verify hashes below. Only local process interruptions and synthetic data were exercised. No distributed exactly-once, physical power-loss, ARM GUI or real-device claim. 所有附件未签名，校验值见下。仅验证本地进程中断，不保证物理断电或外部业务操作。

## SHA-256

```text
48c0b02795ea790de2e3b480df13c38b7de9f3b81c3e1534440c529154fde550  install.py
f84e20f99724aee22389360d0b1e6b7919aad68ae5c554825ba83fb8a3e57cb8  kinet-0.8.0-demo.zip
c0d8a79e7b70740a2b5aa70b2fb4104059437bcd079567782b3273c60707bc1b  kinet-0.8.0-portable.zip
ea6690be9346eb5d5269a21d25f79516cc719ef0948aa85296f3ed818a852dd0  kinet-0.8.0-sdk.zip
3d2418c2050f7b5b6039fd95cae0a8c62ed636804b8ffa76a70cdc1769921b51  kinet-0.8.0-windows-x64.zip
08c1f6a67c134b4a2822a2e338911a66d4523d65bcbb6110e1741cf93b621ec9  kinet-0.8.0.cdx.json
43703efc67dcae50fb9a82411450f404a94b910cd47a2eb372961c6ababae7a6  kinet-0.8.0.pyz
3d4d6b888ea4203fdabf3d568433760408282460e191ab894e716ae54321a96a  lifecycle.py
```
