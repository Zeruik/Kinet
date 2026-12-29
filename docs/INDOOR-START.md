# Kinet Indoor K52-rc1 · 快速上手 / Quick start

**独立便携源码候选，未签名。** 保留 Kinet 0.11 稳定版与 0.12 预览版。无需升级或迁移。仅限本地合成室内温湿度练习。

**Unsigned portable source candidate.** Keep 0.11 stable and 0.12 preview in place. Use a fresh folder. Local synthetic room data only. The Tk interface uses Chinese labels. The CLI is available in English.

## 1 · 校验和启动 / Verify and start

Download the named ZIP from the candidate assets. GitHub's automatic source archives contain the repository and use different hashes. Compare the entire ZIP before extracting. A matching hash checks bytes, without certifying identity or permission.
下载候选附件中的指定 ZIP，整包摘要须与下方一致。自动生成的源码归档不是此便携包。摘要只能核对字节，不能证明来源身份或使用授权。

```text
316316a5808bd335202214d47969a94f39f69e9d7b2af97e4313d8966dffa54b  Kinet-Indoor-K52-rc1.zip
```

Windows PowerShell · 已安装 Python 3.10+，图形界面需要 Tk。先比较第一条命令结果，再解压。

```powershell
Get-FileHash .\Kinet-Indoor-K52-rc1.zip -Algorithm SHA256
Expand-Archive .\Kinet-Indoor-K52-rc1.zip -DestinationPath .\Indoor
Set-Location .\Indoor
py -3 -I -S -B Kinet-Indoor.pyz --version
py -3 -I -S -B Kinet-Indoor.pyz demo room
py -3 -I -S -B Kinet-Indoor.pyz gui
```

Linux · Requires Python 3.10+ and a local filesystem with hard links. Check the first digest before continuing. A display is optional for CLI operation.

```sh
sha256sum Kinet-Indoor-K52-rc1.zip
python3 -I -S -B -m zipfile -e Kinet-Indoor-K52-rc1.zip Indoor
cd Indoor
sha256sum -c SHA256SUMS
python3 -I -S -B Kinet-Indoor.pyz --version
python3 -I -S -B Kinet-Indoor.pyz demo room
```

## 2 · 历史核查 / History only

在「历史核查」选择 room/history/archive.rn1。只读归档时填写整档摘要，留空会话和读者。核对读者日志时改填下方组合摘要、会话及读者。勾选「限合成历史核查」，点击「核对原档」，再「另存历史报告」。重开须提供同一来源并「重开复验」。

On the first tab choose the same archive in both cases. For archive only, leave session and reader blank. For a journal, enter the combined pin and slot below. Confirm historical use, then inspect, save and reopen using the original files. The fixture independently reproduces the fixed RN1 archive. Its optional journal is synthetic, not a live Rove trace.

- RN1 · `820140ad08a68bb65303e1c8e534ce2c4f1b073e752c6c46e4abab645aa2810f`
- RDJ1 · `3d1f90ce67d6b42a060ab2a62b6ed89b890f637cf545e2f492aa40c03a79ef46` · `abcdef0123456789abcdef0123456789` · `ordinary`

```sh
python3 -I -S -B Kinet-Indoor.pyz history room/history/archive.rn1 820140ad08a68bb65303e1c8e534ce2c4f1b073e752c6c46e4abab645aa2810f history.json --history-only
python3 -I -S -B Kinet-Indoor.pyz history room/history/archive.rn1 3d1f90ce67d6b42a060ab2a62b6ed89b890f637cf545e2f492aa40c03a79ef46 journal.json --slot abcdef0123456789abcdef0123456789 ordinary --history-only
```

9 条原始观测，普通温度读者 4 条处理确认、1 条处理未知、1 条过期。两种历史模式均为 **0 因果特征**。历史补读与处理提交不能推出预测可用时间。

Expect nine records and zero causal features in both modes. Four processing acknowledgements, one unknown and one expiry for the ordinary temperature reader cannot establish predictor readiness. Use reopen in place of history with the same report name to verify.

## 3 · 独立证据与撤回 / Independent project and withdrawal

切至第二页会清除核对状态。选择 room/independent/book.json，填写下方独立摘要、会话和读者。先留空旧锁窗，输入 6000000，预览并独立核对映射后另存 first.json。选 first.json 作旧锁窗，改为 6200000，预览撤回，另存 next.json。重开后选 next.json，点「复验旧锁窗」，确认后「导出已锁窗口」。

Switch to the second tab. Review state clears. Select the book above and enter its independent values below. Leave the previous lock blank for the first preview. Verify the source, bounds, drift and effective time before confirming. Save first.json. Select it as the prior lock and preview the second decision. Save next.json, restart and verify that lock before exporting. Never use the retrospective lock itself as a predictor input.

- BOOK · `2466fd9c5d923e08b45a467b2ec31f845876762075e6baa4d0c799d2fda3a454` · `0123456789abcdef0123456789abcdef` · `desk-a`

```sh
python3 -I -S -B Kinet-Indoor.pyz book lock room/independent/book.json 2466fd9c5d923e08b45a467b2ec31f845876762075e6baa4d0c799d2fda3a454 0123456789abcdef0123456789abcdef desk-a 6000000 first.json --accept-bounds
python3 -I -S -B Kinet-Indoor.pyz book extend room/independent/book.json 2466fd9c5d923e08b45a467b2ec31f845876762075e6baa4d0c799d2fda3a454 0123456789abcdef0123456789abcdef desk-a first.json 6200000 next.json --accept-bounds
python3 -I -S -B Kinet-Indoor.pyz book window room/independent/book.json 2466fd9c5d923e08b45a467b2ec31f845876762075e6baa4d0c799d2fda3a454 0123456789abcdef0123456789abcdef desk-a next.json window.json --accept-bounds
```

Windows substitutes `py -3` for `python3`. Use different names if you already saved GUI results. Sequences 1 and 6 qualify first. At 6200000 ns, 1 was withdrawn and 2, 3 and 6 qualify. Suspension at 6600000 yields an empty window. No automatic filling.
Windows 将 python3 换成 py -3。若已在界面保存，请使用新文件名。首窗为 1、6。撤回 1 后可用 2、3、6。6600000 暂停映射时为空窗，保持未知。

## 4 · 恢复与限制 / Recovery and limits

取消或出错后保留原件，核对独立摘要和会话。不要使用 .partial 文件。用新文件名重试并复验旧锁窗。切换版本前单独保管数据。本包无需注册或卸载服务，不更改系统浏览器。

Keep originals and independent references. Do not use partial files after interruption. Retry with a new name and verify the previous lock. Preserve data separately before removing the portable folder. No native installer, real sensors, network service or physical power-loss guarantees. Native file dialogs, ARM GUI and independent Linux desktop use are unverified. Tk widget tests use controlled filenames.

TechABJ · zeruik@qq.com · See LICENSE, EXAMPLE-LICENSE, NOTICE and SBOM.cdx.json inside the ZIP.
