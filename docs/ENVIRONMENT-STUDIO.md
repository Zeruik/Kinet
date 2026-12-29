# Kinet Environment · K60-dev 离线便携阅读器

个人项目 TechABJ · zeruik@qq.com。未签名的本地开发包，面向合成室内观测。只需要 Python 3.10 或更新版本的标准库。桌面入口另需本机 Tk。无联网安装、注册表修改、后台服务或数据迁移。此包与 Kinet 桌面版和旧预览独立。

## 一、打开与首次导入

1. 解压到新目录。保留原目录及其原始资料。核对 Environment.pyz 的 SHA-256 与独立保存的构建记录一致。摘要不能证明身份、授权或资料真实性。
2. 进入解压目录。Windows 运行 `py -3 -I -S -B Environment.pyz gui`。有桌面的 Linux 可用 `python3 -I -S -B Environment.pyz gui`，本轮未验 Linux 图形界面。
3. 点「导入原件 / 续传 / 创建样例」，再点「新建合成样例」。输入尚不存在的目录名 raw，生成 1025 条模拟光照、表面温度、质量记录。生成器仅用于演示，来源摘要应与下表 PIN 一致。已有资料请选择含 manifest.json 和 raw.jsonl 的目录，使用另行保管的可信摘要。
4. 归档选另一个空目录 store，默认「原文」。压缩会减少这批重复数据的占用，同时增加内存开销。不要把归档、索引或输出放进原件目录。点「导入 / 续传」。取消只保留已提交的完整页。重新打开后选同一来源、归档、摘要和存储方式，先核对进度再续传。
5. 显示完整后，点「打开已核验归档 → 查询」。分组和会话会自动带入。缺值和不知道什么时候可用的记录分别计数，两者可重叠。

## 二、查询和交接

1. 点「完整核验」检查全部归档页。点「另存检查点」，在资料目录外另存 pages.json，分开保管其摘要 KEY。已存在的文件不会被覆盖。
2. 填写分组 bench-a、会话 day1，选择 mass。采集起止为 2700、3300，可见截止为 3300，均为模拟毫秒且包含端点。只取届时已可用且有数值的记录，不补空值。每次最多 512 条，过多时缩小区间。
3. 「索引查询」返回 16 条质量记录，单位 g。五页从 0 开始编号，定位第 1 页。第 0 页、第 2 至 4 页本次未核实，即使它们发生等长损坏，预览也可能正常。「全读查询」不依赖索引。「完整核验」不检查原始目录。
4. 完成索引查询后点「核对原件并另存结果」，选 raw 和新文件 result.json。此步重建并核对索引、检查全部归档页、逐页核对原始记录并重新筛选。保持所有输入静止。分开保管 RESULT。文件按只读用途交接，程序不改操作系统权限。
5. 关闭并重新打开。选 store 和 pages.json，填 PIN、KEY、相同的六项查询条件和 RESULT。点「重开并复验结果」，选择 raw 和 result.json。只有完整重算逐字节一致才显示「复验通过」。接收方需要原件、归档、索引和独立摘要，单份结果不能替代证据。
6. 若显示 unknown，请停止交接，核对路径、版本、组、会话和可信摘要。不要用来件重算值替换可信记录。索引损坏可另存新检查点并比较旧摘要。只有与可信记录一致才能继续复验旧结果。

## 三、恢复和保留

- 未完成表示尾部缺页且缺少旧证据。提供已保存的检查点可帮助确认截断。临时文件不计为已提交记录，工具不会擅自清理。
- 中间缺页、截断、损坏时保留原目录。在「从原件恢复到新目录」里选择独立核对过的 raw 与一个不存在的新目录名。仅使用原件另建原文副本。失败时可能留下不完整新目录，另行核对或用匹配原件续传。
- 成功信息显示新位置和核验行数。当前浏览位置仍为旧目录。请手动切换至新目录，清除旧检查点及其摘要，完整核验并另存新检查点。压缩档转为原文会改变索引，不得将新凭据套在旧结果上。
- 便携版无需卸载程序。移除程序时仅处理单独的程序目录，保留 raw、store、检查点、结果及可信摘要。无物理断电、恶意文件系统、设备或外部导入器保证。

## Four independent checks / 固定样例

| Name | SHA-256 |
|---|---|
| Environment.pyz | e06672f5a2dae4c02c8cd0dd3871be1bca0ad1d2a179366d0bfcc716d83859e3 |
| PIN | 5044c90560db08b7d13bb7cbf5c535079d2144d6c4d88724f6d0152a40890367 |
| KEY | c1b381d00d7ffaa8d24b2829cfbe7bb88272d4cd8af5e1e156dc99720deb9a05 |
| RESULT | 8ef2a2f06c72d3dae1b9534249239168585d74bb6689aa1f8f9029aeffb96da4 |

## Offline CLI acceptance

Extract in a clean folder, verify the portable app against a trusted external copy of its digest, and use fresh paths. Substitute the three fixture pins above. Windows uses py -3 instead of python3. The trial copies the app to its own portable slot, validates the embedded component list, then exercises the installed entry point. Use --tk only with a desktop. Keep test output outside the original dataset.

```sh
python3 -I -S -B environment_install_trial.py Environment.pyz e06672f5a2dae4c02c8cd0dd3871be1bca0ad1d2a179366d0bfcc716d83859e3 clean-test
python3 -I -S -B Environment.pyz sample raw 1025
python3 -I -S -B Environment.pyz import store PIN raw plain
python3 -I -S -B Environment.pyz inspect store PIN --save pages.json
python3 -I -S -B Environment.pyz query store PIN bench-a day1 mass 2700 3300 3300 --index pages.json KEY
python3 -I -S -B Environment.pyz save store PIN raw pages.json KEY bench-a day1 mass 2700 3300 3300 result.json
python3 -I -S -B Environment.pyz verify store PIN raw pages.json KEY bench-a day1 mass 2700 3300 3300 result.json --expected RESULT
python3 -I -S -B Environment.pyz restore store PIN raw recovered
```

The installed fixture must return the 1623-byte K59 result, reject altered archive pages outside the preview and rebuild only to a fresh location. Full verification checks the entire original dataset. Only the preview uses selective integrity checking. Never rely on a preview as evidence of whole-archive integrity.

## Local development evidence

Two identical portable builds. Windows CLI and mapped Tk from the installed app with controlled file dialog returns, and Ubuntu WSL CLI on a Windows mount passed. Independent Ubuntu CLI, native file dialogs, Linux GUI and ARM remain unverified. No hosted CI was invoked. K57 accepted an archive nested inside raw. The first integrated build blocked that but allowed a checkpoint in a different raw directory. The final build rejects both before writing. Direct parent markers protect known dataset roots. Avoid all nested destinations and use trusted local directories. The final Windows build also read earlier K57 plain and compressed stores and K58 indexes, rejected eight foreign formats and preserved hashes for 376 historical files. Both systems reopened prior K59 results.
