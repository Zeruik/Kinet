# Kinet 0.2.0 · 设计决策 / Decisions

[0.2.0 additions / 本版新增](RUNTIME.md) · Earlier 0.1.0 evidence is retained below. / 历史结果按原版本保留。

1. 首版采用 CPython 3.11+ 标准库、离线原生 HTML/CSS/JS 和回环服务器。现有 Windows 与 Linux 工具可直接检验，不需要云端、数据库服务或全局安装。浏览器会话承载交互，独立 CLI 复用同一数据和学习逻辑。
2. 统一时间使用整数纳秒，保留源时钟与采集时间、设备、序号、单位、坐标系与质量。以采样时刻能够看到的数据生成特征。未来数据只作为训练监督和离线评估真值。
3. 人工生成可解释的多源运动数据，带已知目标和缺失机制。按完整序列划分，学习未来位移并与恒速预测对比。标注、训练和导出均可脱机。模型只读数值，不执行模型文件中的代码。
4. 首个部署目标是纯软件参考后端。可移植格式、插件协议和设备路线各自单独标注。绝不枚举或连接硬件。
5. 可恢复状态放在项目内。任务原件、原始日志、浏览器用户目录、构建中间件、个人路径及未经审核的数据均不进入公开历史。

6. 权利人按用户修订统一为个人 TechABJ，公开联系地址 zeruik@qq.com。Kinet 保持独立品牌和包名，保留原工作目录，公开文件不含旧命名空间。GitHub 经认证的会话与公开资料均对应显示名 TechABJ、登录名 Zeruik、ID 126167075。发布前重新核实写入会话和目标，详见 [发布检查表](RELEASE.md)。Git 使用授权归属，不模拟人工签名或隐瞒自动化协助。原始权利和第三方许可分列，独立开源样例及合成演示包采用 MIT 许可。其余原创内容按 LICENSE 保留权利。
7. 公开设计参考为 [rosbag2](https://github.com/ros2/rosbag2) 的带时间记录与节奏回放，以及 [message_filters](https://github.com/ros2/message_filters) 的消息过滤。首版使用自己的序列、时钟校准、接收可用性约束与有限保质期，独立运行。ROS 传输、文件格式和二进制插件互操作仍待验证。

8. 长期以一线使用、受控小实验、可量化复测驱动迭代。性能与画面改善必须和数据准确性分开验证。先解决采集、索引、I/O、内存、调度和时序图降采样。保留 CPU/无 GPU 路径。没有许可证据与实测收益，不引入超分或重型模型运行时。
9. 采用平台分层的发布路径。0.1.0 只做项目目录内便携交付及显式安装。Windows 另带 x64 独立启动器，Linux 原生 Python/命令行独立验收。后续引入选择性注册和可回滚升级，默认不写系统设置。卸载只认已验证的程序清单。不把校验和称作签名，不采集密钥。
10. 持续迭代的放行依据包括真实用户操作、跨平台可复算、失败及取消后的恢复、低资源和无外网表现、维护成本、用户数据隔离和诚实标注未知。先保存现有可用版本，失败时退回已有入口。历史问题与测量结果保留在公开验证记录。

11. 0.1.0 于 2026-12-27 通过两套本地环境、两套独立云端环境和公开下载复核。保留标签与运行证据。0.2.0 继续支持原有 CSV、JSON、标注快照、数据集、模型和部署格式。新能力单独声明格式版本，禁止以推测的时间或补出的观测覆盖来源记录。
12. 0.2.0 用受控试验决定块大小、索引和压缩收益。时间校准只使用到达时已经可见的锚点。标注追加记录与快照分开保存。业务数据由用户显式选取，默认不写系统目录。真实故障和先前版本的已知限制继续列入验证记录。

13. 使用稀疏二进制时间索引，SQLite 仅作写入期间的键检查。目录查询与采样时刻回顾分开。可复用离线夹具保留序列、时钟域、时钟段、来源、采集和预测可见时刻。未知值不参与持值预测，迟到记录保留到可见时再使用。

14. K08 暂不启用两块解码缓存。跨 8 和 32 批次轮换时命中稀少，复制成本增加，查询 p95 退化。保留[配对实验](VALIDATION.md)和原路径。下一轮固定非空窗口、分离首查和重复访问，对照更小分块，测索引体积、解码耗时与峰值内存，同时复查截断恢复、乱序和因果边界。

15. 保持实时写入按到达检查 250 ms 刷新，离线显式设置事件上限时才移除计时扰动。保留原格式。跨批次缓存全部未命中，不进入产品。见[分块实验](LAYOUT.md)。

16. JSON 解析和规范化是直接检索的主要可测开销。按线程复用严格编解码器，保留所有完整性检查，继续禁用跨批次深复制缓存。详见[配对对照](STAGES.md)。

17. WSL 挂载卷长尾主要发生在元数据和文件操作期间。匿名内存文件不能消除原路径检查等待。保留链接、摘要、回执和时序校验，不默认缓存。详见[三组样本](STORAGE.md)。

18. [档案存储](COPY.md)只允许启动时明确指定的目标。预览不写入，不自动切换。保留独立副本与来源的复核，拒绝覆盖。WSL 首次目录提交失败，加入独占目录、回执最后发布的兼容路径。

19. 0.2.1 保持档案格式版本不变。显式保留 0.2.0 的生产者版本，离线管理器固定
已回下载的 0.2.0 便携与 Windows x64 摘要。旧标签及附件不重写。

20. Use accepted dataset splits for timing reviews. If training rejects a recording, leave the partition unassigned. Export selected intervals without text. RVR1 carries synthetic timing only. The shared angle example remains a separate fixed file. See [scope](QUALITY.md).

21. Kinet 0.2.2 retains earlier dataset producers and pins the two 0.2.1 archives by their verified public SHA-256. External format readback does not certify either external application.

22. Use opt-in producer checkpoints before idle. Do not imply the arrival-triggered timer runs independently. Preserve verified loss evidence on repeated recovery. Keep the archive format and external fixtures unchanged.

23. Repeat only the last checkpoint on an unchanged live prefix. After reconnect, verify saved receipts against a complete deep scan. Never implicitly append or replay uncertain packets.

24. [Batch experiments](SOAK.md) retain opt-in markers. Fewer syncs lowered logical bytes but raised oldest-event p99 on both systems. Keep the producer in charge of its latency budget. No default or release change.

25. [Window replay](VISIBLE.md) requires an explicit visibility cutoff. Preserve capture replay defaults and Kinet/1 receipt semantics. Do not infer unseen samples or change stream clocks.

26. [Predictor delivery](PREDICTOR.md) uses a separate, immutable delivery log per sealed sequence and consumer. Missing delivery stays unknown. Only whole completed cutoffs may advance the consumer watermark.

27. [DeliveryGate](DELIVERY.md) receives only complete cutoffs. Unknown visibility is never guessed. Keep full archive verification separate from the incremental API and do not treat user-level process separation as a sandbox.

28. [Delivery inbox](INBOX.md) commits canonical batch input and a result digest in one local SQLite transaction. Verify retries by content and predecessor. Retain the latest head independently. No guarantee for an external side effect.

29. [Inbox stream](INBOX-STREAM.md) keeps each transaction independent. Rehash the stored prefix, retain only verified session state, surface storage errors and stop at a failed frame.

30. [Receipt reconciliation](INBOX.md) compares a saved request with the successor of its explicit predecessor in one verified snapshot. Require an optional independent anchor to detect a shortened history. Do not auto-rebase or assume failure after a lost reply.

31. [SenML](SENML.md) uses exact decimal seconds and a separate byte-bound predictor log. Keep temperature outside the fixed Kinet/1 vocabulary. Only explicitly mapped complete IMU pairs enter an older recording. Preserve the full source and timing file.

32. [SenML windows](SENML.md) require independent timing pins. Preserve measurement times in SenML. Keep delivery evidence outside that exchange. Empty selections produce no SenML file. Independent verification uses fixed-point Node built-ins only.

33. [SenML 0.5.0](SENML.md) requires independent timing pins for every predictor path. Humidity uses %RH with a local 0 to 100 inclusive limit. Keep full measurement export separate from predictor output.

34. [Synthetic handoff](HANDOFF.md) separates capture, reception, feature readiness and actual delivery. Corroborate the two tables with a separate synthetic predictor log. Keep the newest delivered capture per subject, session and segment, bound its age and split by subject only. Reuse the published reader and leave the archive format unchanged.

35. [Cross-clock windows](CLOCK-WINDOW.md) keep the Kinet/1 wire format. A pinned sidecar binds exact bytes, sequence, reset epoch and predictor. The feature view excludes unknown delivery and intervals crossing a cutoff. Keep the offline timing audit separate. Preserve 0.5.0 as a historical producer during the candidate version change.

36. [Receipt-bound windows](CLOCK-PREFIX.md) keep the original inbox format. Require upstream interval confirmation, evidence availability and downstream delivery. Verify only the selected prefix and retain its original external pins. A window is a reusable snapshot and must never be counted as a batch delta.

37. [Rolling checkpoints](CLOCK-ROLL.md) freeze eligible rows at each boundary. Reject cross-segment backfill and reset. Keep independent predecessor pins and enforce both segment and active-window limits. Raw history grows separately.

38. [Recovery](CLOCK-RECOVERY.md) uses immutable raw inboxes, proofs and a per-cut catalog. Explicit two-slot rotation applies only to example-owned derived files. Full rebuild is the integrity check. A suffix read depends on external trust in its predecessor.

K26 · Inspect always replays the sealed catalog. Only a digest matching the immediate predecessor permits suffix recovery. Unrecognized bytes may belong to another archive. No automatic cleanup or replacement.

K27 · Use a pinned checkpoint at one exact decision. Delivery evidence ordering cannot authorize earlier replay because the clock anchors may have been observed later.

K28 · Single-cut replay accepted the last empty decision in isolation. Keep that behavior for independent reads. Continuous mode requires an ordered predecessor. Validation alone cannot confirm business completion or prevent simultaneous rollback of both cursor and pin.

K29 · Use a short SQLite write transaction after separate Python and Node calculations. Recheck the prior cursor under lock. Use a pinned source for audit because matching local checksums can accompany a replaced result.

K30 · Distribute the SDK independently to avoid requiring a second runtime for desktop users. Only allow four independently pinned example checkpoints into the ZIP. The initial fixture flag was registered after argument parsing. Moved it before parsing and verified assembly.

K31 · Preserve independent latest observations. Offer optional vision-anchored matching with a worst-case skew limit. Never infer older availability from a later decision. Ambiguous matches withhold values.

K32 · A checkpoint alone cannot identify a pairing decision. Require explicit policy and trusted pins, publish create-only records separately from the 0.8 consumer database and retain excluded windows in denominators.

K33 · Pairing requires explicit profile selection and a fresh destination. Keep replay storage and pair records separate. Count missing, late and unknown proofs by row and outcomes by window.

K34 · Put membership and policy in a separately pinned plan. Keep each row local to its decision. Never feed the whole-plan digest, group IDs or diagnostics to the predictor. A missing pair alone cannot distinguish absent, unknown or late evidence.

K35 · A missing pair is ambiguous. Derive per-stream proof diagnostics offline from the sealed prefix. Keep explanations out of causal feature values and preserve empty decisions. Reject unknown schema and policy versions.

K36 · A detached receipt verifies the supplied exchange only. Keep original evidence and the reviewed membership plan for a source audit. A verified zero-match bundle returns an empty feature list.

K37 · Keep the 0.10 exchange narrow. Review all planned groups including missing streams. Use confirmed, bounded-age samples only. Separate retrospective diagnostics from model inputs.

K38 · Use a separate browser implementation with integer micro-units. Python independently checks all exported bytes. Keep the previous view on failure and invalidate pending saves. Local profile only, no extension of the 0.10 exchange.

K39 · Import a saved quality report only as a proposed scalar mapping. Recompute every byte with the original CSV and fixed template before rendering. Keep the research SDK profile unchanged.

K40 · The main application owns observations. Keep the 0.10 research format narrow. Verify downloaded report bytes from the original CSV and independently reviewed mapping before acceptance.

K41 · Use one bounded raw JSONL stream per domain plus a distinct confirmation file. Restrict capture intervals to one half-open bin and require confirmation by its end. No previous-window reuse. Keep 0.10 and 0.11 interfaces independent.

K42 · Place each observation in its receipt bin exactly once. Restrict anchors by tick, reset and confirmation cutoff. Pending evidence does not distinguish late from absent until retrospective review.

K43 · Require explicit split or keep. Lock held observations without backfill. Grade header regressions only. Review cannot establish an undetected epoch change.

K44 · Require a timely disjoint probe plus repeated excess delay to suggest splitting. Surface isolated conflicts and unknown probes separately. Never infer restart from queue delay alone.

K45 · Start every review blank. Allow manual overrides without changing the early prefix. A hint is never a decision. Refuse splits without timely anchors.

K46 · Only explicitly confirmed domain anchors can pass. Lock each receipt window independently. Keep later evidence in a separate retrospective. Restrict fixed-probe experiments to their own profile.

K47 · Use the installed desk command for offline review. Do not change browser defaults. Pin both historic 0.11 ZIPs. Keep raw inputs and receipts outside application slots.

K48 · Preserve source visibility in simulation ns. Never substitute it for consumer receipt or processing. Validate file and data-line digests separately. Keep historical imports out of causal datasets.

K49 · [Rove delivery](ROVE-DELIVERY.md) · Retain simulated handoff and writer elapsed clocks separately. Require independent slot pins and explicit historical review. No timestamp conversion, replay, current state assertion or causal features.

K50 · [Clock evidence](CLOCK-EVIDENCE.md) · Require direct queue availability plus decision-observer confirmation, outward-rounded intervals and calibration knowledge. Keep full review separate from time-limited output.

K51 · [Evidence book](EVIDENCE-BOOK.md) · Calibration and receipt amendments become effective only when independently known. Withdrawals suppress prior facts until explicit replacement. Reject backdating on extension. Keep K50 and both historical Rove profiles unchanged.

K52 · [Indoor workbench](INDOOR-CHECKS.md) · Historical and evidence modes have separate state and never merge. Each result is staged, synced and published without overwrite. No implicit migration. Local unsigned package only.

K53 · [Indoor K52-rc1](INDOOR-START.md) · Use a separate Indoor source prerelease only after reproducibility and compatibility gates. Preserve the stable release and Desk preview. No native installer or signature claims.

K54 · [Tabletop dataset](DESK-DATASET.md) · Use fixed elapsed-ms Desk evidence. Only accept a pinned causal profile. No retrospective conversion, model fitting or external importer claim. Session evidence withdrawal is distinct from legal permission.

K55 · [Tabletop recipient](TABLETOP-RECEIVER.md) · Require separate authorization confirmation, a trusted roster digest and a pinned ticket. Revisions check a retained predecessor and exact old cuts. Historical inputs remain excluded.

K56 · [Tabletop source candidate](TABLETOP-PACKAGE.md) · Use separate retained trust records, no migration or replacement of stable assets. Limit hosted tests on this branch to synthetic data-only trials.

K57 · [Environmental observation pages](ENVIRONMENT-PAGES.md) · Keep original pages as default. Compression saves logical disk bytes on this sample but uses more traced memory. No filling missing values or accepting history.

K58 · [Observation reader](ENVIRONMENT-READER.md) · Report unselected page integrity as unknown. Recover only to a new location from pinned original records. Keep full read available without an index.

K59 · [Verified selection handoff](ENVIRONMENT-RESULT.md) · Separate scoped preview from whole-source reconciliation on export and reopen. No implicit trust in incoming index or result digests.

K60 · [Environment studio](ENVIRONMENT-STUDIO.md) · Block writes inside raw and archive roots before publication. Do not migrate or reuse former release channels.
