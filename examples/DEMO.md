# Kinet 0.10.0 · Synthetic demo / 合成演示

Keep all nine JSON/CSV artifacts and their SHA256SUMS together. The files
describe only synthetic motion. The default generator uses seed 42, ten
independent six-second sequences, a 20 Hz causal grid and a 200 ms horizon.

请将九份 JSON/CSV 文件与 SHA256SUMS 保存在同一目录。数据完全由程序生成。
默认种子为 42，包含十条独立的六秒序列。因果对齐为 20 Hz，预测时长为 200 毫秒。

With this directory as the working directory and the application in its parent,
run the following. 在当前目录运行以下命令，假定程序位于上一级目录。

    python ../kinet.pyz verify .
    python ../kinet.pyz desktop recording.json
    python ../kinet.pyz infer bundle.json window.json

Open the Labels tab to load labels.json. The interval identifies the first
held-out inference window. Compare prediction.json to the returned vector.
训练示例的输入仅含历史和当前观测。打开标注面板，导入 labels.json 查看第一个
留出推理窗口。可将输出与 prediction.json 中的预测向量比较。

Copyright (c) 2026 TechABJ · zeruik@qq.com · MIT · see LICENSE.
