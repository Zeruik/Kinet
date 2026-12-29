# Kinet 0.12.0 · Desk system candidate / 系统候选

Unsigned development build by TechABJ · zeruik@qq.com. The public stable release remains 0.11.0. Use synthetic tabletop data only. No automated reset selection or device access.

## 安装与切换 / Upgrade

Use the new lifecycle.py and a trusted matching SHA256SUMS. Verify both independently before execution. From the candidate asset directory, use the existing lifecycle root, never a directory of personal files. CPython 3.11+ is needed for the manager. Replace python3 with py -3 on Windows. For an existing Windows x64 runtime installation replace portable with windows-x64 in the archive name. Each version goes into a separate directory.

使用新管理器与经独立确认的校验清单。下面的路径仅作示例，请替换为原管理器的专用根目录。普通手动解压或 install.py 安装的版本请并排安装，不要覆盖旧程序。未安装过的用户可使用新空目录。输入 n 在写入前取消，输入 y 才安装并激活。旧版不认识新审核命令，请保留新管理器用于回退。

```sh
python3 -I -S -B lifecycle.py --root "../Kinet" status
python3 -I -S -B lifecycle.py --root "../Kinet" install kinet-0.12.0-portable.zip --checksums SHA256SUMS --activate --confirm
python3 -I -S -B lifecycle.py --root "../Kinet" run -- --version
python3 -I -S -B lifecycle.py --root "../Kinet" run -- desk studio "../Kinet/data/desk" --open-browser
```

For direct use from the program folder, run `./kinet.sh desk studio "../new-desk"` with sh on Linux or `.\Kinet.exe desk studio "..\new-desk"` in the Windows x64 bundle. The Windows portable launcher is kinet.cmd. Omit --open-browser to open review.html manually. No default browser changes. The service-based desktop and offline Desk page are separate entry points.

## 审核与导出 / Review

选择新建目录内的 validated.json。逐窗核对照度、质量、表面温度的时钟、区间、实际可用和确认时间。勾选风险说明不会代选。示例前两窗逐路确认。第三窗质量复位的新锚在 3001 ms 确认，不能用于 3000 ms 的决定，选择暂缓。其余两路确认，锁定后另存回执。关闭重开并恢复该回执，第四窗确认质量复位和其余锚点，锁定末尾空窗。下载完整回执、因果特征和独立回顾报告。要比较不同决定，请在另一页面恢复第三窗回执，第四窗拒绝照度映射后另存，保留原历史。

Choose validated.json in the generated folder. Inspect each clock and confirm the available domain anchors. Hold the mass reset at 3000 ms, save the first three locked windows and restore the receipt after reopening. Confirm the reset at 4000 ms and lock the empty fifth window. Save the final receipt and both exports. Reopening the earlier receipt allows a separate branch. The supplied example yields 4/0/2/1/0 eligible observations. A bad anchor can still give misleading results. In K45 accepting a false alert reduced coverage from 471 to 421 out of 699 and raised interval misses from 3 to 11. That stress case is separate from the five-window demo.

Use the installed command prefix above with these subcommands. CLOCK is the independently verified SHA-256 of clocks.json. RECEIPT is a saved receipt path. Always choose a fresh output path. For this demo RAW is the generated raw subdirectory.

```text
desk import RAW CLOCK --out SESSION
desk verify RAW CLOCK --receipt RECEIPT
desk export RAW CLOCK --receipt RECEIPT --out CHECKED
```

The installed package includes the reader and emits the independent Node verifier alongside review.html. Follow [the format guide](DESK-WORKBENCH.md) for the source schema, clock bounds and digest examples. Only features.jsonl is designed for causal use. retrospective.json includes later evidence. Prior exchange and climate readers must reject Desk receipts. No authenticity, physical isolation or hardware guarantee.

## 回退与卸载 / Rollback

```sh
python3 -I -S -B lifecycle.py --root "../Kinet" rollback
python3 -I -S -B lifecycle.py --root "../Kinet" run -- --version
python3 -I -S -B lifecycle.py --root "../Kinet" uninstall 0.12.0
```

需有上一个可用版本才能回退。Windows x64 内置运行时槽名为 0.12.0-windows-x64。先确认旧版重新激活，再移除新版本程序。保留 data 中的原始文件、回执和导出。没有验证操作系统级安装器、ARM64 图形环境或真实硬件。Rollback requires a previous slot. Keep data outside program folders. ARM64 graphical use and physical sensors remain unverified.

## Candidate checksums / 候选校验值

```text
643dd91fd1fd4e95337a27225bdc6fc2bc394d213711220d83ea4fadeda85cfe  install.py
d8cdc47642364f052d1fd262dd3795f13202403d21665aa3be23f3c037d3a353  kinet-0.12.0-demo.zip
88c4d60eae68394e34f7d32c6d2f17cf027b92ca415dc471cdb76901527d0228  kinet-0.12.0-portable.zip
6405b2afb24a54525ba9787763de8efe6c3fdc8bcf8fba3aeb920482121be141  kinet-0.12.0-sdk.zip
6f48480ac42350c6ceb183ff5db72af1dad4d0d7c451f650012b2394b760bc56  kinet-0.12.0-windows-x64.zip
481f4b26f9dfb9aa764c128affc70f5c7fe7b64eebc7483192790fa1865df91e  kinet-0.12.0.cdx.json
d2836026b1b79b5b6baf700b2c105a69533c415a3d0c4d1aef3203e419673a87  kinet-0.12.0.pyz
e9400f7402b9350bd3c71c101b95df99421ac05081e7ba07981a7228cdac3b5f  lifecycle.py
```
