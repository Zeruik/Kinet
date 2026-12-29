# Local delivery inbox / 本地交付收件箱

Available from Kinet 0.4.0. The public 0.3.0 zipapp has no inbox commands.
自 0.4.0 提供。公开 0.3.0 发行包不含本接口。

## Why / 用途

A [DeliveryGate](DELIVERY.md) advances before a caller has saved its output. In a synthetic 0.3.0 trial one batch produced 15 rows, an identical retry on the same gate produced zero and a new gate produced 15. If the caller disappears between receiving and saving, the gate alone cannot establish what survived.

An inbox stores one complete request and its result digest together in a local SQLite transaction. The CLI emits a receipt only after commit. A missing reply is ambiguous. Check the original request with `reconcile`. If retrying, preserve its predecessor and all request fields. Read the saved batch using the returned digest. This also works after newer batches arrive.

采集回执、预测器可见时间与收件箱提交是三个独立事实。收件箱在本地事务成功后返回回执。未收到回执时不要猜测结果，也不要改用新截点或新前序摘要。先用 reconcile 核对。如需重试，原样重发，按返回的摘要读取该批结果。

## Walkthrough / 操作

Use a verified source checkout, CPython 3.11+ with SQLite, a fresh local directory and synthetic samples. Run the Python block once from the checkout root. The next commands use the same files. Do not open untrusted databases.

在已校验的源码根目录运行，使用新的本地目录。示例只生成合成输入。数据库仅供可信本地进程使用。

```python
import json
from pathlib import Path
from kinet import inbox, synthetic

folder = Path("inbox-demo")
folder.mkdir()
box = folder / "consumer"
start = inbox.create(box)
r = synthetic.generate(seed=3, seconds=.5, sequences=1)
pairs = [[p["received_ns"], p] for p in r["events"] if p["received_ns"] <= 100_000_000]
# The example explicitly assumes immediate delivery at reception.
request = dict(schema="kinet.inbox/1", previous=start["head"], run_id="trial",
               seq="S001", predictor="modelA", streams=r["streams"],
               as_of_ns=100_000_000, deliveries=pairs + [[None, None]])
(folder / "batch.json").write_text(json.dumps(request), encoding="utf8")
ack = inbox.commit(box, request)
assert inbox.commit(box, request) == ack
assert inbox.status(box, expected_head=ack["receipt"])["events"] == 15
assert len(inbox.read(box, ack["receipt"])["rows"]) == 15
print(ack["receipt"])
```

```sh
python -m kinet inbox commit inbox-demo/consumer inbox-demo/batch.json
python -m kinet inbox status inbox-demo/consumer
python -m kinet inbox reconcile inbox-demo/consumer inbox-demo/batch.json
```

Copy the printed receipt digest into DIGEST below. For a separate empty inbox use `python -m kinet inbox init NEW_DIRECTORY`. The initial head is 64 zeroes. A second init refuses an existing directory.

将下方 DIGEST 替换为打印的 64 位摘要。新收件箱使用 init 创建，初始 head 为 64 个零。再次初始化已有目录会被拒绝。

```sh
python -m kinet inbox status inbox-demo/consumer
python -m kinet inbox reconcile inbox-demo/consumer inbox-demo/batch.json --expected-head DIGEST
python -m kinet inbox read inbox-demo/consumer DIGEST
```

## Contract / 语义

- One run, sequence, predictor and fixed stream calibration per directory. Use [Kinet/1 raw packets](FORMAT.md). Each pair is [predictor-visible nanoseconds, packet]. Use [null, null] for missing evidence or omit the pair. Never send an unknown payload to this inbox. Reception is only a lower bound for actual delivery. Empty batches advance the cutoff.
- 限定同一录制段、序列、预测器和校准。示例假设接收即可见，实际排队时请使用明确的交付时间。未知项只能省略或传入两个 null。空批次也声明截点完整。
- New requests need the current head and a strictly newer cutoff. All equal-time deliveries belong together. Exact retries preserve the original result even after subsequent commits. JSON whitespace and key order do not matter. Array order and values do. Repeated events in a new batch produce no new output. Conflicts and backdated additions fail without advancing the ledger.
- 并发提交串行化。相同请求获得原回执，竞争同一前序的不同请求只接受一份。重试时保持数组次序和数值不变。迟到补录不得冒用新的可见时间。
- The receipt digest covers canonical request bytes (including previous), a single LF and the ASCII SHA-256 of the canonical output array. Canonical JSON uses sorted keys, compact separators and ASCII escaping. A read verifies and derives output through the requested batch only. Status validates the whole chain. Keep the latest head separately to detect clean removal of a suffix. A hash alone cannot authenticate the producer.
- 读取按指定回执校验前缀并重建该批新事件，状态检查验证完整链。独立保存最新回执才能检测尾部整批删除。只读取先前结果不保证后续批次完好。数据库保存明文原始请求，包含重试的已知载荷。请按敏感数据管理。
- Bounded low-frequency checkpoints only. Each commit revalidates the prefix, with linear work in prior input size. Limit 512 batches, 16 MiB per canonical request, 64 MiB total request bytes and 40,000 distinct events per sequence. The CLI also caps raw input files at 16 MiB. Start a new directory and sequence before reaching limits. No automatic rotation or cleanup.
- 每次提交会复核已有前缀，适用于低频批次。容量上限指请求字节，磁盘还需 SQLite 和事务日志空间。本地提交不能证明外部业务已完成。下游仍应按回执与事件键去重。未验证物理断电、恶意进程隔离、网络盘、跨系统并发或硬实时。

