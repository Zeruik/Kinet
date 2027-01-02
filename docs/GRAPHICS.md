# Kinet 0.12.1 preview · Graphics and compute / 图形与计算

[0.11.0 additions / 本版新增](OBSERVATIONS.md) · Earlier 0.1.0 evidence is retained below. / 历史结果按原版本保留。

TechABJ · Engineering review / 工程调研 · 2026-12-27

**Keep Canvas 2D and CPU inference.** Kinet has no graphics SDK dependency. The browser handles [Canvas drawing](https://html.spec.whatwg.org/multipage/canvas.html) and compositing. First test reusing plotted coordinates and unchanged previews. No GPU, power or native ARM64 benchmark was run for this review.

**保留 Canvas 2D 和 CPU 推理。** 浏览器负责栅格化与合成，Kinet 无需特定显卡。建议先测复用轨迹坐标和未变化的预览。本次调研未测 GPU、功耗或原生 ARM64 性能。

## Current evidence / 当前证据

| Scope / 范围 | Evidence / 依据 |
| --- | --- |
| Timing / 时间 | [Replay](../kinet/web/app.js) selects a 20 Hz tick by elapsed time. At 1× the interval is 50 ms. At 4×, 80 ticks/s exceed 60 Hz display capacity. Consecutive visible indices can skip. Pause and step to inspect each tick. [Browser callback timing](https://developer.mozilla.org/en-US/docs/Web/API/Window/requestAnimationFrame). / 回放按经过时间选帧，4 倍速时 60 Hz 屏幕无法逐帧显示。暂停后单步核对，显示跳帧与采集丢包分开统计。 |
| Payload / 数据量 | Each [Gray8 preview](../kinet/core.py) holds 32 × 24 = 768 bytes, 1,024 Base64 characters or 3,072 decoded RGBA8 bytes. At the [synthetic source](../kinet/synthetic.py)'s nominal 10 Hz, raw images alone total 7.5 KiB/s. / 每帧 768 字节，编码后 1,024 个字符。标称 10 Hz 的原图为 7.5 KiB/s，不含 JSON、对齐重复值及传输开销。 |
| Fidelity / 保真 | [Plots](../kinet/web/plots.js) use a 32 × 24 preview and cap plot pixel ratio at 2.5. Ice is a display-only colour map with channel clipping. [Learning](LEARNING.md) consumes the recorded centroid. / 图表像素比上限为 2.5。用 Gray8 核对像素，Ice 有通道截断，仅作显示。模型使用原始质心。 |
| Compute / 计算 | The [software adapter](../kinet/runtime.py) maps 14 features to two outputs. [CLI samples](BUILD.md) put warm prediction P95 around 0.12 ms on Windows and Ubuntu WSL2, repeating one window 200 times. / 同一窗口重复 200 次，已加载模型的单窗推理 P95 约 0.12 ms。浏览器绘制、传输、整机内存及能耗仍须单测。 |

## Vendor APIs and distribution / 厂商接口与分发

A centroid and a velocity pair cannot supply scene depth or per-pixel motion. Spatial sharpening can change apparent edges. Leave super-resolution and frame generation out of measurement views, exported observations and training. Reconsider only for a separate, explicitly labelled 3D simulation view.

质心和速度无法提供场景深度与逐像素运动矢量，空间锐化也会改变边缘观感。测量、导出和训练均保留原始信息。将来仅在独立标明的三维仿真视图中重新评估超分与插帧。

| Technology / 技术 | Integration / 接入事实 | Redistribution review / 分发核查 |
| --- | --- | --- |
| NVIDIA DLSS Super Resolution | [Streamline guide](https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuideDLSS.md) describes native Direct3D/Vulkan colour, depth and motion buffers. / 原生接口需要颜色、深度和运动矢量缓冲。 | [RTX SDK terms](https://github.com/NVIDIA/DLSS/blob/main/LICENSE.txt) restrict distribution to eligible embedded object code. Review branding, commercial pre-release notification and critical-use limits. / 核对目标代码、标识、商业发布前通知及关键用途限制。 |
| AMD FSR | [FSR 1](https://gpuopen.com/manuals/fidelityfx_sdk/techniques/super-resolution-spatial/) is spatial. [FSR 3.1](https://gpuopen.com/manuals/fidelityfx_sdk/techniques/super-resolution-upscaler/) uses frame history, depth and motion with D3D12/Vulkan. [FSR 4](https://gpuopen.com/manuals/fsr_sdk/) adds ML upscaling. / 区分空间锐化、时域重建与机器学习超分。 | Keep MIT notices for [FSR 2.2 source](https://github.com/GPUOpen-Effects/FidelityFX-FSR2/blob/master/LICENSE.txt). [SDK file terms](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/blob/main/docs/license.md) include binary-only redistribution and exceptions. / 按版本与文件保留声明，逐项查二进制许可。 |
| Intel XeSS-SR | [Developer guide](https://github.com/intel/xess/blob/main/doc/xess_sr_developer_guide_english.md) covers D3D11/12 and Vulkan. Requires jitter, colour and motion, plus depth for low-resolution vectors. / 需抖动偏移、颜色和运动矢量，低分辨率矢量路径还要求深度。 | [Intel license](https://github.com/intel/xess/blob/main/LICENSE.txt) covers unmodified binaries with terms and notices. Endorsement requires permission. / 保持二进制原样并附条款，禁止擅自使用厂商背书。 |

No vendor SDK ships here. Before adding one, pin the exact build and hash, check the shipped files and notices, update the SBOM and test offline installation, removal and fallback. Verify Linux and ARM64 binaries independently for each API.

本版不分发上述 SDK。接入前逐文件核实版本、摘要、许可和归属，更新软件物料清单，实测离线安装、移除与回退。支持 Vulkan 并不保证提供 Linux 或 ARM64 版本。

## Proposed platform checks / 待验平台

- **Windows x64 / ARM64** — Test native Python and browser builds separately. Record [x64 emulation](https://learn.microsoft.com/en-us/windows/arm/apps-on-arm-x86-emulation) separately. For larger models, compare [Windows ML](https://learn.microsoft.com/en-us/windows/ai/new-windows-ml/get-started) with CPU and [DirectML on DirectX 12](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html) where available. [Provider downloads](https://learn.microsoft.com/en-us/windows/ai/new-windows-ml/initialize-execution-providers) can change the system. Keep them outside the offline default. / 分别实测原生和模拟运行。大型模型再比较可用后端，默认不下载或安装系统组件。
- **Linux x64 / ARM64** — Verify native desktop display, driver and ABI separately from WSL. [Mesa](https://docs.mesa3d.org/) offers Vulkan, OpenGL and GLES paths including software rendering. [Arm Mali support](https://docs.mesa3d.org/drivers/panfrost.html) varies by GPU and driver. / 原生 Linux 图形栈和 ARM 板卡须单独验收。分别记录软件渲染、集显和独显，不能用 WSL 推断真机。
- **Optional inference / 可选推理** — For a future ONNX export, check [execution providers](https://onnxruntime.ai/docs/execution-providers/) for NVIDIA CUDA/TensorRT, AMD MIGraphX or Intel OpenVINO against each OS, architecture, driver and operator set. Kinet currently exports affine JSON. Keep a CPU fallback and report the actual device and any operators falling back to CPU. / 这些后端均未集成。保留 CPU 回退，记录实际执行设备和发生回退的算子。

## Small acceptance experiment / 小规模验收方案

**Proposed, unmeasured / 以下为建议，尚未测量。**

1. Replay synthetic seed 42, ten 6 s sequences. Warm once, then compare three paired foreground runs at 1× and 4×. Include a low-end integrated GPU or software renderer and a high-DPI display. Scrub, step, resize, switch palettes and recover from gaps. Record browser, resolution, refresh rate, effective pixel ratio and power mode. / 种子 42，10 条各 6 秒。以 1 倍和 4 倍速覆盖低端集显或软件渲染及高分屏。每个配置预热后交替运行基线和候选版各三次。测试拖动、逐帧、缩放、切换色板、缺帧和恢复。
2. Report per-run nearest-rank P50/P95 and worst case for tick deadline to draw submission, scrub to next animation callback, and end-to-end inference including copies and synchronization. Count skipped indices separately. Aim for foreground interaction P95 under 50 ms at 1×. A callback precedes repaint. Measure actual presentation separately where available. / 逐轮统计调度至提交、拖动至下次回调、含复制和同步的推理耗时。以 1 倍速前台 P95 在一个 50 ms 时隙内为首个交互目标，回调时间不能代表屏幕呈现时间。
3. Record CPU time, peak application and browser memory, GPU time and local/shared memory separately. One hypothetical 1920 × 1080 CSS-pixel RGBA8 surface costs about 7.9 MiB at 1× pixel ratio and 49.4 MiB at 2.5×. Native tools may expose [DXGI budgets](https://learn.microsoft.com/windows/win32/api/dxgi1_4/nf-dxgi1_4-idxgiadapter3-queryvideomemoryinfo) or [Vulkan heap estimates](https://docs.vulkan.org/refpages/latest/refpages/source/VK_EXT_memory_budget.html). With authorized [energy counters](https://docs.kernel.org/power/powercap/powercap.html), report scope, idle baseline and joules per replay. Mark unavailable readings as unknown. / 分开记录 CPU、GPU 耗时、进程与浏览器内存、独立和共享显存。单层像素估算不等于实测显存。能耗需注明测量域、空闲基线和每次回放焦耳数。无法测量时标为未知。
4. Scope caches to a recording digest and sequence. Key projected paths by viewport and previews by image ID and palette. Clear stale images. Ship only after repeated improvement beyond run-to-run variation, identical source hashes, gaps and labels, acceptable memory and energy costs, and agreement with reference predictions at a declared tolerance. / 按录制摘要和序列隔离坐标与预览缓存，过期图必须清空。仅当收益超过波动、原始数据和标注不变、推理误差在预设容差内，且内存和能耗代价可接受时才采用。
