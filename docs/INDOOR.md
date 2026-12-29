# Kinet Indoor K52-rc1 · 室内研究台

Unsigned local candidate · TechABJ · zeruik@qq.com

只处理本地合成温湿度。完整解压到新目录，使用已安装的 Python 3.10+。Windows 可将 python 换成 py -3，Linux 用 python3。图形界面另需 Tk。先用独立保留的整包 SHA-256 校验下载或转移的文件，再检查 SHA256SUMS。无需安装、联网或改系统。reference 下为历史设计与源码操作说明，便携包以本页命令为准。

```text
python -I -S -B Kinet-Indoor.pyz demo room
python -I -S -B Kinet-Indoor.pyz gui
```

### 历史核查

选择 room/history/archive.rn1。归档模式填下方 RN1 整档摘要，留空会话和读者。勾选仅核查合成历史，点击核对原档，另存报告。重开时须重新核对原档和独立摘要。要核对可选日志，改填 RDJ1 组合摘要、会话和读者。程序读取原档旁读者目录内的 events 和 marks。两种模式都只能回顾，因果特征始终为 0。送达后处理未知保留未知，不补投，不把材料复制当作独立授权。

### 独立项目

切换页面会清除之前的核对与确认。另选 room/independent/book.json，填写 BOOK 摘要、会话与读者。先留空旧锁窗，决策填 6000000。预览并独立核对时标、可信来源和误差，确认后另存 first.json。选 first.json 为旧锁窗，改填 6200000，预览撤回并另存 next.json。重开后选择 next.json，复验旧锁窗，确认后导出已锁窗口。锁窗含事后回顾，仅独立导出的窗口可用于本练习。决策 6600000 时映射暂停，空窗口正确。缺映射或预测可用证据不会自动推断。

### Fixed synthetic controls

- RN1 file SHA-256 `820140ad08a68bb65303e1c8e534ce2c4f1b073e752c6c46e4abab645aa2810f`
- RDJ1 pin `3d1f90ce67d6b42a060ab2a62b6ed89b890f637cf545e2f492aa40c03a79ef46`, session `abcdef0123456789abcdef0123456789`, reader `ordinary`
- BOOK pin `2466fd9c5d923e08b45a467b2ec31f845876762075e6baa4d0c799d2fda3a454`, session `0123456789abcdef0123456789abcdef`, reader `desk-a`

### Offline CLI

Extract to a fresh directory. Verify the external ZIP hash before use. Use Python 3.10+ and optionally Tk. Run demo once in a fresh folder. Replace the uppercase placeholders with the relevant values above. Use only trusted, quiescent local folders.

```text
python -I -S -B Kinet-Indoor.pyz history room/history/archive.rn1 RN1 history.json --history-only
python -I -S -B Kinet-Indoor.pyz history room/history/archive.rn1 RDJ1 receipts.json --slot abcdef0123456789abcdef0123456789 ordinary --history-only
python -I -S -B Kinet-Indoor.pyz reopen room/history/archive.rn1 RDJ1 receipts.json --slot abcdef0123456789abcdef0123456789 ordinary --history-only
python -I -S -B Kinet-Indoor.pyz book lock room/independent/book.json BOOK 0123456789abcdef0123456789abcdef desk-a 6000000 first.json --accept-bounds
python -I -S -B Kinet-Indoor.pyz book extend room/independent/book.json BOOK 0123456789abcdef0123456789abcdef desk-a first.json 6200000 next.json --accept-bounds
python -I -S -B Kinet-Indoor.pyz book verify room/independent/book.json BOOK 0123456789abcdef0123456789abcdef desk-a next.json --accept-bounds
python -I -S -B Kinet-Indoor.pyz book window room/independent/book.json BOOK 0123456789abcdef0123456789abcdef desk-a next.json window.json --accept-bounds
```

Only the separate synthetic book contains direct readiness observations. RN1/RDJ1 never acquire readiness by changing a filename, copying a session or supplying an arbitrary offset. Pins in this package reproduce fixtures only. For independent books retain source and calibration authorization separately, verify the external digest and the exact expected scope. An unsourced copy is insufficient. The software checks consistency, not the truth of a declaration. Do not import personal, device or control data.

Each saved file is staged in its destination directory and flushed before publication without replacement. Linux needs hard-link support. Unsupported storage fails closed. An interrupted process may leave a hidden .kinet-*.partial file. Never use that as a finished result. Demo folders are not multi-file transactions. Re-run demo in a fresh directory. Preserve your inputs, locks, trusted pins and reports separately when switching packages. No automatic migration, background service, remote access, power-loss guarantee or native installer.
