# Archive storage / 档案存储

Available in Kinet 0.2.1. The 0.2.0 release can read verified copies but
does not include the new commands. Use an existing local project directory
you control. Place the verified PYZ and the repository’s examples folder there. Choose a new folder name. No automatic migration, background
cache or system destination. The source stays active.

Kinet 0.2.1 新增。请在自己管理的本地工程目录中放入已核验的 PYZ 文件和仓库的 examples 文件夹。下例在当前工程内创建合成样例，
然后预览新目录。预览不写文件。原始档案始终保留，副本不会自动用于训练或回放。

```sh
python -I -S -B kinet-0.10.0.pyz archive pack demo-source examples/figure-eight.csv --block-events 128
python -I -S -B kinet-0.10.0.pyz archive storage demo-source --copy-to "demo copy"
python -I -S -B kinet-0.10.0.pyz desktop --archive demo-source --run run1 --copy-to "demo copy"
```

1. Open **Archive → Archive storage**. Review the destination leaf name, volume
   hints, free space, required bytes including 1 MiB reserve, and SHA-256 entries.
   Omit `--copy-to` for diagnostics alone. The browser cannot specify a path.
2. Choose **Cancel** to leave without writing. **Create verified copy** starts
   a worker. Cancel before publication to discard its staging files. If the
   commit won the race, recheck the result. Closing the tab does not guarantee cancellation.
3. Use **Check again** to compare both archives. A changed or missing index,
   unrelated target or mismatched bytes block reuse. No existing directory is
   overwritten. Choose another new destination on restart.
4. Open the verified copy in a separate session with
   `python -I -S -B kinet-0.10.0.pyz desktop --archive "demo copy" --run run1`.

打开 **档案 → 档案存储**，核对启动时指定的目标名、卷提示、容量和来源摘要。
不指定目标时只能诊断。点击 **创建校验副本** 才开始写入。提交前可点 **取消复制**，
若已提交则以 **重新检查** 的结果为准。关闭浏览器标签页不能保证取消。
副本过期或索引损坏时，重新检查会报告冲突。选择新的空闲名称，不覆盖旧目录。
这是独立快照，不会自动跟踪来源。手动打开前请复核。

For CLI-only copying, use this **instead of** creating the copy in the UI.
Without `--confirm` this command only previews the plan.

```sh
python -I -S -B kinet-0.10.0.pyz archive storage demo-source --copy-to "demo copy" --confirm
python -I -S -B kinet-0.10.0.pyz archive storage demo-source --copy-to "demo copy"
python -I -S -B kinet-0.10.0.pyz archive inspect "demo copy" --deep
```

## Safety and limits / 边界

Only sealed, indexed archives with every run marked synthetic qualify. A source
label does not prove that the data is public. Keep private data private.
Only blocks.bin, receipts.jsonl and index.kix are copied. Files are hashed
during copying, flushed, deeply checked against the ledger and compared with
the source again. External journals, models and unrelated files stay behind.
Keep source and destination parents stable. Use trusted private directories,
never concurrently edited or attacker-controlled shares. SHA-256 verifies
byte equality and does not authenticate authorship.

Windows fixed/removable drive types are hints. Known Windows network drives
are rejected. Linux mount media are not reliably identifiable by path.
The WSL mount warning uses the path convention only. Check that a selected
directory is local. Use [storage measurements](STORAGE.md) for context.
No latency guarantee applies.

支持 Windows 和 Linux。Windows 使用拒绝覆盖的目录重命名。Linux 优先使用
renameat2 的禁止覆盖模式。首次 WSL 挂载卷测试返回错误 22，清理后原档无变化。
兼容路径独占新建目录，用同卷硬链接逐项发布，最后写入回执并复核。该路径不是
整个目录原子可见。硬链接不可用时安全失败。正常取消、空间不足与故障回滚已经
测试。突然断电或强制终止可能留下临时目录或不完整目标，请勿自动删除或当作
有效副本。未实测断电、实际跨盘或原生 Linux 桌面。
