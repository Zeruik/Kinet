# Kinet 0.6.0 · 验收记录 / Acceptance history

**范围与归属。** TechABJ 的个人项目，公开邮箱 zeruik@qq.com。首周工作仅用合成数据。按任务约定恢复时，先核对工作根目录、任务书、本文件、施工书、决策、发布清单及 git status，再检查实际版本，避免重复安装或发布。

**已获得证据。** Windows 与独立 Ubuntu WSL 的 CPython 3.12 已跑通录制、对齐、数据集、训练、评估、转换和推理。Windows 生成的默认示例在 Linux 上重新计算通过 9 个产物。默认合成样本为 8,020 条消息、1,210 帧、训练 757 窗口、留出 187 窗口。分模块测试和开发包交叉运行已通过。便携包已在项目内试装，Edge 首轮完整用户操作成功，包含导入失败、取消、恢复、回放、标注、筛选、训练、推理和下载校验。

**0.1.0 候选版复核。** 两端各 75 项回归通过。已修复跳帧后保留旧预测、重试后残留提示、关闭会话时的状态错误等问题。Windows x64 原生启动器及 Linux 非 root 服务均完成独立 Edge 流程。演示包在两端复算通过。运行时与许可、公开资产、图文和已知问题详见[实测记录](VALIDATION.md)及[发布说明](RELEASE-NOTES.md)。原生 Linux 图形会话、硬件、macOS 和移动端仍待独立验证。

