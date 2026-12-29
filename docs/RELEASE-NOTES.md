# Kinet 0.10.0 · Research exchange SDK / 研究交换 SDK

[SDK instructions / 双语指南](https://github.com/Zeruik/Kinet/blob/v0.10.0/docs/SDK.md) · [Contract / 交换契约](https://github.com/Zeruik/Kinet/blob/v0.10.0/docs/EXCHANGE.md) · [Installation / 安装](https://github.com/Zeruik/Kinet/blob/v0.10.0/docs/GUIDE.md)

Extract kinet-0.10.0-sdk.zip into a fresh folder named sdk. Run from its parent with CPython 3.11+ including SQLite. Recipients may instead verify the two files using Node.js 22+ and a separately trusted manifest digest.

    python -I -S -B sdk/exchange.pyz sample walk walk
    python -I -S -B sdk/exchange.pyz verify walk eee159eac737854f75022dd5c7a7450d5ab0062adc9e4cf237fa49b1d5173b3d
    node sdk/exchange.mjs walk eee159eac737854f75022dd5c7a7450d5ab0062adc9e4cf237fa49b1d5173b3d

The producer replays catalog-pinned originals. The recipient checks manifest.json and decisions.csv without the database. Only world_xy acceleration and visual coordinates are supported. Neither hashes nor matching rows prove source authenticity, identity, consent or accuracy. Keep the original catalogs, receipts and archives.

将独立 SDK 解压到 sdk 新目录，在上一级执行命令。每条决策保留分组、时钟域、策略与来源摘要。配对时使用采集误差区间以及实际交付和证据确认的最晚时刻。未知或迟到不得填补。接收方核对两份文件和独立摘要，不能替代原档审计。

Synthetic matched windows / 合成配对窗口

- Walk 9/12. Three missing, unknown or late vision confirmations.
- Cart 2/6. Four held out by uncertainty, skew, missing proof or policy.
- Expired 0/6. A valid empty feature set. Changing synthetic phase does not establish a performance gain.

Preserve the previous package for rollback. Existing 0.9.0 data is never migrated automatically. Unsigned, verify hashes below. No native ARM desktop, physical device, MotriLoom manifest import or training validation.

请保留旧包用于回退。原档不自动迁移。发行物未签名，请核对摘要。未验证原生 ARM 桌面、实体设备、MotriLoom 原生清单导入或训练。

```
f07752ecd1b9ad29a1a777f076f62fefb4624080270d9d26700329de72e107f2  install.py
6b17575515f486eec6ef15a9912399d6dee74ad5d9841090ff81388d494d1bce  kinet-0.10.0-demo.zip
a05af2815a2c8100898bc680432bb4b13bfb5df2c876de43be3777cca98fea1c  kinet-0.10.0-portable.zip
b695dd836c9fbb92247115880c082a260ce516a9dbfa30c8abb7c69f6ec8b1aa  kinet-0.10.0-sdk.zip
d012928bb59dfe62fb2f38e32eeb9ee991c64400c02ebe05c7e6ee4d5ce42ea5  kinet-0.10.0-windows-x64.zip
1022a8d3336a41288f80f4f61d458a30598d38f33286b159596f53d8af1ff2fe  kinet-0.10.0.cdx.json
2720a263a4bdc3e1aa53d4ed7b1abc74c9729ca5ceec801ccc2fde2b8c674fe4  kinet-0.10.0.pyz
f2428a49f8637db9ada79f9406080901534c106eb0037711b5f6a3c678704207  lifecycle.py
```
