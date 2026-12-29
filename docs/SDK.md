# Kinet 0.8.0 · Offline consumer SDK / 离线消费者

Check the SDK ZIP against the published SHA256SUMS before extraction. Extract into an empty folder. Use a trusted CPython 3.11+ with SQLite and Node.js 22+ on PATH. No npm, pip, network or administrator access is needed to run the kit. The Windows desktop runtime is separate. Replace python with python3 on Linux or py -3 on Windows where appropriate.

下载独立 SDK 压缩包，先核对发布页的 SHA-256，再解压到空目录。使用本机已有的 Python 3.11+（含 SQLite）及 Node.js 22+。以下命令从解压目录运行，数据库保存在旁边的独立目录。示例仅使用四个 0.7.0 合成检查点。未授权采集真实数据。

    python -I -S -B sdk_demo.py ../trial-results --through 3
    python -I -S -B sdk_demo.py ../trial-results --resume

The first run commits three results. The third is a gap with two null counters. The second run rechecks the first three without saving twice, then saves IMU 103 and vision 12. If interrupted, keep the database and use --resume. Remove the extracted software directory only after closing the processes. Keep the separate data directory, original archives, proofs and trusted pins.

第一次运行到空窗，第二次校验前三份结果后恢复，第四窗出现新数据。重复执行不会追加同一结果。更换软件时解压到新目录，验证输出后再切换，保留旧目录和数据库备份。不要将备份与新数据库交替写入。卸载仅移除程序目录，结果默认保留。

### Inspect one decision / 单窗操作

Use an unused store. The digest below belongs only to cut-1.json.

    python -I -S -B consumer.py init ../one-cut
    python -I -S -B consumer.py verify ../one-cut cut-1.json a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf
    python -I -S -B consumer.py lookup ../one-cut 1 a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf
    python -I -S -B consumer.py apply ../one-cut cut-1.json a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf
    python -I -S -B consumer.py audit ../one-cut cut-1.json a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf
    node replay.mjs --advance cut-1.json a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf corridor first pose trial-host 0 3200000000

verified means computed only. lookup before commit returns unknown. A lost reply also leaves the caller uncertain. Query by index and independently trusted checkpoint digest, then audit saved results. Retry identical input when no row is found. duplicate suppresses another write. conflict requires checking the chain. Exit 2 indicates an error. Preserve all originals and investigate before retrying.

已验证不代表已保存。无回执先查询，查到已保存再独立复算。相同输入可重试，冲突需核对输入链，遇损坏保留原档。结果和恢复游标只在同一本地 SQLite 事务内提交。不能据此判断外部系统操作、数据库整体回退或物理断电后的状态。

Only world_xy IMU acceleration and vision coordinates are supported. Unknown evidence is excluded. Each cut uses an exact reference decision and conservative clock bounds. Never use capture or receipt alone as feature availability. A digest must come from an independently trusted producer. For custom integrations see the [protocol](https://github.com/Zeruik/Kinet/blob/v0.8.0/docs/REPLAY-SEQUENCE.md) and [storage guide](https://github.com/Zeruik/Kinet/blob/v0.8.0/docs/LOCAL-CONSUMER.md). In the ZIP, omit the tools/ prefix in those examples.
