# K48 · Rove RN1 → Kinet / 只读历史差异矩阵

Evidence frozen before implementation. [Observation SDK v1 Preview 1](https://github.com/Zeruik/rove-runtime/releases/tag/sdk-observation-v1-preview.1), commit [a2879af](https://github.com/Zeruik/rove-runtime/tree/a2879af0cbbb573f1c690a9729e4509ef0be154c), [acceptance rows](https://github.com/Zeruik/rove-runtime/blob/a2879af0cbbb573f1c690a9729e4509ef0be154c/evidence/observation-preview1.jsonl), [synthetic publisher](https://github.com/Zeruik/rove-runtime/blob/a2879af0cbbb573f1c690a9729e4509ef0be154c/examples/room_observe.cpp). Source preview by TechABJ, MIT. No Rove runtime, SDK code or binary bundled or executed. The Kinet adapter is an independent implementation.

| Preview 1 evidence | Kinet interpretation | Missing or excluded |
|---|---|---|
| Sealed RN1-HISTORY, ASCII LF, source lab | One finite history with exact file and body SHA-256 | No publisher identity, authorization or topic discovery |
| Kind 1 mC, kind 2 m%RH | Retain integer and scale by 1/1000 into Cel or %RH | No kind 3 batch, no inference of room, person or group |
| Per-kind contiguous sequence from 1 | Preserve order and original sequence | No repaired gaps or restart stitching |
| Capture and nondecreasing visible in one sim_ns epoch | Exact decimal strings, no floating point or rounding to ms | No host time, no synchronization to a second archive |
| Visible minus capture ≥ 8,000,000 ns | Source age outside this lesson's exclusive budget | Under budget does not imply timely dequeuing |
| Archive END digest | SHA-256 over raw data lines including LF | Distinct from whole-file digest, no processing receipt |
| No consumer evidence | Delivery, predictor availability and completion remain null | No 0.11 received_ms, available_ms, confirmed_ms or 0.12 ledger, no causal features |

公开 ZIP SHA-256 为 `55f9820509c91dfe27dd14aa1ed3873bd2cb000157d22a8527f82d683d4cfebc`。包中有合成发布器和验收约定，未提供原始 .rn1 附件。按公开数值和封档格式独立重建 389 字节，整档摘要与上游 Windows、Linux 验收的 new_archive 相同。未编译或运行上游程序。该证据仅适用于固定预览，不能推广至 ROS、实时会话或任意归档。

- File SHA-256 `820140ad08a68bb65303e1c8e534ce2c4f1b073e752c6c46e4abab645aa2810f`
- Body SHA-256 `5c1b1d10530eba14e2b1d10729cdd8e458f42379bf6a2080b3a2fc847fcda7aa`

The published slow-reader experiment had one unknown callback, four overflows, one cleared item and five recoverable history rows. Its live outcomes cannot be reconstructed from these nine archived measurements. No retries or synthetic receipts.

## Offline review / 离线检查

Development tools from this checkout only. Use Python 3.11+ and optionally Node 22 or a local Web Crypto browser. No package install. Run from the Kinet root with fresh output paths.

```sh
python -I -S -B tools/rn_history.py demo room
python -I -S -B tools/rn_history.py import room/room.rn1 820140ad08a68bb65303e1c8e534ce2c4f1b073e752c6c46e4abab645aa2810f room/history.json
python -I -S -B tools/rn_history.py verify room/room.rn1 - room/history.json --body-sha256 5c1b1d10530eba14e2b1d10729cdd8e458f42379bf6a2080b3a2fc847fcda7aa
node tools/rn_history.mjs room/room.rn1 820140ad08a68bb65303e1c8e534ce2c4f1b073e752c6c46e4abab645aa2810f room/history.json
python -I -S -B tools/rn_history_trial.py trial
```

打开 room/review.html，选择 room.rn1，点击「填入公开九条样例摘要」，校验后导出历史报告。其他合成文件需提供独立可信的摘要。如仅有 SDK finish() 的 sha256，改选「数据行」后再输入。命令行用连字符占位并提供 --body-sha256，Node 复算时将最后一个参数设为 body 并使用数据行摘要。不可把档内 END 复制为独立信任依据。切换文件或摘要会清除上次结果。请保存原档，导入不会修改原件。

Only ASCII lab kinds 1 and 2, one to 2,048 rows, 256 KiB maximum and 128 bytes per line including LF. Require an independent whole-file pin, body pin or both. No provisional output on failure. Recomputed history reports use kinet.rn1-history/1. Original integer units and exact three-decimal conversions coexist. Timestamps are strings up to 2^63−1. Use the original archive with the report to audit row numbers. A coherent self-seal cannot identify a producer. The adapter accepts a strict subset of RN1, so it cannot distinguish equally encoded historical producers by bytes alone.

The fixed sample has 6 temperatures and 3 humidity values. Temperature #4 (21.300 Cel) has capture 30000000 and source visibility 38000000 ns. The 8 ms assessment belongs only to this exercise. All nine delivery outcomes stay unknown and zero causal features are produced. No climate CSV, delivery ledger or predictor input is generated. For reproducibility, optional tools/rn_history_legacy.py accepts a cache of verified Kinet releases, the review directory and a new scratch directory.

No Kinet release includes this development adapter yet. No Rove runtime, ROS, H5 client, live delivery or physical device tests are claimed.
