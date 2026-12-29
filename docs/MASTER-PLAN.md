# Kinet 0.2.0 · 施工书 / Build plan

[0.2.0 additions / 本版新增](RUNTIME.md) · Earlier 0.1.0 evidence is retained below. / 历史结果按原版本保留。

TechABJ（个人） · zeruik@qq.com · 可离线运行的多模态机器人数据与学习工作台。范围为合成轨迹、桌面与软件仿真。首版验收没有设备、摄像头、车辆、串口、执行器和实机结论。D1–D7 是依赖顺序，完成度以 STATUS 与证据为准。

|编号与依赖|实现及交付|真实验收与证据|风险与备用方案|
|---|---|---|---|
|K01 / D1|定义统一记录、时间域、质量、缺失语义、因果对齐、分段与重放规范，固定 SI 单位及坐标系|验证不规则采样、乱序、重复、跳变、丢包、漂移、保质期限和序号边界|时钟无法标定时隔离或拒绝，绝不猜时间或跨重置插值|
|K02 / D2 依赖 K01|自研可重复四流仿真源、CSV/JSON 输入、规范记录、验证和定时回放|CLI 真实读写两种文件，再加载并比较事件与回放顺序，坏输入不破坏旧工作|大文件限制、原子写入、失败保留上次有效结果，先提供有界内存版|
|K03 / D3 依赖 K02|本地浏览器桌面客户端、波形与轨迹、视觉、逐帧/变速、筛选、检索、区间标注、另存和恢复|实际启动，模拟点击与键盘，检查导入失败与取消、标注恢复、窄屏与离线网络，保存脱敏实图|仅回环，严格同源与会话权限。无浏览器时保留 CLI 入口|
|K04 / D4 依赖 K02|可追溯数据集、按完整序列划分、时序特征、最小二乘基线对照、评估报告|训练集拟合，独立测试序列比较朴素预测，篡改和未来泄漏回归测试，复跑比较指标|拒绝重叠/缺失/不足窗口，指标不支持外推至现实|
|K05 / D5 依赖 K04|带版本和输入约束的模型导出、插件协议、转换草案、纯软件离线推理|独立解析转换包并和源模型计算比对，拒绝损坏、形状、非有限值和不支持的目标|保持软件后端，RK3588/K230/ESP32 另需独立实际验证|
|K06 / D6 依赖 K03–05|Windows 和独立 Linux 用户流程、故障恢复、性能测量及资源边界|运行打包 CLI、真正浏览器操作、验证下载，公布样本、方法、吞吐、时延及峰值内存和局限|无图形会话时单列图形待验，测量区分计算开销与真实等待|
|K07 / D7 依赖 K06|版本一致的独立包与项目内安装、双语手册、可复现样例、品牌矢量和图标，隐私与依赖审查，GitHub 独立仓库|从空的安装目录回放、训练、部署，核对 SHA256、SBOM、NOTICE、版本、Git 身份与全历史，确认远端和下载包|未授权/重名则停止该发布操作并保留本地可发布物，不覆盖既有项目|

## 集成与恢复

- 本项目根目录内开发，忽略所有本机元数据、未经审核的输入、日志和临时产物。每次接续先读任务、约定、施工书、状态、决策与 git status，核实实际文件后续做。提交时以明确选取的公开文件为准。
- 原始记录到对齐帧，再到数据集、模型、部署与桌面客户端。每个接口用小型可复现实例和反例约束。并行模块由主实现者汇总测试、审查公开内容和版本。
- 先跑一条完整路径，再测故障和边界。回归需覆盖开发树、构建物、安装位置与发布物的差异。将可复用脚本和公开证据与机器相关原始记录分离。
- 后续应增加长录制索引、流式导入、大样本评测、真实时间源及只读设备插件。任何硬件阶段需另行授权、安全评审和可审计台架验证。

## 0.1.0 之后的实施顺序 / Next milestones

长期定位为从异步事件到可重复学习与部署的独立运行时。以下按依赖推进，0.1.0 验收和发布优先。真实数据输入及硬件效果另需数据许可、授权和独立验收。

