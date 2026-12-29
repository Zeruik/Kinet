# Offline climate observations · 离线温湿度复核

Development source only · 开发源码功能。Python 3.11+ 标准库，在仓库根目录运行。Windows 可用 py -3 代替 python3。Use fresh output directories. No device, service or network is needed for review.

```sh
python3 -I -S -B tools/observations.py demo sample
python3 -I -S -B tools/observations.py review sample/observations.csv sample/mapping.json 1a56ab29159631ba0ba9f400f54781fcbe646e5a4cf777b50075a91f0a687956 31028180de9e9c2b666182f63dd0112751594cc0ab3d394496681141c8441461 review
```

打开 review/review.html，选 East → 仅未配对 → 2250，查看湿度在 2120 ms 可用、2650 ms 才确认。切到 West 查时钟回退，Spare 查整路缺失。展开“映射、阈值与摘要”查看输入、映射与输出的 SHA-256。命令失败请保留原件，弃用未完成输出并换新目录重试。

Open review/review.html, click English, East, Unmatched only and 2250. Check the humidity confirmation at 2650 ms. Inspect West for clock regression and Spare for an absent stream. Expand Mapping for thresholds and hashes. Ignore partial outputs after failure and retry in a fresh directory.

| Synthetic group 合成组 | Matches 配对 | Observations 说明 |
|---|---:|---|
| East | 6/8 | 1250 ms capture gap 495–525 ms straddles 520 ms. 2250 ms confirmation late. |
| West | 3/8 | Unknown availability and confirmation, clock regression, invalid time and unit change |
| Spare | 0/8 | No humidity records |

## Source API · 源码接口

```python
from pathlib import Path
from tools.observations import analyze
report, features = analyze(
    Path("sample/observations.csv").read_bytes(), Path("sample/mapping.json").read_bytes(),
    data_sha256="1a56ab29159631ba0ba9f400f54781fcbe646e5a4cf777b50075a91f0a687956",
    map_sha256="31028180de9e9c2b666182f63dd0112751594cc0ab3d394496681141c8441461")
assert len(features) == 9
```

- Use the generated UTF-8 CSV header exactly. Each group/source has unique integer sequences and receipt-ordered rows. Two independent integer clocks map to elapsed milliseconds by tick × scale (s or ms) + signed offset ± error. Fixed offsets only. Split resets into separate runs. Limit 4096 rows / 1 MiB, mapping 64 KiB, 16 groups, 256 decision times. Duplicate sequence, undeclared source or wrong digest rejects the run.
- At each decision take the newest valid confirmed sample per stream within max age measured from earliest possible capture. A previous sample can be reused. Require capture upper bound ≤ receipt ≤ availability ≤ confirmation ≤ decision. Missing evidence excludes a sample. No interpolation. Match only if the largest possible capture gap is within the limit. No search for an older, closer pair. K converts to Cel by subtracting 273.15 and fractional humidity to %RH by multiplying by 100.
- Only features.jsonl carries eligible pairs, with decimal strings. Keep quality.json separately to bind the exact output and trace source rows. HTML and diagnostics see the whole recording including future information. Never feed these or whole-file hashes to predictors. Independently pin reviewed inputs. A digest proves neither origin nor permission.

沿用样例表头，按组和源的接收顺序记录，序号唯一。时钟只支持固定偏移及误差，重置后另起一批。以采集区间下界计算年龄，上界不得晚于接收。接收、可用、确认必须依次成立且均不晚于决策。每路取最近仍有效的已确认值，可复用旧样本，不插值。最大可能采集差不超过阈值才配对。温度统一为摄氏度，湿度为百分数。保留 quality.json 追溯原行，只有 features.jsonl 是候选特征。报告和整档摘要可包含未来信息，不得作为预测输入。请独立核实输入摘要，摘要不能证明来源或授权。

This separate climate profile leaves Kinet 0.10.0 world_xy acceleration and vision exchange unchanged. No automatic conversion, real sensor validation or training claim. 本工具独立于 0.10.0 平面加速度与视觉交换层，未验证实机、其他软件导入或训练。