## Evidence / 验收

Run `python -I -S -B tools/inbox_trial.py PATH_TO_TRUSTED_PYZ` with an installed pyz under the project and an existing .work directory. The child exits immediately before and after SQLite commit in two separate cases. Only the trial substitutes the connection class. There is no fault switch in the application.

Windows and Ubuntu WSL produced the same head `6a52dd45e633c15b66a24a00fd2c3d668d0742166dc158e246cbf51673669f12`. Of 71 generated events, the three cutoffs yielded 11, 25 and 28 fresh rows. Seven had no known delivery. A separate expected ordering used visibility, reception, stream and sequence number. The pre-commit exit left no batch. The post-commit exit left one recoverable batch. Two concurrent CLI retries agreed on the same receipt. Earlier smoke inputs assumed reception equals delivery and produced 15, 27 and 29.

两端均在测试进程中真实退出，未模拟设备断电。单元测试还覆盖未来批损坏、早期前缀独立读取、完整后缀删除、时钟和来源冲突。原 Kinet 档案、队列和回执协议未改。

[Incremental SDK, cancellation and CLI / 增量提交与取消](INBOX-STREAM.md)

## Lost a reply? / 回执丢失后怎么做

Before sending, keep the exact request in a separate trusted file. Save each confirmed receipt digest independently. For the example above, check the original JSON without resubmitting it.

发送前单独保存原请求，成功后另存回执摘要。下例复查原请求，不提交任何批次。把 RECEIPT 换成已独立保存的回执摘要。首批尚无回执时可省略整个 --anchor 选项。

```sh
python -I -S -B kinet-0.10.0.pyz inbox reconcile inbox-demo/consumer inbox-demo/batch.json --anchor RECEIPT
```

The SDK equivalent is `inbox.reconcile(box, request, anchor=saved_digest)`. Omit the optional anchor when no receipt exists yet. The command verifies the full local snapshot. Exit zero means the check completed. Read the **status** field in `kinet.inbox-check/1` before acting.

|status|Next step / 操作|
|---|---|
|committed|Use the original receipt to read that batch. The current head may be newer. 按原回执读取该批，当前末尾可能已前进。|
|absent|This snapshot ends at the saved predecessor. After confirming the history is intact, retry only the original request. 当前快照止于前序，核实历史完整后才可原样重试。|
|conflict|Another request follows the same predecessor. Stop and compare writer records. Do not rebase automatically. 同一前序已有不同请求。停止提交，核对写入记录，不能自动改前序。|

A missing anchor or predecessor, invalid chain or unreadable database raises an error. Preserve the files and investigate. Only committed includes a receipt. A check never reserves the next position. Another writer can still commit after the check. An absent result cannot exclude a deleted tail, an older backup or an external effect. Use the latest independent anchor you trust. SQLite may recover its journal on open. Use a trusted local writable directory.

检查失败与缺席不同。锚点或前序缺失、链损坏、存储不可用时保留原文件，先排查。核对不会占用后续写入位置。旧备份或被删除的尾部可能隐藏曾经成功的提交。使用可独立核实的最新锚点。SQLite 打开时可能恢复日志。

**Upgrade and rollback / 升级和回退** · Use 0.4.0 lifecycle.py for both slots. The 0.3.0 application reads the same archive format and has no inbox interface. Keep the inbox outside installation folders. Stop writers before backup. On rollback keep the entire inbox directory and independent receipts untouched, then verify them with 0.4.0 before resuming. No automatic schema conversion. 旧版无法消费收件箱。备份前停写。回退时保留完整目录、请求与回执，恢复新版后先复查。不要把数据库放入安装目录。

Run `python -I -S -B tools/reconcile_trial.py PATH_TO_INSTALLED_PYZ` in a verified checkout with a project-local installation under .work. It generates synthetic data, binds explicit delivery times, compares three replay windows, discards a child process reply, cancels a request and rejects a future delivery before retry. All times are simulated.
