<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/kinet-dark.svg">
  <img src="assets/kinet-light.svg" width="232" alt="Kinet">
</picture>

**[0.12.1 preview candidate · Read-only history](docs/HISTORY-PREFLIGHT.md)** · [Build](docs/BUILD.md) · [Upgrade and rollback](docs/RUNTIME.md). The links below retain the previous preview and stable downloads.

[Indoor K52-rc1 · standalone synthetic workbench / 独立合成观测工作台](docs/INDOOR-START.md) · [Verification / 验收](docs/INDOOR-CHECKS.md). This candidate does not upgrade the stable application.

**[0.12.0 candidate · Installed Desk](docs/DESK-SYSTEM.md)** · Review time evidence from three synthetic sources. Stable downloads below remain at 0.11.0.

**[Research exchange SDK](docs/SDK.md)** · Transfer two files and a separately trusted digest. [Inspect the three synthetic bundles](examples/exchange/) including a valid zero-match case.

[Pair IMU and vision with explicit thresholds](docs/SDK.md#cross-rate-pairing--跨频率配对). Compare coverage and worst-case capture gaps on the same 24 synthetic windows.


[Offline climate observations](docs/OBSERVATIONS.md) · Import a CSV, map clocks and units, inspect gaps and reopen a report against the original CSV. Use the application for this workflow. The research SDK accepts only planar acceleration and vision coordinates.

**Kinet 0.11.0** · Offline multimodal robotics data and learning runtime · [简体中文](README.zh-CN.md)

[Download](https://github.com/Zeruik/Kinet/releases/tag/v0.11.0) · [Walkthrough](docs/GUIDE.md) · [Open examples](examples/) · [Validation](docs/VALIDATION.md) · [Roadmap](docs/MASTER-PLAN.md)

[Download the separate Python and Node SDK](https://github.com/Zeruik/Kinet/releases/download/v0.11.0/kinet-0.11.0-sdk.zip) · [Run four offline windows and resume after a gap](docs/SDK.md)

[Recover a historical decision](docs/CLOCK-RECOVERY.md) from sealed segments. Inspect the original evidence before resuming from a cache.

[Two-table visual latency lesson](docs/HANDOFF.md) · Compare capture, readiness and delivery using synthetic CSVs and the published reader.

[Cross-clock windows · 跨时钟交付窗口](docs/CLOCK-WINDOW.md)

[SenML JSON](docs/SENML.md) · Import temperature, relative humidity and acceleration. Export only measurements visible at a cutoff using a separately saved timing digest.
[Local delivery inbox](docs/INBOX.md) · [Batch streaming and cancellation](docs/INBOX-STREAM.md) · Save requests and reconcile lost replies before retrying.


[Replay by delivery time](docs/DELIVERY.md) with the incremental Python SDK or a sealed recording and a predictor log.

[Stream checkpoints and reconnect verification](docs/CHECKPOINTS.md) let producers confirm a prefix before idle and reconcile a stopped recording.

[Try the synthetic timing exercise](docs/QUALITY.md) to audit visibility, check grouped labels and verify three offline files.

[Archive storage](docs/COPY.md) shows free space and checks a synthetic copy before use. No files move automatically. [Fixed offline blocks](docs/LAYOUT.md) make layout independent of packing speed.

Kinet lets you ask which sensor readings were actually available at a given instant.
Load a recording, select an encoder, IMU, camera or battery sample, and inspect its
source clock, corrected timestamp and arrival time. Then train a small model on
whole trajectories and test its exported form against an independent reference.

[Project site](https://zeruik.github.io/Kinet/) · [0.2 walkthrough](docs/RUNTIME.md) · [Causal fixture](examples/causal.csv)

Use **Timing** to inspect what a clock estimator knew before each event. Compare the error bounds with the withheld fraction. The experiment is synthetic and separate from the open recording. Use **Dataset → Group settings** to prevent related episodes from crossing the train/test boundary.

![Timing trial during an anchor outage](docs/images/timing.png)

![Kinet playing a synthetic four-stream capture with a labelled interval](docs/images/replay-labeled.png)

### Get a working session

**Windows x64** — Download [the standalone archive](https://github.com/Zeruik/Kinet/releases/download/v0.11.0/kinet-0.11.0-windows-x64.zip).
Check it against [SHA256SUMS](https://github.com/Zeruik/Kinet/releases/download/v0.11.0/SHA256SUMS).
Extract the entire folder and open **Kinet-Desktop.exe**. The command line is
`Kinet.exe`. The archive includes Python. The original launchers are unsigned.

**Linux or Windows with CPython 3.11+** — Download the
[portable application](https://github.com/Zeruik/Kinet/releases/download/v0.11.0/kinet-0.11.0.pyz)
and verify its checksum. On Windows replace `python3` with `py -3`.

```sh
python3 -I -S -B kinet-0.11.0.pyz desktop
```

From a source checkout, the same workflow is available with no package install.

```sh
python3 -B -m kinet demo --out first-run
python3 -B -m kinet verify first-run
python3 -B -m kinet desktop first-run/recording.json
```

Use a new directory for every demo. The desktop uses a local browser and a private
loopback link printed in the terminal. Keep that link private. Export annotations
before choosing **Kinet → Stop session** or pressing Ctrl+C. For custom install
locations, command-line use and verified uninstallation see [Build & install](docs/BUILD.md).

### Follow the data

```mermaid
flowchart LR
    A[Asynchronous packets] --> B[Validate units, frames and clocks]
    B --> C[Correct capture time]
    C --> D[Gate by arrival time]
    C --> E[Timed event replay]
    D --> F[20 Hz causal frames]
    F --> G[Timeline and labels]
    F --> H[Split by whole sequence]
    H --> I[Train ridge residuals]
    H --> J[Held-out evaluation]
    I --> J
    I --> K[Software model bundle]
    K --> L[Offline prediction]
```

The [Kinet/1 format](docs/FORMAT.md) accepts strict CSV and JSON. Timestamps are
integer nanoseconds. A later packet cannot rewrite an earlier model input.
Missing and stale values remain visible as gaps. Playback, inspection and labeling
work on single sequences. Learning requires at least two distinct, usable sequences.

| Try this | What to look for |
|---|---|
| Drag the time ruler to 2.050 s in S001 | The IMU sample has expired. Select the IMU name to inspect its age. |
| Press **L**, mark a range and export labels | The sidecar binds to the exact canonical capture digest. |
| Open **Dataset** | Inspect drift and flags, filter sequences and jump to an affected frame. |
| Choose **Learning → Train & evaluate** | Compare held-out 2D displacement errors with constant velocity. |
| Open **Deployment** | Run a five-frame window, export the affine model and load it again offline. |

![Held-out evaluation of the synthetic example](docs/images/learning.png)

### What the example demonstrates

The default seed 42 capture has 8,020 events, 1,210 aligned frames and ten
independent synthetic trajectories. S005 and S006 are held out. Five causal
frames predict displacement 200 ms ahead. Scaling and coefficients use the
757 training windows only. Both methods are scored on the same 187 test windows.

| Method | RMSE | Mean Euclidean error |
|---|---:|---:|
| Constant velocity | 45.014 mm | 43.139 mm |
| Temporal ridge model | 1.237 mm | 1.089 mm |

These numbers describe this fixture only. A two-sequence, one-second test also
produced a worse result than constant velocity. See [method and counterexamples](docs/LEARNING.md),
[the exact input contract](docs/LEARNING.md) and [the downloadable demo](https://github.com/Zeruik/Kinet/releases/download/v0.11.0/kinet-0.11.0-demo.zip).

### Scope and evidence

- Windows x64 and Ubuntu x86-64 software paths have been exercised. The workbench
  uses Canvas 2D. The CPU reference implementation has no GPU requirement.
- This version uses bounded, in-memory captures. File input is limited to 16 MiB.
  The standalone [figure-eight CSV generator](examples/) does not require Kinet.
- No devices are discovered, read or controlled. ROS transport, board deployment,
  macOS, mobile and ARM64 remain outside the verified scope. See the
  [platform matrix](docs/PLATFORMS.md), [streaming design](docs/STREAMING.md) and
  [graphics assessment](docs/GRAPHICS.md).
- [Known issues and evidence](docs/VALIDATION.md) · [Security](SECURITY.md) ·
  [Software bill of materials](SBOM.md) · [Change history](CHANGELOG.md).

**© 2026 TechABJ** · [zeruik@qq.com](mailto:zeruik@qq.com).
The independent examples and synthetic demo archive use the [MIT License](examples/LICENSE).
Other original materials have [separate terms](LICENSE).
[Third-party notices](NOTICE) remain in force.
