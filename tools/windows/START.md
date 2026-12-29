# Kinet 0.11.0 · Windows x64

TechABJ · zeruik@qq.com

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