|编号与依赖|目标与实现|验收、风险和降级|
|---|---|---|
|K08 ← K07|只追加事件档案。对设备、源时钟、坐标、单位和质量建立版本化来源记录。分块压缩、按序列及时间索引、事件去重、区间检索、只读打开和断点恢复|对等重放逐条比较，模拟截断/索引损坏/重复和冲突写入。保存可核实前缀，拒绝静默修复与覆盖。测压缩率、查询、内存、恢复完整性|
|K09 ← K08|按设备和时钟域分段，显式重置边界。用已到达的同步锚点估计偏移、漂移、不确定度、置信状态。迟到及乱序按可用时间回放|用合成真值、漂移扫描、跳变、单锚点、掉帧及离群值测对齐误差分位数和不可判定比例。禁止借未来纠正历史，缺锚点时明示未知|
|K10 ← K08|标注追加审计、版本冲突检测、撤销和重做、实体来源与数据集血缘，按完整主体或独立轨迹划分|篡改链、交叉主体和未来信号负例，快照再现评分，恢复所有已确认标注，不保留隐私身份|
|K11 ← K09、K10|统一回放、时间轴查询和数据集管线。训练和离线推理运行记录，输入与特征契约，跨平台回归、基线和误差、吞吐、内存、延时与恢复报告|独立脚本核算时间和输出，公开有许可数据及复现样例，明确统计口径与未测项。性能退化可退回未压缩导出|
|K12 ← K11|公开版本化消息接口和 SDK，提供标准 ROS 消息的离线数据映射，协议层与 Rove 交换。保留独立运行。RK3588、K230、ESP32 分别设计只读输入插件和受限软件推理目标|在无 ROS 环境和合成消息上验证往返、单位和帧约束。没有单独授权不得访问任何设备。仅在实际支持相应工具链、台架和真机验收后更新兼容性声明。|

## 长期工程节奏 / Continuous engineering

每轮从真实使用与历史问题挑选一个可重复的场景，先保存基线，提出量化目标，做小实验，按准确性和代价取舍，再实现、回归、独立复核。记录失败、回退和仍未测量的范围。放行后继续处理下一项，不因版本更新删除问题历史。

|优先级及路线|场景|进入下一阶段前的放行条件|
|---|---|---|
|P0 · 0.1.0|先完成现有纵向切片。验证合成、终端、真实交互、跨主机复算、隐私及安装|Windows 和独立 Linux 能复算同一产物，拒绝不合法输入，保留可复验安装及交互证据，完整审核源代码、归属、SBOM 和包。待验平台和硬件单列|
|P0 · 0.2.x|K08/K09 的流式事件档案、可解释同步误差及因果检索，K10 的标注审计。以受控故障和长轨迹驱动优化|原始消息、时间与质量无损，已确认前缀恢复完整，内存峰值受块大小约束。按基线报告 p95、吞吐和压缩代价。失败时保留 0.1.0 交换路径|
|P1 · 0.2.x|安装生命周期与稳定升级。用户可选非系统盘或用户目录，程序、工程、配置和缓存分离。平台分别适配。保留便携方案|验证首次安装、同机多版、长路径/空格/中文、无管理员、断网、取消、中止、重启、迁移、旧数据保留、升级回滚、卸载。仅按清单删除自身安装物，数据默认保留。快捷方式、自启、协议、关联、环境变量均需明确选择且默认关闭|
|P1 · 0.3.x|K11/K12 的训练重放、SDK 与公开接口，桌面细节、时序降采样和低端体验。量测首屏、交互时间、CPU、内存和可测能耗|数据和显示分层，缺口与极值可核查，不影响原始值。GPU、显存、功耗与平台兼容性以可得仪器为限。按硬件和许可审查各可选后端，支持 CPU 回退|
|P2 · 后续|原生 Windows 与 Linux 发行、注册选项、只读边缘插件和设备端轻量推理|按架构、发行版、图形后端、驱动及真实硬件逐项验收。未经单独授权不连接设备、不改办公主机的全局配置、不请求私钥|

维护 [历史与实测记录](VALIDATION.md)，补充平台、流式数据和图形研究。每版对照首装、失败、取消、恢复、无外网、重启、卸载的记录。签名、更新源、可选硬件与用户数据均设单独安全边界。

K08 后续放行要求固定布局对照、跨批次冷热查询、等量输入、独立计时与内存测量、旧版读取和损坏恢复。虚拟 X11、原生桌面、ARM64 CPU 和设备插件分开验收。

## 合成数据交接 / Synthetic handoff

