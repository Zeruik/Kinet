# Kinet 0.7.0 · Recoverable clock histories / 可核验的历史窗口

Use the [bilingual recovery guide](https://github.com/Zeruik/Kinet/blob/v0.7.0/docs/CLOCK-RECOVERY.md) to join an inbox receipt with independent clock evidence, carry confirmed features across segments and rebuild a past decision from its sealed catalog. The SDK and CLI now distinguish the current cache, its predecessor and older or unrecognized files. Only the immediate predecessor qualifies for fast recovery. Run clock inspect to check every original first.

通过 clock prefix、roll、inspect、recover 读取分段合成流。保留原收件箱、证明、每个决策的清单和独立摘要。索引损坏可另建，原始记录不自动轮换。接续仅验证末段，不能代替全档核验。时间未知或可能晚于决策的特征不进入窗口。每段及活动窗口分别限制为 4096 条。

Use Windows x64 ZIP or Python 3.11+ PYZ. Keep 0.6.0 installed separately for rollback to original archives. It cannot run the new history commands. See [installation](https://github.com/Zeruik/Kinet/blob/v0.7.0/docs/GUIDE.md). Unsigned. Synthetic CLI and SDK results only. No new ARM desktop, hard real-time or power-loss guarantee.

Windows x64 独立包和 Python 便携包均未签名。请核验下表。旧版保留独立安装槽，回退只读取原格式。合成测试不能证明硬件性能、物理断电恢复或 ARM 图形桌面兼容性。

## SHA-256

```text
ab4e2331ff468e0944266351826aa3f7169473ee50e51c54217ae2c568e8788b  install.py
bc962a8afd4164c8314dc69b66748655f7c2faf99c284a851899734848cc93c7  kinet-0.7.0-demo.zip
76d7103e03f5a3ef662ceae34a821a992efebe8b7f6f5710fc7cf8f8b658c3af  kinet-0.7.0-portable.zip
8e3ece1174a6c8c6568f78599d8a3b37c72bca83e42507c35fdd6d7d496f9d69  kinet-0.7.0-windows-x64.zip
bc75034903d31a2bc573d75a60b4a74d8545d98acafb9f6ca4e4e02c14b02a3f  kinet-0.7.0.cdx.json
dd1723c4fef3ef70b2b4ac05cf5ba17f38060b744ce1bb3daaab2035564af31b  kinet-0.7.0.pyz
39095b9b3bbed1ae618cdc1a0bcf5299a768d824e27b70b539a3e51fefa2907e  lifecycle.py

```
