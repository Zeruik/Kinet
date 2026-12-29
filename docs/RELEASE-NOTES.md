# Kinet 0.9.0 · Cross-rate pairing / 跨频率配对

[SDK quick start / 双语上手指南](https://github.com/Zeruik/Kinet/blob/v0.9.0/docs/SDK.md) · [Installation / 安装](https://github.com/Zeruik/Kinet/blob/v0.9.0/docs/GUIDE.md)

Extract kinet-0.9.0-sdk.zip into an empty folder named sdk and run from its parent. Use CPython 3.11+ with SQLite and Node.js 22+. Choose one profile per fresh directory. Keep report digests outside the results. See the SDK guide for independent Node verification and custom thresholds.

    python -I -S -B sdk/pair.pyz demo wide wide-results
    python -I -S -B sdk/pair.pyz demo tight tight-results

Compare the same 24 synthetic windows. With a 35 ms age limit and zero minimum lead, reducing the capture gap limit from 20 to 2 ms reduced matched p95 upper bounds from 7.234 to 1.233 ms while usable windows fell from 21 to 5. Three windows lacked vision proof. The tighter limit rejected 16 additional windows. No device accuracy or speedup claim.

将独立 SDK 解压至 sdk 目录，从其上一级目录运行，分别在新目录生成同一批合成窗口。报告区分证据缺失、确认时间未知、迟到和策略排除。宽松策略可用 21/24，严格策略仅 5/24。请同时比较覆盖率和误差分位。配对记录绑定策略、目录前缀和检查点，独立于旧回放数据库。原档请保留，故障后换新目录复核。桌面程序无需 Node.js。

Unsigned. Local hard links required for saving pair records. No hardware, native ARM desktop, physical power loss or distributed guarantees. 未签名，按下表核验。保存配对结果需要本地硬链接。不涉及真实设备、原生 ARM 桌面或物理掉电验收。

```
1a8c700ac06cb90a92dc4085a2f0000c8bacef1b3e1b0170a5766b2401d8a1fd  install.py
236b975fe3082d70e681b99a8abef3e843eb7e6d7311a5af4c78cebdab5c8129  kinet-0.9.0-demo.zip
d11d6bcceff3c85034aabda6f64c0c2a1f8e9deaea2b1509067b4c7096d75ee1  kinet-0.9.0-portable.zip
6d4e7ac7a3819cfb452eba2b1e3f5516224219c8eba9eb798fb510fda4e2dfe0  kinet-0.9.0-sdk.zip
35e204d37e6da62184084829db45b9771ee948d333943c50b15a426db373ec8e  kinet-0.9.0-windows-x64.zip
0de86695663311a3a07c5e41275f751d353dbb5da7c369d011e57c13223e884a  kinet-0.9.0.cdx.json
eb017d12fd5e8f0f4d45f325873c9bfd613d4aa7a7408744fc7d1f989b3cbd82  kinet-0.9.0.pyz
94854ccf09a3685cc356724acfd6313195eac5cc999948d59dc9d385aab220e2  lifecycle.py
```
