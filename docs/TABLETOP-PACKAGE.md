# Kinet Tabletop 1.0.0-rc.1 · 离线交接 / Offline handoff

独立源码候选，未签名。仅供合成台面照度、温度和质量的离线复验。解压到全新目录，无安装、联网或迁移。请从可信渠道单独保存外包 SHA-256 及[固定样例的三个摘要](TABLETOP-RECEIVER.md)。包内校验清单只能检查内容一致性。接收方另存首版可信凭据，切勿把来件自行计算的摘要作为信任依据。

1. 在解包根目录按[接收指南](TABLETOP-RECEIVER.md)运行首版和修订命令，或用下方 Tk 入口。独立接收方只需 tools 目录、自行保管的凭据和来件，无需原始库。Node 仅需指南列出的三个 mjs 文件。
2. 来源分组、时钟批准、撤回或前版不一致时停止。unknown 不等于零。核对外部记录，保留原件和已有回执，在新目录重取正确文件并复验。不得借重设首版、改摘要或修改早窗恢复。
3. 需要查看原始记录时另运行 demo。用 [K54](DESK-DATASET.md) 的 history 命令对 lab/origin 生成事后报告。该报告仅供复盘。K54 verify 只查结构和摘要，不能替代 K55 receive。正式接收必须提供匹配的授权、来源、版本与因果切片。
4. 试验目录、输出回执和重建 ZIP 都必须用新名字。重建时在另一系统解压同一候选，对比外包 SHA-256。仅在确认源码可信后执行。

```sh
python -I -S -B -X utf8 tools/tabletop.py gui
python -I -S -B -X utf8 tools/tabletop_trial.py run-one --tk
python -I -S -B -X utf8 tools/tabletop_trial.py run-two --python-only
python -I -S -B -X utf8 tools/build_tabletop.py rebuilt.zip
```

Use Python 3.10+ with the standard library, optional Tk, and Node 22+ for the independent reader. On Windows substitute py -3, on Linux python3. The first two commands need a desktop. The second runs both readers and a scripted Tk session with controlled dialog paths. The third runs offline without Tk or Node. No package installation is needed.

Follow the [fixed two-revision example](TABLETOP-RECEIVER.md). Keep trusted pins and the accepted first ticket outside incoming folders. Verify the outer ZIP independently before use. Hashes cannot establish identity, permission, freshness or original measurement accuracy. A failure yields no valid receipt. Recover from trusted originals in a new folder, never by accepting a new digest from the rejected input. Retain the previous receipt. The 13 records at 5000 ms include the 12 at 3000 ms. Backdated changes require a separately reviewed branch.

The scripted test expects 22 refusals per reader without optional legacy files. It compares synthetic source bytes, frozen cuts and changed historical reports, then retries a valid transfer after malformed inputs. The K54 structural commands are for sender inspection only. Neither retrospective reports nor unrelated exchange formats are eligible for automatic conversion. No training or third-party importer integration. Only the documented entry points are packaged. This source package is independent of the desktop release channels.
