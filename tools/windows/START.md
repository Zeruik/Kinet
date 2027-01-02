# Kinet 0.12.1 · Windows x64

TechABJ · zeruik@qq.com

Unsigned preview / 未签名预览。Use a fresh slot. 请使用新目录。

    Kinet.exe inspect pulse.csv --preflight
    Kinet.exe replay pulse.csv --speed 0 --history kinet.history/1 EXPECTED_SHA256

Check the original file digest separately. On exit 3 discard every row.
请独立核验原档摘要。退出码 3 时丢弃全部输出。历史采集不能证明交付。

## Climate observations · 温湿度观测

Run from a terminal with a fresh data directory outside the installation.
请在终端指定安装目录之外的新数据目录。打开其中的 review.html，选择 observations.csv。

    Kinet.exe observations studio "../climate-data"

Open review.html and select observations.csv. Restore with the original CSV and quality.json.
恢复时同时选择原 CSV 和 quality.json。请独立核实来源与参数。



Extract this entire folder to a new directory. Open **Kinet-Desktop.exe** to
start a local server and open your default browser. If the browser does not
open, use the private session link in the Kinet console. Press Ctrl+C in that
console when done. Export labels before stopping. No Python installation or
administrator access is needed. This build is unsigned. Verify the published
archive checksum and comply with local software policy.

将整个压缩包解压到新目录，双击 **Kinet-Desktop.exe**。若浏览器没有自动打开，
请在本机浏览器使用控制台所示的本次会话专用链接。退出前请先导出标注，再在控制台
按 Ctrl+C。无需另装 Python 或使用管理员权限。此版本的启动器未签名，请核对公布的
压缩包摘要并遵循本机软件策略。

From PowerShell in this directory / 在该目录的 PowerShell 中运行

    .\Kinet.exe --version
    .\Kinet.exe demo --out "first run"
    .\Kinet.exe verify "first run"
    .\Kinet-Desktop.exe "first run\recording.json"

All default data are synthetic. Software inference only. No device control.
默认数据全部为合成样本。只进行软件推理，不接入或控制设备。

Original project terms are in LICENSE and NOTICE. The unmodified embedded
Python distribution retains its own runtime/LICENSE.txt and Python SPDX
inventory. Keep these files together.

## Timeline review · 三来源时间轴审核

From the installed folder choose a fresh data path outside the program.
请指定安装目录以外的新路径。生成合成示例并打开本地审核页面。

    .\Kinet.exe desk studio "../desk-data" --open-browser

Without --open-browser open desk-data/review.html manually. Select validated.json
from the same folder. Confirm each available anchor, hold the mass reset at
3000 ms and confirm it at 4000 ms. Lock the last empty window. Save a receipt
before closing. Export features and retrospective evidence separately.
选择同目录 validated.json，逐窗确认锚点。3000 ms 的质量复位暂缓，
4000 ms 时确认复位。锁定最后的空窗。关闭前另存回执，特征与回顾报告分别导出。
从分歧前回执恢复可另存分支。回顾报告含迟到确认，禁止作为预测输入。

    .\Kinet.exe desk import RAW CLOCK_SHA256 --out "../another-review"
    .\Kinet.exe desk verify "../desk-data/raw" CLOCK_SHA256 --receipt RECEIPT
    .\Kinet.exe desk export "../desk-data/raw" CLOCK_SHA256 --receipt RECEIPT --out "../checked"

Use the clock digest printed by studio for its own synthetic example only.
已有记录应独立核对 clocks.json 摘要。可选 Node 22 复算使用输出目录中的
desk_workbench.mjs 和 desk_projection.mjs。无需网络、外设或浏览器配置变更。
