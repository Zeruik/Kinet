# K54 · 台面数据交接 / Tabletop research cut v1

离线开发样例。仅使用自造合成台面照度、物体表面温度和质量，未拟合模型。未接入其他项目，也没有验证第三方导入器。历史文件不得作为因果输入，撤回表示该会话的证据状态，不表示法律授权。禁止从内容摘要推断身份或权限。

## Producer and consumer

K42 already restricts clock anchors by confirmation time. K46 replays human review choices and separates features.jsonl from retrospective.json. The 0.10 research exchange fixes a different world_xy IMU and vision profile. This adapter reuses the [Desk workbench](DESK-WORKBENCH.md) for the producer. Neither existing retrospective reports nor older feature files are accepted as the new exchange. No conversions on rejection.

```text
python -I -S -B tools/desk_dataset.py demo lab
python -I -S -B tools/desk_dataset.py causal lab 4f50fcd79d9df6b8a47528f3317918974f800d2db73c3ff3ee2cbf2fba81dea4 3000 cut.json
python -I -S -B tools/desk_dataset.py history lab 4f50fcd79d9df6b8a47528f3317918974f800d2db73c3ff3ee2cbf2fba81dea4 3000 retrospective.json
python -I -S -B tools/desk_dataset.py verify cut.json 2f38778c3437fbd0f83644d37975a4d07988610e20a2be47f0402dc0a6368361
node tools/desk_dataset.mjs cut.json 2f38778c3437fbd0f83644d37975a4d07988610e20a2be47f0402dc0a6368361
python -I -S -B tools/desk_dataset.py gui
```

原件目录选 lab，输入独立保留的 sources.json 摘要和截止毫秒 3000，点击「复验原件」。确认每个会话的分区、证据状态及空窗后，为因果切片和事后报告分别选择新文件名。下方只读框显示刚保存文件的摘要。仅向因果接收端提供切片和独立可信渠道的切片摘要。接收者点「接收文件」，输入该摘要，再点「仅验收因果文件」。事后报告即使改名并重新计算摘要也会被拒绝。示例摘要仅用于复现。

## Contract

All three formats use sorted-key compact ASCII JSON with a single trailing LF, exact integers and closed fields. Up to 4 MiB per output. No embedded models, actions or executable content. Independently pin every transmitted cut. Sample generation scripts choices for this exercise only.

1. **kinet.tabletop-sources/1** binds 2–16 sessions. Each entry names a direct child folder by session and supplies clock_sha256, ledger_sha256, group, split, known_ms and withdrawn_ms. Use one synthetic bench identifier per related group, even across sessions. Keep the group roster independent of outcomes. The producer verifies the Desk clocks, plan, streams, proofs and completed review chain, rejects duplicate raw plans and preserves the prior locked choices. Canonical Desk row and proof bytes are required for included samples. Unknown and withdrawn evidence never contributes values.
2. **kinet.tabletop-causal/1** contains policy desk-clock/1+review/1+group-cut/1, cut_ms and sessions. Each session carries session, group, split, known_ms, withdrawn_ms and frames. One group has exactly one development or holdout partition. Both partitions must be present. Identical canonical row hashes across partitions are conservatively refused, even if genuinely coincident measurements could explain them. This cannot detect all relabeled or near-duplicate data.
3. **kinet.tabletop-history/1** binds source_sha256 and causal_sha256. It contains the full records, clock definitions, reviewed status, ledger references and refusal reasons, including facts after the cutoff. Store it separately. The history command intentionally includes the entire recording. It does not supply a predictor input.

### Data-only consumer

Read a cut without the raw directory or any retrospective report. The Node reader uses only built-in libraries and the local desk_projection.mjs module. Python independently uses the Desk clock engine. Check the independent SHA-256 before decoding. Reject unknown versions and fields. Enumerate sessions and frames, preserving group and split. Include empty frames in the denominator.

- Windows are contiguous one-second intervals, at most 64. Frame fields are decision_ms, status and items. Evidence is active from known_ms inclusive until withdrawn_ms exclusive. Unknown status and withdrawn status require empty items. Group membership is static. Future status times are null in earlier cuts. Later withdrawal preserves former windows as historical decisions and never grants permission for further use.
- Each item contains row, proof, anchors, tick_unit, ppm and capture_us. The row carries source, epoch, seq, tick, unit, value, received_ms and available_ms. Source units are light/lx, mass/g and surface/mCel. The proof repeats source, epoch, seq, SHA-256 of the canonical row and confirmed_ms. Domain identity includes session, source and epoch. Device tick units are ms, cs or s. A source row occurs once per session.
- Each anchor carries source, epoch, tick, reference_us, error_us and confirmed_ms. Only preceding ticks confirmed by the decision are valid. Both readers independently intersect outward-rounded microsecond bounds, check shared anchor consistency and require the full capture interval inside the half-open window. Receipt must also occur inside the window, after the latest possible capture. Receipt ≤ actual availability ≤ confirmation ≤ decision. Equality at the decision is allowed for confirmation. The decision reference is elapsed milliseconds within one session.
- Whole-recording hashes and negative reasons stay out of the causal cut. The complete transport digest, roster, split and sequence gaps are audit metadata. Do not use them as model features. A verifier can check the supplied evidence and detect conflicts between records. It cannot independently prove omitted evidence, source completeness, group truth or authorization. For a prior decision request the corresponding cut, not the later history.

## Evidence and limitations

Windows local CLI, Python and Node readers, plus mapped Tk widgets with test paths substituted for native dialogs. Run `python -I -S -B tools/desk_dataset_trial.py checks --tk` in a fresh location. Omit --tk for CLI only. No public package or independent Linux GUI claim.

| 3000 ms cut | Eligible rows | Causal SHA-256 prefix | History SHA-256 prefix |
|---|---:|---|---|
| Mass epoch 1 anchor confirmed 3001 ms | 16 | 2f38778c3437fbd0 | a49a2cfb3e5d78b0 |
| Confirmed at 3000 ms | 18 | fa0706656fd61466 | 3fd82c47c4cae8ec |
| Confirmation unknown | 16 | 2f38778c3437fbd0 | f392ea7fe1892309 |
| Later values changed | 16 | 2f38778c3437fbd0 | 4e15cdb01f9f4ca9 |

Four sessions, three groups, 12 frames. One session loses evidence at 3000 ms and one remains unknown. The 5000 ms controls differ when later values change. First-pass row-only validation accepted one shared anchor with two different confirmation times, 1 and 2 ms. Both readers now reject that case and omission of an otherwise applicable shared anchor even after recomputing the interval. Each rejects 22 malformed cuts plus wrong pins, foreign formats and retrospective reports. Independent receiving here means consistency verification of a pinned cut, not external application support.