[质量报告](QUALITY.md)沿用当前时钟校正与训练划分。下一门槛是双方公开契约与独立消费端验证。保持离线，不共享工作目录。

## K09 · 持续采集恢复

[停流前确认](CHECKPOINTS.md)覆盖静默、分段重置、乱序、截断与重复恢复。后续需要独立存储卷、长时采集和受控断电环境。

K09 adoption · [生产端接入与恢复核对](CHECKPOINTS.md)。后续按实际采集频率评估长期尾延迟、目录持久性与独立卷。

## K10 · 批量确认与资源

[固定负载及独立复核](SOAK.md)完成。保留 K09 顺序和接口。独立卷、随机写入中断、小时级持续负载及物理断电分开验收。

K11 · [可见时间回放](VISIBLE.md)完成单序列读回与取消。下一步需验证独立预测队列产生的可见时间，不能自动以接收时间代替未知值。

K12 · [预测器交付记录](PREDICTOR.md)完成离线绑定与可取消回放。实时队列、跨批次持久化游标与物理隔离另行设计。

K13 · [增量交付](DELIVERY.md)验收事件时间边界、缺测、重试和进程间传输。持久化消费者事务及系统级隔离独立验收。

K14 · [本地交付收件箱](INBOX.md)支持完整批次事务、回执复查和重启重试。后续需评估增量验证成本及跨进程消费端事务。

K15 · [流式批次](INBOX-STREAM.md)已验证可取消提交与争用失败。下一步需在独立存储上量化历史读取成本。

K16 · [回执核对](INBOX.md)依赖 K14/K15。先查后写，按原请求恢复。验收涵盖取消、回执丢失、后续冲突、旧版回退与跨平台读回。回退时保留独立收件箱。

K17 · [SenML JSON](SENML.md) 独立读取温度及惯性数据，绑定可见时间，按截点生成兼容 Kinet/1 的快照。先验证数值和跨平台旧读，连续无限流另行设计。

K18 · [SenML 可见窗口](SENML.md) 单独核对交付摘要。独立 Node 标准库实现双向验证，限定数值子集，未作第三方客户端认证。

K19 · [SenML 集成](SENML.md) 支持 %RH、独立固定摘要和 0.4.0 旧读取器。放行前核对跨平台程序、安装回滚、归档和附件。

K20 · [双表交接](HANDOFF.md) 在固定 0.5.0 读取器上复现接收早于特征完成、队列延迟、断流过期、乱序和重置。对照逐行扫描与独立模拟交付记录。双表时钟关系未知时仅允许离线预览。

K21 · [跨时钟预测窗口](CLOCK-WINDOW.md) 分开校准采集和预测端，依据完整区间决定可用性。用独立有理数求交对照、旧工程迁移、取消与回滚验收。外部时钟重置必须显式分段。

K22 · 统一四平台源码、便携包和参考窗口摘要。独立验收 x64 桌面、升级回退与匿名回下载。

K23 · [跨批次可见窗口](CLOCK-PREFIX.md) 对照增量回执与完整历史窗口，验证截断重试、空批次、多个时钟、迟到证据和旧版双向续读。

K24 · [跨段检查点](CLOCK-ROLL.md) 源时钟、交付和证据独立核验，测试空段恢复与有界索引。

K25 · [持续非空尾段与索引恢复](CLOCK-RECOVERY.md) 要求完整原始段链可重建，快捷路径只核对最后一段。

K26 · Integrate prefix, rolling checkpoints and full archive inspection. Gate release on matching installed CLI restores, old data retention, four full suites and verified assets.

K27 · Exercise a standalone Node reader of pinned public 0.7.0 windows across hosted targets.

K28 · Bind successive decisions to independently retained checkpoint pins and the last committed consumer receipt. Require gap, retry, divergence, restart and future-change controls.

K29 · Persist local application output with the cursor. Exercise competing retries, process termination and independent re-evaluation before any release.

K30 · Integrate independent readers, receipts and local result commits into a deterministic SDK ZIP. Gate on installed runs from an empty directory, hosted full suites and previous-version retention.

K31 · Match one confirmed visual observation to an already delivered IMU observation with explicit error bounds. Compare original evidence replay and independent JS consumption.

K32 · Bind offline decisions to thresholds and evidence. Next integrate the SDK distribution and test clean installation before considering a release.

