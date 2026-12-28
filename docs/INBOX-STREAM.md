# Incremental inbox / 增量收件箱

Available from 0.4.0. Public 0.3.0 does not contain the inbox. Use the [original inbox schema](INBOX.md), an empty project-local path and a trusted local filesystem. No archive conversion or migration is performed.

自 0.4.0 提供。保留 K14 收件箱格式。每个请求必须携带明确的前序摘要，不能在失败后改填最新摘要来强行提交。

## Python SDK

```python
from pathlib import Path
from threading import Event
from kinet import inbox, synthetic

box = Path("incremental-example")
start = inbox.create(box)
r = synthetic.generate(seed=115, seconds=.5, sequences=1)
acks = []
stop = Event()

def requests():
    previous_cut = -1
    for cut in [100_000_000, 300_000_000, 800_000_000]:
        rows = []
        for p in r["events"]:
            visible = p["received_ns"] + 10_000_000
            if previous_cut < visible <= cut:
                rows.append([visible, p])
        yield dict(schema=inbox.SCHEMA, run_id="run", seq="S001", predictor="model",
                   streams=r["streams"], deliveries=rows, as_of_ns=cut,
                   previous=acks[-1]["receipt"] if acks else start["head"])
        previous_cut = cut

for ack in inbox.commit_stream(box, requests(), cancel=stop):
    acks.append(ack)
    print(ack["index"], ack["events"], ack["receipt"])
assert inbox.status(box, expected_head=acks[-1]["receipt"])["batches"] == 3
assert sum(len(inbox.read(box, ack["receipt"])["rows"]) for ack in acks) == len(r["events"])
```

The 10 ms delay is invented for the synthetic example. Record actual delivery in applications. Supply [null, null] or omit the item if delivery is unknown. Keep a durable copy of the original request before submitting and save each acknowledged digest independently. The example keeps both in memory for brevity.

示例只对合成输入假设 10 毫秒延迟。实际使用必须以有证据的交付时刻为准。未知项留空或写为两个 null。正式接入要在发送前保存完整请求，在收到回执后独立保存摘要。

## CLI

Run `python -m kinet inbox stream PATH` against an initialized inbox. Write one UTF-8 JSON batch followed by LF, flush, then read one complete JSON receipt line before supplying the next batch. The frame limit is 16 MiB including LF. EOF between lines succeeds. EOF inside a line, malformed JSON, a stale predecessor or a storage error stops processing. A failed batch has no success line. Earlier committed batches remain intact. An exact retry returns its own historical receipt, which may differ from today's head.

从初始化后的目录启动 stream。每批一行，换行并刷新后先读回一份完整回执，再发送下一批。最后一行缺少 LF 时即使 JSON 完整也拒绝。任何失败均停止后续处理，已经成功的批次仍保留。重放旧请求返回原回执，不代表最新截点。

- The SDK checks a cancellation event before pulling input, while verifying the prefix and immediately before leaving the write transaction. It raises `inbox.CancelledError` when cancellation is observed. An in-progress input read, SQLite lock wait, commit or filesystem call may still finish. A cancellation racing commit or a lost reply requires receipt reconciliation. Never treat an exit code alone as a commit result.
- SDK 可在取下一批前、复核前缀时和事务提交前响应取消。等待输入、文件系统、锁或已经开始的提交不能保证立即中断。取消与提交同时发生、管道关闭或回执丢失时，应核对已保存回执并重发原请求。只看退出码不能证明提交结果。
- `InboxError.code` distinguishes full, readonly, busy, io and unavailable. The CLI emits the same category on stderr. Check the verified head after failure. Each accepted batch commits independently with SQLite FULL synchronization. No write lock survives a yielded receipt. Session state is discarded on error. Other processes can write between frames.
- 每批独立提交。错误代码区分容量不足、只读、锁争用、存储 I/O 和其他不可用情况。成功返回后不持有写锁。会话重用已校验的解析状态，每次仍检查历史摘要、顺序和全部请求字节。不会跳过另一个写入者增加的批次。批次和容量上限见原协议。

## Measurements / 实测

Run `python -I -S -B tools/inbox_stream_trial.py PATH_TO_INSTALLED_PYZ --measure` from the checkout with .work present. [Raw timings](evidence/inbox-stream.json). The real CLI and separate SDK process exchanged 16 frames and 388 distinct events. Each timed SDK pass used the same explicit predecessor chain and new database. Single, stream, stream, single order. Totals exclude initialization and final status. Every receipt matched the CLI. The independent readback checked batches 1, 8 and 16 against raw visibility and ordering keys.

|Host|Single ms|Stream ms|Stream ms|Single ms|
|---|---:|---:|---:|---:|
|Windows|625.256|193.843|185.127|579.349|
|Ubuntu WSL mounted volume|2903.051|2346.125|1758.048|1144.081|

Windows improved on these two pairs. WSL showed no average gain. Host contention and cache state were not controlled. Total historical bytes still grow with the inbox. This is bounded batching, with no hard real-time or sustained throughput claim.

The CLI rejected a partial final frame, a different request referencing a stale receipt and a competing writer during a real SQLite write lock. Tests separately forced SQLITE_FULL with a per-connection database page ceiling and SQLITE_READONLY using query_only. The host disk was never filled. An SDK cancellation after INSERT rolled back the pending batch. Later cancellation cannot undo earlier committed work. These checks do not establish physical power-loss durability or distributed exactly-once effects.

Windows 两组耗时均降低，WSL 两次平均耗时没有改善。未控制后台负载和缓存热度。测试使用临时 SQLite 页数上限和只读连接，未填满工作盘，也未模拟真实介质损坏。独立进程竞争写锁时明确拒绝。插入后提交前取消可回滚当前批次。未验证分布式恰好一次语义或物理断电。
