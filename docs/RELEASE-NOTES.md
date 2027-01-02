## 0.12.1 · Read-only history preview / 只读历史预览候选

[Check recordings and replay capture history](HISTORY-PREFLIGHT.md) without allocating the alignment grid. Validate the trusted file hash and discard interrupted output. Old readers reject these flags. Install in a new slot. [Rollback](RUNTIME.md) leaves original data in place. No signature or release is claimed by this source candidate.
[预检旧记录与历史回放](HISTORY-PREFLIGHT.md)无需创建对齐网格。须核对文件摘要，输出中断时丢弃全部结果。旧版拒绝新参数。使用独立目录安装，[回退](RUNTIME.md)保留原数据。候选未签名，未替代 0.11 稳定版或 0.12.0 预览版。

# Kinet 0.11.0 · Offline climate observations / 离线温湿度观测

[Walkthrough / 双语操作](https://github.com/Zeruik/Kinet/blob/v0.11.0/docs/OBSERVATIONS.md) · [Upgrade / 升级回退](https://github.com/Zeruik/Kinet/blob/v0.11.0/docs/RUNTIME.md) · [Research SDK / 研究交换](https://github.com/Zeruik/Kinet/blob/v0.11.0/docs/SDK.md)

Generate a fresh synthetic workspace with CPython 3.11+ or the extracted Windows x64 application. Run one command from a writable directory. Open desk/review.html and select desk/observations.csv. Review uncertain timestamps and late confirmations. Download the mapping, report and features separately. Reopen with the original CSV and quality.json to recompute before restoring.

在可写目录中任选一条命令，创建新的合成样例目录。打开 desk/review.html，选择 desk/observations.csv。核对采集区间与迟到确认，分别下载映射、质量报告和特征。恢复时用原 CSV 与 quality.json 重新计算，错配时保留原显示。

    python3 -I -S -B -X utf8 kinet-0.11.0.pyz observations studio desk
    .\Kinet.exe observations studio desk

The synthetic example retains all 24 planned windows across three groups. East matches 6/8, West 3/8 and Spare 0/8. A changed offset and tolerance produce 7/8 in East. This demonstrates sensitivity to assumptions. Only eligible feature rows belong in causal analysis. Retrospective reports include information from later in the file.

合成样例三组共 24 个计划窗口。初始配对为 6/8、3/8、0/8。修改偏移与容差后第一组变为 7/8，仅演示参数影响。质量报告含事后信息，因果分析只能使用经确认且满足阈值的特征。摘要不能证明数据来源或授权。

The 0.10 research exchange remains limited to world_xy acceleration and visual coordinates. Neither the climate CSV nor its report is a research exchange manifest. Preserve old archives and keep projects outside the program directory. Packages are unsigned. Check the hashes and CycloneDX inventory. Hosted x64 Chromium was exercised. Local Edge exited even on a blank page, cause unknown. ARM64 graphics, physical sensors and external training are unverified.

旧研究交换仍限于 world_xy 平面加速度和视觉坐标。请勿把温湿度文件当作研究交换清单。请保留旧版本和原件，数据另存。包未签名，请核对摘要和 SBOM。图形交互限托管 x64 Chromium。本地 Edge 空白页也退出，原因未明。未验证 ARM64 图形、实体设备或外部训练。

## SHA-256

```
09c8137d842a39936918ebb4bed375640fa05ebf488c0d41fe450ba637ee5e58  install.py
77ef577ffc8940582ccc6e8af6c0c38c72de396e9e34828013db16678808ec34  kinet-0.11.0-demo.zip
c63a893b5849ab4a441f09341b61a78115aa4b79e32c64a86e1a1929cff0f614  kinet-0.11.0-portable.zip
4d6776fcb08369efc5e54ef42dc30be31c2d957b1150968b4c94a17db4bdd65e  kinet-0.11.0-sdk.zip
bcd0f91a4e99fd14cc154e74fdc332d3745b4281ad06771706c60a5603423745  kinet-0.11.0-windows-x64.zip
479984a8501c1ea86e2e54c2b2a737be72e1005616773b2c5fbdd9e5a01d6899  kinet-0.11.0.cdx.json
d4c1e6bff777c1b81e287cf6df8e22246245445c8146165b16b845ac5a275d2b  kinet-0.11.0.pyz
a178d31a9332c0106c54dce4057792097bfa8553c409f4909530d3c88278593a  lifecycle.py
```
