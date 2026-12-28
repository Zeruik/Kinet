# K08 · 查询分项与回放 / Query stages and replay

Development only. The [previous fixed layout](LAYOUT.md) and public 0.2.0 release
remain available. These [samples](evidence/stages.json) use four synthetic trials
with seeds 101–104, 3,208 events, 28 zlib blocks capped at 128 and 20 nonempty
one-second receipt windows. No hardware, future samples or OS cache flush.
No additional runtime dependencies.

## 分项测量 / Attribution

Windows, ms per query, median / nearest-rank p95 (19th of 20), before thread-local
reuse. Each column rotates through all four runs. Cold clears the experimental
two-block cache first. Repeat primes the exact window outside timing. Rotate
retains the cache. All comparisons include exact event equality checks outside timing.

| Stage | Direct | Cold | Repeat | Rotate |
|---|---:|---:|---:|---:|
| Index digest |0.086 / 0.200|0.085 / 0.109|0.090 / 0.173|0.084 / 0.122|
| Candidate scan and receipt checks |0.705 / 4.720|0.712 / 1.840|0.647 / 1.521|0.722 / 5.080|
| Read and payload digest |0.072 / 0.091|0.075 / 0.268|0.071 / 0.314|0.072 / 0.121|
| Inflate and length checks |0.235 / 0.446|0.251 / 2.795|—|0.244 / 0.872|
| JSON parsing |7.857 / 22.168|9.871 / 19.650|0.046 / 0.056|9.384 / 17.462|
| Canonical encoding |4.718 / 13.939|4.790 / 14.151|0.138 / 1.699|5.859 / 12.124|
| Schema validation |3.145 / 6.407|2.082 / 7.349|—|2.493 / 5.520|
| Cache deep copies |—|7.559 / 13.054|7.754 / 16.116|8.517 / 14.355|
| Total |25.813 / 52.391|35.217 / 59.763|11.124 / 24.023|34.165 / 73.794|

Outermost timed calls own nested work. Candidate time includes matching receipts.
Canonical encoding includes cache keys when applicable. Direct has no cache
deep copy. Normal event construction, shallow copies and instrumentation overhead
remain in other. Percentiles cannot be added. The separate after trace in the
raw file is descriptive only. Use the paired runs below for comparisons.

## 最小改动 / Paired comparison

按线程复用标准库 JSON 编解码器。保持数值、重复键、规范字节、事件结构、
块摘要、索引与时序检查。没有增加数据缓存。先导试验用属性创建对象模拟旧路径，
p50 从 42.22 到 42.15 ms，p95 从 77.83 到 59.19 ms。因对照有额外属性调用，
正式比较改用原 JSON 调用。首次浏览器握手超时原因仍未确定，见[平台记录](PLATFORMS.md)。

Each pair uses the same window and file. One warm-up per implementation,
then two passes in opposite order. The baseline uses the original strict JSON
calls. Memory is the largest separate tracemalloc peak over four queries after
warm-up, excluding retained codec setup and native memory. Host load varies.
Linux used WSL on the Windows-mounted project volume. No attribution to OS
or filesystem alone is possible.

| Host / implementation | p50 ms | p95 ms | Pass p95 ms | Python peak B |
|---|---:|---:|---:|---:|
| Windows original |19.55|44.38|67.26 / 37.02|493686|
| Windows reuse |16.24|22.62|24.37 / 22.55|459944|
| WSL original |54.37|263.22|121.47 / 364.52|478947|
| WSL reuse |52.00|252.34|120.08 / 332.72|447356|

Windows 32/40 对更快，差值中位数 2.50 ms。WSL 24/40 对更快，差值中位数
1.58 ms。后者波动超过收益，不能保证 50 ms。两端所有查询与参考事件一致，
临时档案末尾截断一字节后均精确恢复 3174 条。卸载取消、迁移回退、写入中断、
压缩数据损坏和因果夹具回归通过。保留在开发分支评估，暂不发布。

## Replay / 回放绘制

Windows Edge 158, headless CPU rendering, 1280 × 720 at DPR 1. The packaged
development build opened trial0 in the same archive. One warm-up then 40
forward steps each advanced the displayed time. Synchronous click, DOM and
canvas submission took 2.05 / 2.80 ms. From click through two animation frame
callbacks took 33.30 / 34.40 ms. JS heap went from 1,328,228 to 2,107,948 bytes.
Thirteen local requests, no off-origin requests or script errors. Stop cancellation
and shutdown passed. This is separate from query timing. It does not measure
physical display latency, isolated GPU time or a memory leak.

## Reproduce / 复现

Run from the repository. Use a fresh output directory. The stage probe runs
with the current codec. The paired probe contains both paths.

```sh
python -I -B -S tools/stage_trial.py
python -I -B -S tools/codec_trial.py
python -I -B -S tools/build.py --out .work/stage-build
python -I -B -S -c "import sys; sys.path.insert(0,'tools'); from layout_trial import workload,archive,Path; archive.create(Path('.work/render-stage'),workload()[0],block_events=128)"
```

设置 KINET_BROWSER 和 KINET_PYTHON 为现有 Chromium 与 Python 的可执行路径，
KINET_ARCHIVE 为 .work/render-stage。使用 Node 22 或更高版本运行
`node tools/ui-smoke.mjs .work/stage-build/kinet-0.2.0.pyz render`。
开发构建沿用当前版本号，单独存放，不覆盖正式下载。

[Regression run](https://github.com/Zeruik/Kinet/actions/runs/52198389834)
at e784655 passed 142 tests each on Windows Server 2025, Ubuntu 24.04 x64
and Ubuntu 24.04 ARM64. Both x64 jobs passed installed full and archive
browser sessions. Ubuntu x64 also passed the archive session under virtual
X11. No ARM GUI or physical devices were tested. All 36 attribution cells were
recomputed from raw samples. This corrected a transcription error in rotating
schema p95 from 3.572 to 5.520 ms.