K33 · Ship explicit pairing profiles, failure counts and independent verification in the extracted SDK. Require full platform regression and retained old demo data.

K34 · Transfer research decisions with subject-level grouping, a fixed denominator and independent, read-only CSV verification.

K35 · [Detached two-file exchange](EXCHANGE.md) for independent evaluation without a source database. Keep full-source audit available separately.

K36 · Integrate exchange production and detached verification into the SDK. Require a fresh receiver folder for each language and preserve the zero-match example.

K37 · Trial an offline two-rate climate profile with explicit clock bounds, separate features and bilingual inspection. See [instructions](OBSERVATIONS.md).

K38 · Validate the offline editable climate tool and detached receiver before considering package integration. Retain original inputs and the previous directory.

K39 · Integrate observation review into portable and Windows x64 candidate slots. Require actual 0.10 rollback, independent download verification and recovery after closing the page.

K40 · Publish the offline observation workflow with consistent packages, bilingual website and independent recovery checks. Preserve the 0.10 exchange and evidence.

K41 · Develop a [read-only tabletop source timeline](DESK.md). Keep exact rows, receipts and hidden future context separate from the per-decision feature projection.

K42 · Review [Desk clock intervals](DESK-CLOCK.md) by source and epoch. Bind explicit sensitivity changes to saved evidence and verify raw inputs separately.

K43 · [Review offline reset hints](DESK-RESET.md) against fixed offsets and operator marks with an immutable prefix.

K44 · [Stress offline clock review](DESK-STRESS.md) against repeated disorder, silent resets, missing probes, gaps and drift.

K45 · [Manual clock review](DESK-ASSISTANT.md) with optional frozen hints, independent fixtures, explicit reasons and a standalone source preview.

K46 · [Desk workbench](DESK-WORKBENCH.md) integrates bounded raw import, manual domain review, locked branches, replay, features and retrospective exports.

K47 · [Installed Desk candidate](DESK-SYSTEM.md) using the verified 0.11 slot, cancellation, activation, branch replay and rollback.

K48 · [Rove Preview 1 history](ROVE-HISTORY.md) as a separate, bounded historical format with independent verification.

K49 · [Rove delivery](ROVE-DELIVERY.md) · Review pinned, closed, single-reader RDJ1 evidence. Require independently mapped predictor readiness before any future causal integration.

K50 · [Clock evidence](CLOCK-EVIDENCE.md) · Independent offline receipt-to-decision mapping for synthetic rooms. Retain zero causal output for both historical profiles.

K51 · [Evidence book](EVIDENCE-BOOK.md) · Append-only evidence changes, verified previous cuts and independently reproducible synthetic windows. Native chooser and ARM GUI pending.

K52 · [Indoor workbench](INDOOR-CHECKS.md) · Integrate K48–51 as an offline workbench. Keep the portable candidate separate until broader distribution review.

K53 · [Indoor K52-rc1](INDOOR-START.md) · Verify the unchanged portable Indoor ZIP against one source revision on independent hosted runners and check anonymous downloads. Keep the stable application separate.

K54 · [Tabletop dataset](DESK-DATASET.md) · K53 completed as an independent prerelease. Next data-only scope uses existing Desk locks, grouped causal cuts and separately retained retrospective evidence.

K55 · [Tabletop recipient](TABLETOP-RECEIVER.md) · Standalone data-only recipient for pinned tabletop revisions. Review integration only after wider independent acceptance.

K56 · [Tabletop source candidate](TABLETOP-PACKAGE.md) · Combine the K54 sender and K55 receiver into a reproducible offline source package. Independent channel only.

K57 · [Environmental observation pages](ENVIRONMENT-PAGES.md) · K57 bounded, append-only synthetic observation pages. Separate from the research-cut receiver. Next investigate slow filesystems and safe progress without a full prefix scan.

K58 · [Observation reader](ENVIRONMENT-READER.md) · Scoped archive reads with a separately pinned rebuildable checkpoint, measured against full verification.

K59 · [Verified selection handoff](ENVIRONMENT-RESULT.md) · Reopen a read-only synthetic observation selection against independent pins and original records.

K60 · [Environment studio](ENVIRONMENT-STUDIO.md) · Single offline portable app for K57–59. Independent Ubuntu remains a release prerequisite.
