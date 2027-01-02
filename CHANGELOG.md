# Kinet · Change history / 版本历史

## 0.12.1 · Read-only history preview / 只读历史预览候选

[Check recordings and replay capture history](docs/HISTORY-PREFLIGHT.md) without allocating the alignment grid. Validate the trusted file hash and discard interrupted output. Old readers reject these flags. Install in a new slot. [Rollback](docs/RUNTIME.md) leaves original data in place. No signature or release is claimed by this source candidate.
[预检旧记录与历史回放](docs/HISTORY-PREFLIGHT.md)无需创建对齐网格。须核对文件摘要，输出中断时丢弃全部结果。旧版拒绝新参数。使用独立目录安装，[回退](docs/RUNTIME.md)保留原数据。候选未签名，未替代 0.11 稳定版或 0.12.0 预览版。


## 0.5.0

[SenML JSON](docs/SENML.md) adds bounded numeric exchange for Cel, %RH and m/s2. Keep decimal nanoseconds and require separate delivery evidence for predictor outputs. Includes a Kinet/1 IMU projection and an independent Node test.
新增温湿度与惯性测量交换。按独立交付证据筛选预测输入，拒绝来源错误与摘要替换。保留旧档案和已有收件箱格式。

## 0.4.0

[Local delivery inbox](docs/INBOX.md) with verified retries, incremental commits, cancellation and lost-reply checks. Keep the archive format, SQLite inbox schema and recorder defaults.
新增本地收件箱、逐批确认、取消和回执核对。旧版档案与采集确认策略保持不变。

## 0.3.0

[Incremental delivery, queue binding and cancellable causal replay](docs/DELIVERY.md). Keep the 0.2.3 data producer compatible. The archive and receipt formats stay unchanged.

新增预测器增量交付、独立队列绑定与可取消的因果回放。保留旧档案、回执格式和 0.2.3 数据集兼容性。

## 0.2.3 · 2026-12-28

[Optional stream receipts and reconciliation](docs/CHECKPOINTS.md). Preserve verified loss reports on repeated recovery. Maintain the archive format and historical dataset producers.

可选采集回执支持同一前缀重试和离线核对。修复重复恢复丢失首次截断证据的问题。新版离线管理器固定两个 0.2.2 旧包摘要。

## 0.2.2 · 2026-12-28

[Review timing and export](docs/QUALITY.md) for synthetic recordings. Check actual group assignment, visibility and missing ticks. Verify the three files independently. The offline manager pins both historical 0.2.1 ZIPs.

合成数据时间质量报告采用已验证的训练划分，支持标注区间、恒温时序探针和独立因果样例导出。保留旧版生产者和离线回滚支持。

## 0.2.1 · 2026-12-28

[Storage diagnostics and verified copies](docs/COPY.md), optional fixed offline
blocks and per-thread JSON codec reuse. Offline installation pins the historical
0.2.0 ZIPs. No archive schema change. No automatic data relocation.

新增双语存储诊断与合成档案副本校验，支持离线固定分块。保留旧档案读取、
旧版演示复算与回退。WSL 挂载卷可能出现较高延迟。

## 0.2.0 · 2026-12-28

Indexed archives, causal clock estimates, an interactive timing trial, append-only label journals, subject grouping, and an offline version manager. [Guide](docs/RUNTIME.md). The 0.1.0 demo remains verifiable.

新增多批次档案与恢复、时钟不确定度、可审计标注、主体分组、离线并存升级与回退。保留旧版复算能力。

## 0.1.0 · 2026-12-27

The first end-to-end software release includes timestamped CSV and JSON captures, explicit clock domains, arrival-aware 20 Hz alignment, timed replay, a bilingual browser workbench, interval labels, trajectory-level train/test splits, a velocity baseline and a portable affine model. Offline commands generate and verify a complete synthetic experiment. The independent figure-eight example and demonstration archive carry MIT terms.

首版用合成数据连接采样、录制、回放、时间检查、标注、离线学习、评估和软件部署。提供 Windows x64 独立 ZIP、便携 Python 应用、可选目录安装脚本、双语使用手册和校验清单。浏览器关闭前请导出标注。程序未签名，未接入实体设备。原生系统安装与长期运行能力见后续路线。

[Validation and retained issues](docs/VALIDATION.md) · [Release details](docs/RELEASE-NOTES.md) · [Roadmap](docs/MASTER-PLAN.md)
