# Offline climate observations · 离线温湿度复核

## 0.11.0 · Installed application / 安装版

Use a fresh data directory outside the installation. With the portable app, run the following in a work directory and supply the path to the installed kinet.pyz. Windows x64 users can replace the Python command through kinet.pyz with the installed Kinet.exe. Keep 0.10.0 available for rollback. This workflow uses the application. The separate research SDK still accepts only its documented exchange.

在工作目录打开终端，指定已安装的 kinet.pyz 路径。Windows x64 独立包可用 Kinet.exe 替代下列命令从 python3 到 kinet.pyz 的部分。数据目录与安装目录分开，保留旧版用于回退。此功能属于主程序，独立研究 SDK 的输入范围不变。

```sh
python3 -I -S -B -X utf8 kinet.pyz observations studio desk
```

Open desk/review.html, expand Import and update, choose desk/observations.csv and follow the example below. To restore after closing the browser, reopen the original HTML, select the original CSV, expand Restore report and select the downloaded quality.json. Click Verify and restore. The template fixes the source names, clocks, groups and decision times. The receiver recomputes the complete report before applying settings. A matching report cannot authenticate a supplier. Verify the separately downloaded files using the command below with the installed program in place of the source script.

打开 desk/review.html，在“导入与更新”中选 desk/observations.csv。按下方示例调整参数并保存三个文件。关闭后重开原页面，再选原 CSV，展开“恢复报告”，选下载的 quality.json 并点击“复验并恢复”。组、源、时钟标识和决策时刻须匹配当前模板，整份复算一致才恢复。来源真实性需独立确认。独立核对三个下载文件时，用下方 verify 示例，将源码脚本改为 kinet.pyz observations。

## Source workflow · 源码使用

Python 3.11+ 标准库，在仓库根目录运行。Windows 可用 py -3 代替 python3。Use fresh output directories. No device, service or network is needed for review.

## Interactive update · 交互更新

From the source tree install into a new folder beside the old copy. Run the standalone tool from the version you choose. Keep all data outside those folders. Switching back means running the previous path. No automatic migration or system settings. Python 3.11+ and a modern browser with local Web Crypto. No Node needed for ordinary use.

在源码根目录运行。新旧工具并排存放，数据另存，回退时用原目录里的命令。不会改变系统设置或迁移旧数据。普通使用只需 Python 3.11+ 和支持本地 Web Crypto 的现代浏览器。

```sh
python3 -I -S -B tools/observation_install.py climate-k38
python3 -I -S -B climate-k38/tools/observations.py studio desk
```

1. Open desk/review.html. Expand Import and update. Select desk/observations.csv. For this editor use the exact header, unquoted ASCII cells and LF or CRLF. The template fixes groups, clock names, source IDs and decision times. For a different plan start with the review command below.
2. Set Probe offset to -989 ms and maximum gap to 525 ms. Update. East changes from 6/8 to 7/8. This is a sensitivity exercise. Use only independently established offsets and bounds in research. An input error keeps the previous view and disables saving.
3. Save mapping.json, quality.json and features.jsonl into a fresh folder named received. The HTML itself stays unchanged. Restore as above or regenerate with review using the saved mapping. Check input and mapping hashes independently, then replace DATA_PIN and MAP_PIN below. Verification recomputes the entire report and feature bytes. Empty features are valid with no matches.
4. Keep the original CSV and prior mapping for rollback. The three exports are separate downloads. Verify before using them together.

打开 desk/review.html，展开“导入与更新”，选择 desk/observations.csv。编辑器仅接收表头完全相同、无引号的 ASCII CSV，分组、时钟标识、源名与决策时刻沿用模板。改 Probe 偏移为 -989 ms、最大采集差为 525 ms，更新后 East 从 6/8 变成 7/8。此处只演示阈值影响，研究时应使用独立校准的参数。失败时保留原显示并禁止下载。

将三个文件保存到新建的 received 目录，保留原 CSV 和旧映射。分别核对原表和新映射的摘要，替换下方占位符。三次下载可能混入旧文件，请先复算再使用。浏览器不会改写 HTML，重开时复验并恢复，或用 review 和新映射重新生成。

```sh
python3 -I -S -B climate-k38/tools/observations.py verify desk/observations.csv received/mapping.json received/quality.json received/features.jsonl DATA_PIN MAP_PIN
```

## Reference run · 复现样例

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