**已发布。** [0.1.0](https://github.com/Zeruik/Kinet/releases/tag/v0.1.0) 标签指向 ff49efc。双平台 CI、7 份匿名下载资产、下载后验收、官网部署均通过。[公开验证记录](VALIDATION.md)列出环境和边界。恢复时核对 Git 状态、远端提交、CI 与标签，不要重复发布。

**持续目标。** 完成 0.1.0 的真实放行后继续 K08–K12。每轮保留真实问题、基线、实验、失败和改进证据，覆盖平台差异、无 GPU 和网络受限条件、安装生命周期与数据保留。Windows 与 Linux 的原生兼容性分开记录，未实测平台、硬件、能耗和签名不得推定。本轮集中落实 K08 事件档案与有界查询、K09 时钟校准、K10 标注审计和主体隔离、按版本安装和回滚。先做受控故障、对照实验与真实界面操作，核实后再更新证据和发布。

**0.2.0 发布验收。** 归档、时钟、审计、主体分组和离线升级已接入。Windows 与非 root Linux 各 138 项通过。安装版两套 Edge 流程通过。详见 [实测](VALIDATION.md) 和 [指南](RUNTIME.md)。[双平台 CI](https://github.com/Zeruik/Kinet/actions/runs/52195095309) 通过。已核实标签、8 个公开下载文件、全新安装、三种入口的示例复算和卸载保留数据。已完成 2/8/32 批次合成对照，两块缓存跨批次退化，未采用。后续重点是分块和内存对照、归档前缀与训练运行记录联结、异步查询及原生安装界面。无实机结论。

开发分支 K08 增加离线固定分块。见[配对实测](LAYOUT.md)。未发布。[分支 CI](https://github.com/Zeruik/Kinet/actions/runs/52197352482) 三端各 141 项通过，含 Linux ARM64 便携命令行与 x64 虚拟 X11 归档交互。实际桌面和 ARM 图形待验。见[证据边界](PLATFORMS.md)。

K08 已完成[分项测量](STAGES.md)。Windows 有改善，WSL 仍超出目标。下一轮在可控负载上对照原生 Linux 存储和挂载目录，复测长尾，暂不定版。

K08 [挂载卷诊断](STORAGE.md)完成。三组各 80 次查询无结果差异。WSL 挂载文件调用长尾明显，保留现有完整校验。尚无同主机独立 Linux 持久卷对照，不发布新版本。

开发分支新增[档案存储](COPY.md)。[三端回归](VALIDATION.md)已通过。后续优先验证跨卷目标、断电残留识别、原生桌面和打包版本一致性。当前使用隔离开发构建，未定版。

0.2.1 版本收束。已验证 Windows 和 WSL 升级回退、旧数据读取、三份跨系统构建一致性，
并复核 Windows 本地 150 项测试。实际放行状态以 GitHub 标签、对应 CI 和附件为准。

## Development after 0.2.1

[时间质量与导出](QUALITY.md)已在独立安装目录验证。仅开发分支。旧发行保持冻结。外部客户端、实体设备、原生 Linux 桌面、签名及新发行整树与下载审计未验。

## 0.2.2 · 时间质量与离线交接

[候选验收](VALIDATION.md)已完成本地合成流程与回退。标签、CI 与公开附件以 [GitHub 发布记录](https://github.com/Zeruik/Kinet/releases/tag/v0.2.2) 为准。下一步是独立授权环境下的外部消费端验证。未触碰真实设备。

## K09 development

[双端实测](CHECKPOINTS.md)已核验 Windows 和 WSL 的 12 段 840 条记录及旧版读取。仍为开发分支。未进行物理断电或新发行验收。

## 0.2.3 · 采集回执

[实测](CHECKPOINTS.md)包含旧版读回、安装后开关对照和中断核对。下一步需更长时间的独立存储试验。未验证物理断电。

## K10 · 批量确认实验

[双端实测](SOAK.md)完成。12 次进程终止，回执全部匹配。吞吐收益随环境变化，延迟代价显著。不发版。下阶段待独立授权卷与长时间墙钟浸泡，另测随机中断位置。

K11 · [可见时间回放](VISIBLE.md)开发分支已验证 Windows 和 Ubuntu WSL。首版漏掉采集起点，现已修复并保留回归。未发布。

K12 · [独立预测队列](PREDICTOR.md)已验证本地双端开发包。接收时间替代可见时间会提前交付。曾因保留文件导致同目录回退被拒，改用空目录通过。待独立发行验收。

K13 · [增量交付](DELIVERY.md)完成本地双端实包验收。首轮拒绝 0.2.3 数据集，已修复并复验。发行信息以 GitHub 标签和附件为准。

K14 · [收件箱实测](INBOX.md)开发分支。Windows 与 Ubuntu WSL 提交前后退出、重试和并发复核通过。整批删除需外部固定回执才能检测。原 0.3.0 不变。

K15 · [增量收件箱](INBOX-STREAM.md)已完成 Windows / WSL 对照。旧接口曾混淆容量和只读错误。新入口逐批返回，WSL 未见稳定加速，暂不发行。

K16 · [丢失回执核对](INBOX.md) Windows 实包通过。首次构建前主机断线，恢复后确认未写入版本号或产物。本机 WSL 报虚拟盘路径不存在，未修复环境。独立平台结果以相同提交的 CI 为准。

K17 · [SenML 开发分支](SENML.md) 复现旧版拒绝、浮点丢失 1 ns 和秒误填纳秒返回空窗口。Windows 安装后十条测量往返一致。已限制绝对时间范围，未知交付不进入预测。未发版。

K18 · 原始测量摘要不变时，更换时间文件会使 24 毫秒窗口从 5 条提前到 7 条。新窗口强制核对独立固定的时间摘要。Windows 已安装包通过双向 5 条及 10 条样例，未来值改变不改早期输出。未验第三方产品。

K19 · [0.5.0 候选验收](VALIDATION.md) 已完成 Windows 便携及原生 CLI、SDK、独立读写、迁移回退与旧读取器测试。桌面和 Linux 结果按相同提交的 CI 查阅。0.4.0 保持原样。

K20 · [双表样例](HANDOFF.md) 在 Windows 使用公开 0.5.0 读取器实测。12 条主记录和 7 条视觉记录产生 11 次决策、6 次视觉命中。140 ms 时按接收筛选会误用未完成特征。按交付筛选后，改变未来视觉值不影响早期输出。跨平台记录查看本分支对应 CI。未验证外部客户端、真实时钟或设备。无新发行。

K21 · [0.6.0 候选](CLOCK-WINDOW.md) 在 Windows 便携包验证。首包能回放旧记录，但拒绝 0.5.0 示例数据集。已补历史版本并复测旧包升级、九项工程迁移、回退复验及卸载保留。2500 ms 时只确认 7 条中的 2 条，视觉第 2 号在 2500130000 ns 才可用。跨平台结果见本分支 CI。未发布，Windows ARM64、原生硬件、正式附件及公开回下载未验。

K22 · Windows x64 独立包已验证 0.5.0 升级、迁移、回退、卸载保留。四平台统一回归按提交查看 Actions，ARM64 图形未验。

K23 · Windows 旧读取器实测第二批新增为零，仍有两条可用特征。首次模拟第三批误把交付放在已封闭边界，旧程序正确拒绝。保留该拒绝用例，另造晚 1 ns 的独立输入。第三批窗口确认三条，早期窗口字节不变。分支验证，不更新发行。

K24 · Windows 4500 条唯一交付，空段单读为零，逐段扫描和索引同为八条。首次基线重复读取证据，保留原结果及更正。跨平台结果见开发分支 CI。

K25 · Windows 固定 4500 条合成输入，非空窗口 10 条、空尾 8 条。首次输入摘要对比失败，已修正分段排序与读取内存并保留历史。扩大验证见分支 CI。

K26 · 0.7.0 candidate. Windows x64 upgrade from 0.6.0, migration, rollback and removal retained the synthetic original. Check CI at the exact tag for hosted results. No physical power-loss or ARM GUI claims.

K27 · Synthetic CLI trial on Windows x64 returned 9/10/0 features. Changed future input preserved the early bytes. Hosted checks are recorded separately.

K28 · Local pinned 0.7.0 CLI and Python SDK to Node and back produced 9/10/0/7. Three duplicate suppressions, 13 Node rejections, one mismatched Python receipt refused. Source trial only. No new package.

K29 · Windows x64 synthetic consumer trial returned four audited results after three child kills. First harness attempts passed an integer to subprocess and expected zero on conflict. Both were corrected. Source integration only.

K30 · 0.8.0 candidate. Native 0.7.0 upgrade, migration, rollback and removal retained old bytes. SDK startup, unavailable Node, gap, resume and audit verified on Windows x64. Hosted and publication evidence is keyed to the exact revision.

K31 · Source branch. Local 0.8.0 producer test 125/40 Hz. Python and Node agree across 14 combinations and preserve 28 fixture files. No hardware, timing speed or model claims.

K31 · Run 52430454996 passed semantic checks but Python ended Windows output with CRLF. Replacing that terminator alone reproduced the Linux digest. Emit UTF-8 with a fixed LF and pin both CLI sample hashes independently.

K32 · [Policy trial](PAIR-POLICY.md) on Windows x64 verified 96 records, 13 refusals and 108 unchanged files. Initial audit harness indexed the script instead of the operation. Corrected the offset and separated ten age exclusions from three evidence gaps. A changed second segment changes the later pair only. No packaged release.

K33 · Initial 0.9.0 Windows native migration failed. Direct verification of the 0.8.0 demo reproduced the dataset producer rejection. Restored 0.8.0 in the explicit allowlist and pinned the legacy demo and installers for regression. Strict synthetic profile retained only 5/24.

K33 · Running the printed pairing command exposed a rejected parent path after the absolute-path trial passed. Preserve direct-path checks. Run from the parent of sdk and test relative archive paths in the extracted kit.

K34 · [Decision table](RESEARCH.md) from the released 0.9 SDK on Windows x64. Nested pairs lacked group membership and the complete decision list. The fixed synthetic plan retained all 12 windows, 9 matched, 3 blank. Later substitution preserved 11 early rows. 15 refusal checks and 61 unchanged source files. No GUI or training validation.

K35 · Windows x64 detached Python and Node. Walk 9/12. Initial cart 0/6 with expired IMU, retained via --expired. Alternative phase 2/6 with identical limits. First 11 and 5 rows stable after final value changes. Each reader refused 11 invalid bundles. No device or training evidence.

K35 · First publication scan blocked all four nested fixtures as unexpected files. Limit inclusion to the exact reviewed paths and byte hashes. Text scanning remains mandatory.

K36 · The CLI passed but importing replay.mjs through Node eval attempted to resolve the first digest argument as a script pathname. Reproduced ENOENT in the standalone receiver. Use the main-module flag with a URL fallback. Exercise both APIs separately. The previous website assertion omitted the SDK download. Check all five distinct links.

K37 · Synthetic 31 rows, 9/24 eligible. Independently checked CLI and API against hand-computed rows and the published 0.10 reader on its original 9/12 table. Local Edge exited before the automation handshake twice. Cause unknown. Browser checks tracked separately in CI. Source checkpoint only.

K38 · The K37 → K38 → K37 side-by-side Windows source tool check preserved input and result bytes. On local Edge 158.0.4370.61 the blank headless browser also exited 0 before version reply. Even direct hidden dump-dom without a pipe returned no output and only Crashpad initialized. No report JS ran. Root cause unresolved. Hosted x64 UI evidence belongs to CI. No installer release or ARM graphics claim.

K39 · Local portable and Windows x64 candidate ZIPs passed cancellation, activation, rollback, reactivation, mixed-output rejection and removal with preserved data against pinned 0.10.0 archives. Local Edge remains unresolved. Hosted interaction and regression evidence is tracked in CI. No ARM GUI claim or release.

K40 · Candidate d4afd60 passed four platforms in run 52441865078. Local Edge still exits on a blank page. ARM64 browser tests remain open. Release evidence is separate from the earlier development trials.

K41 · A three-source synthetic run retained 8 of 14 records. The empty second feature window had three unusable observations. The fifth had no records. Python and Node agreed, including a rebound later value with unchanged first three lines. Legacy readers retained their own examples and rejected Desk inputs. Source-only checkpoint. Edge and ARM GUI limitations remain.

K42 · K41 fixed offsets accepted mass after a reset even though its first anchor was confirmed 1 ms after the deadline. Requiring evidence retains 7/14 and widening the light bound retains 6/14. Known synthetic truth only. No automatic reset detection or hardware claims.

K43 · Local synthetic replay found one true alarm, one reordered false alarm and one silent restart missed. Four choices share a locked prefix. Two accepted intervals still miss truth. No release.

K44 · Single signal 4/6 true and 3/4 false alerts. Corroborated 2/6 true and 0/4 false, 795/1147 accepted versus manual 1035. Three prior misses remain. Hold rule selected on the same set. No release.

K45 · Six independent synthetic trials. 471/699 accepted with three locked misses. Following a faulty probe adds eight misses. Existing portable 0.10 to 0.11 upgrade, rollback and file retention checked separately on Windows. No new release.

K45 packaging · First four runners agreed on frames but not ZIP bytes. Changing only the creator attribute from 0 to 3 on Windows reproduced the Linux digest. Pin ZIP attributes explicitly.

K46 · K46 local candidate exported 4/0/2/1/0. New branches and rebound future values preserved the first three feature lines. No live identity, timing or hardware claims. K45 false alarm retained.

K47 · 0.12.0 candidate only. Initial test harness omitted --confirm, which activated the isolated new slot. Corrected the invocation and validated cancellation in a fresh root. Version diagnostic initially masked by payload check. Validate metadata first and retain both gates. Stable 0.11 remains unchanged.

K48 · Synthetic RN1 reconstruction matches the published 389-byte archive digest. Nine history rows, one at the 8 ms boundary, nine unknown deliveries and zero causal features. No upstream program executed. No release.

K49 · [Rove delivery](ROVE-DELIVERY.md) · Windows local synthetic Preview 2 journal controls passed in Python and Node. Both refused 22 invalid cases. Cached 0.10 exchange, 0.11 observations and 0.12 Desk refused the report. Upstream runtime and ARM GUI untested.

K50 · [Clock evidence](CLOCK-EVIDENCE.md) · Windows offline CLI, Tk widget automation, Fraction controls and independent Node fixture passed. Missing or late mapping gives empty windows. Local branch only, no network or release.

K51 · [Evidence book](EVIDENCE-BOOK.md) · Windows Tk and CLI plus running Ubuntu WSL x64 CLI checked seven decisions. All 14 locks/windows matched byte for byte and Windows Node independently recomputed both sets. Native dialogs substituted. Local only, no release.

K52 · [Indoor workbench](INDOOR-CHECKS.md) · Windows packaged Tk/CLI and WSL CLI passed. Two builds identical, six results matched, 18 legacy isolation checks. WSL configuration warning retained, native dialogs and ARM GUI pending.

K53 · [Indoor K52-rc1](INDOOR-START.md) · Local integrated package retained. Added bilingual quick start and hosted verification gates. Independent runner results and public readback must be verified against the final commit.

K54 · [Tabletop dataset](DESK-DATASET.md) · Four synthetic sessions, three groups. K42 confirmation boundary reproduced at handoff. Fixed cross-record anchor conflicts. Python and Node each refused 22 negative cuts. Local Tk and CLI passed. No release.

K55 · [Tabletop recipient](TABLETOP-RECEIVER.md) · K55 local receiver, Windows Tk/CLI and Node plus WSL Python. Identical 977-byte receipt. Each CLI reader refused 25 inputs including 6 legacy and retrospective files. No release.

K56 · [Tabletop source candidate](TABLETOP-PACKAGE.md) · Local candidate ZIP 146904 bytes, SHA-256 9bf696455f72265bfc06d060e169b2fed6f092777a3168473e9775c1acd5e834. Windows Tk with controlled filenames and Python/Node, WSL Ubuntu x64 Python, 27 refusals per CLI including five external legacy probes. Rebuilds match. Native dialogs, Linux GUI and ARM GUI unverified.

K57 · [Environmental observation pages](ENVIRONMENT-PAGES.md) · Windows Tk and CLI plus WSL CLI recovered from a killed import after 256 rows to 8192 and refused 34 cases each on CLI. Local development only. No release.

K58 · [Observation reader](ENVIRONMENT-READER.md) · Windows CLI and Tk development checks passed. Native Linux CLI is separately exercised on the public development branch. No release.

K59 · [Verified selection handoff](ENVIRONMENT-RESULT.md) · Windows Tk and CLI, Ubuntu WSL CLI. Identical 1623-byte result, 22 negative cases per CLI. Local checkpoint only.

K60 · [Environment studio](ENVIRONMENT-STUDIO.md) · K60 portable Windows CLI and mapped Tk, Ubuntu WSL CLI. No standalone Ubuntu host or external service used. ZIP 382a6182c92e4ea91f0eb16e1f83ddfbd4ed83d5dc0bf28892b2a9a17882d802, local only.
