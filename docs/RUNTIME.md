# Kinet 0.10.0 · Archives, clocks and edit history / 档案、时钟与编辑历史

TechABJ · zeruik@qq.com · [Install](BUILD.md) · [First run](GUIDE.md)

Start in a clean folder with the verified release files. Commands use CPython 3.11+.
On Windows replace `python3` with `py -3`. In the standalone ZIP use `Kinet.exe` in place of `python3 -I -S -B kinet-0.10.0.pyz`. Use a fresh path for each new output.

请在独立工作目录中操作，先核对发布文件摘要。Windows 可用 `py -3`，独立包可以直接调用 `Kinet.exe`。每个新输出都要选择未占用的路径。

## Multi-run archive / 多批次档案

```sh
python3 -I -S -B kinet-0.10.0.pyz demo -o first
python3 -I -S -B kinet-0.10.0.pyz record --seed 72 -o second.csv
python3 -I -S -B kinet-0.10.0.pyz archive pack shelf first/recording.json second.csv --run demo --run next
python3 -I -S -B kinet-0.10.0.pyz archive inspect shelf --deep
python3 -I -S -B kinet-0.10.0.pyz archive query shelf demo S001 --stream imu --start-ns 2000000000 --end-ns 2100000000 --speed 1
python3 -I -S -B kinet-0.10.0.pyz archive extract shelf demo -o copy.json
python3 -I -S -B kinet-0.10.0.pyz desktop --archive shelf --run demo
```

Use **Archive** to query a one-second arrival interval and jump to the first grid tick at or after arrival. A newer observation may already have replaced that packet. The desktop materializes one sealed Kinet/1 run at a time. Export labels before switching. A bound journal prevents switching recordings.

用「档案」按到达时间查找消息，点击可跳到接收时刻或之后的首个网格帧。当时可能已有更新的观测。桌面端按批次载入完整录制。切换前请保存标注，绑定历史文件后需新开会话才能切换录制。

```sh
python3 -I -S -B kinet-0.10.0.pyz archive stream first/recording.json --run demo -o events.jsonl
python3 -I -S -B kinet-0.10.0.pyz archive ingest streamed --input events.jsonl
python3 -I -S -B kinet-0.10.0.pyz archive inspect streamed --deep
```

The stream uses a begin record with run ID and stream metadata, raw Kinet/1 packets in sequence and receipt order, then an explicit end. Ingest also accepts binary stdin. Keep each line within 8 KiB. Each run retains the Kinet/1 limits. The original capture order can differ from the arrival-ordered export. Use pack for the original canonical round trip. The default archive query clock is receipt. Use `--clock capture` for retrospective inspection. Intervals are half-open. The default query limit is 100. `--no-index` requests a scan. Use `--codec raw` when creating an uncompressed archive.

事件流按批次以 begin 开始，随后是按序列与接收顺序排列的原始消息，最后写 end。每行最多 8 KiB。要保留原始排列请用 pack。索引查询默认按到达时间，区间左闭右开。切到采集时间只适合事后分析。每批仍受 Kinet/1 约束。

Keep all archive files together. Blocks and receipts preserve source data and commit boundaries. The sparse time index is derived. SQLite tracks keys during writing. Stop the writer before maintenance. Use `archive reindex shelf` for a damaged index or `archive recover shelf -o rescued` to copy a verified prefix to a new location. Inspect the reported losses and incomplete runs. Keep the original. No checksum authenticates authorship.

保留块文件、提交回执与稀疏索引。写入过程中 SQLite 跟踪去重键。停止写入后可用 reindex 重建派生索引。recover 仅将可核实的前缀复制到新目录，请检查丢失及未封存批次，保留原件。

## Timing / 时钟实验

![Clock outage](images/timing.png)

```sh
python3 -I -S -B kinet-0.10.0.pyz clock demo --scenario outage --drift-ppm 250 -o trial.jsonl
python3 -I -S -B kinet-0.10.0.pyz clock run trial.jsonl -o decisions.jsonl
python3 -I -S -B kinet-0.10.0.pyz clock benchmark
```

The Timing tab runs a separate 12-second synthetic trial. Compare the colored intervals against the known reference after replay. Select a point or use arrow keys to inspect the last visible anchors and epoch. Export both input and decision logs. The main recording retains its own declared calibration. Only qualified events enter the reported error and coverage. Unknown means there is no usable mapping. Provisional bounds do not authorize inference. An anchor outage or inconsistent clock can reduce the eligible fraction even when the remaining errors look small.

