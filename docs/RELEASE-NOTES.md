# Kinet 0.4.0 · Local delivery inbox / 本地交付收件箱

[English](https://github.com/Zeruik/Kinet/blob/v0.4.0/README.md) · [简体中文](https://github.com/Zeruik/Kinet/blob/v0.4.0/README.zh-CN.md) · [SDK & CLI](https://github.com/Zeruik/Kinet/blob/v0.4.0/docs/INBOX.md) · [Streaming](https://github.com/Zeruik/Kinet/blob/v0.4.0/docs/INBOX-STREAM.md)

Save a complete request, commit one bounded batch at a time and check for missing replies with `inbox reconcile`. Keep independent receipts. A conflict stops automatic retry. Unknown deliveries stay out of predictor inputs. 0.3.0 can still read the archive format. Use this version's lifecycle.py to switch versions and retain the separate inbox for 0.4.0.

按批次存储本地交付记录。回执丢失时可先核对原请求，冲突时停止重试。未知交付不进入预测输入。旧档案格式保持不变。回退到 0.3.0 时请保留独立收件箱，旧版没有此接口。

Extract the full Windows x64 ZIP or use CPython 3.11+ with SQLite and the portable package. Kinet launchers and packages are unsigned. Check SHA-256 below. Demo data uses MIT. Existing third-party licenses remain in force. Synthetic tests cover local transactions only. No guarantee of distributed exactly-once effects, physical power-loss durability, hard real time or universal performance gains.

Windows x64 完整解压后运行 Kinet.exe 或 Kinet-Desktop.exe。便携包需要含 SQLite 的 CPython 3.11 以上。请核对未签名下载的摘要。合成验证仅覆盖本地事务，不承诺物理掉电、分布式恰好一次、硬实时或全平台加速。

```text
b8d4e001e76722ddfef81027e7e3a4d9b51fc8fdb6e525c56a3fc0b00a5996ed  install.py
a19d8267e2b6c4add7687fc7e7060f249e9fe590ffed1f0983f2885d1b83d2df  kinet-0.4.0-demo.zip
b4ec7b18806b7007486983331e0fb77926687433895a3097898d9d211af32521  kinet-0.4.0-portable.zip
4a8df21e2d06cd558c86f40d2ff1ccb0488e4979953e1467980db5e7ec00da3a  kinet-0.4.0-windows-x64.zip
07993de9b393a511956f3c7b049bbe56918acf92549e073215a63769f54fb64a  kinet-0.4.0.cdx.json
a184aee23295af542541ec2988645b9e0e0c67615c7ae88be884eed87753b7d2  kinet-0.4.0.pyz
4d46940ff5f2d80065581b1a86cb184a402a287bc1b784bcb7b6a7fad22def0f  lifecycle.py
```

© 2026 TechABJ · zeruik@qq.com