「时钟」页使用独立的 12 秒合成实验。点击图表或使用方向键查看各事件当时已经到达的锚点和时钟段。输入与判定可分别导出。实验不会替换当前录制的标定。误差和覆盖率仅统计合格事件，必须同时检查未放行比例。无锚点、仅有一个锚点、离群值、回退与重置各自独立测试。

## Labels and subjects / 标注与主体

```sh
python3 -I -S -B kinet-0.10.0.pyz desktop first/recording.json --new-journal turns.jsonl
python3 -I -S -B kinet-0.10.0.pyz journal show first/recording.json turns.jsonl -o current.json
python3 -I -S -B kinet-0.10.0.pyz desktop first/recording.json --journal turns.jsonl
python3 -I -S -B kinet-0.10.0.pyz dataset first/recording.json --journal turns.jsonl -o pinned.json
```

Stop each desktop session before the next command. Without a journal path the session is in memory. **Labels → History** exports or restores a hash-linked history in a fresh session. History includes deleted text. Share the current label snapshot when earlier edits are private. Keep the latest head separately to detect replacement by an older valid prefix. Undo and redo append revisions. The limits are 1,000 labels, 2,048 revisions and 8 MiB per history. Preserve an interrupted file and use `journal recover first/recording.json turns.jsonl -o rescued.jsonl`. Review the recovered prefix before resuming. A failed flush may have reached disk.

默认仅在内存中编辑。使用新历史路径时，每次修改、撤销和重做都会追加修订。停止桌面会话后再执行下一条命令。恢复导出的完整历史请在新会话中打开「标注 → 历史」。历史包含删除过的文字，分享前注意隐私。另存最新摘要可以检测完整旧版本替换。刷新失败时先重新检查文件，保留原件。每个历史文件上限为 1,000 条标注、2,048 次修订、8 MiB。

In **Dataset → Group settings**, download a mapping, assign each subject a pseudonym shared by its sequences and reload it. Provide at least two independent groups. The CLI accepts `dataset first/recording.json --groups kinet-groups.json -o grouped.json`. Grouped or journal-bound datasets use kinet.dataset/2. The mapping or history digest participates in provenance, never the prediction features. A new partition invalidates the session model. No software can infer a shared person from unrelated IDs.

「数据集 → 分组设置」下载 JSON，给同一主体的所有轨迹填写相同匿名编号，再导入。必须至少有两组。重新分组会清除原模型。带分组或历史摘要的数据集使用 kinet.dataset/2。来源信息不进入预测特征，主体真实性仍需数据提供者核查。

## Upgrade and revert / 升级与回退

Keep the verified lifecycle.py, portable archives and their corresponding SHA256SUMS. Each release must use its own manifest. Use a dedicated empty root. Standard user access is sufficient in a writable location.

```sh
python3 -I -S -B lifecycle.py --root apps plan kinet-0.10.0-portable.zip --checksums SHA256SUMS
python3 -I -S -B lifecycle.py --root apps install kinet-0.10.0-portable.zip --checksums SHA256SUMS --activate --confirm
python3 -I -S -B lifecycle.py --root apps status
python3 -I -S -B lifecycle.py --root apps run -- --version
python3 -I -S -B lifecycle.py --root apps migrate first --name trial
```

Activation runs a real software demo. Install the old 0.2.3, 0.2.2, 0.2.1, 0.2.0 or 0.1.0 release first in the same root to exercise `rollback` after activating 0.5.0. Check `status` or run `recover` after interruption. Close active sessions before using `uninstall 0.5.0` on the inactive slot. Explicitly add `--deactivate` for the active one. Keep user projects under data or elsewhere outside program slots. No desktop shortcuts, service, autostart or associations are registered.

先核对各版本清单。选择可写空目录，plan 可预览，安装时可取消。激活会实跑小型演示。先装旧版再激活新版可用 rollback 回退。异常时检查 status 与 recover。关闭所有会话后卸载，移除活动版本需显式指定 --deactivate。程序与数据分离，默认保留用户数据。快捷方式、关联和自启仍未注册。

SDK · [Replay visible windows / 可见时间回放](VISIBLE.md)

SDK and CLI · [Predictor delivery / 独立预测队列](PREDICTOR.md)
