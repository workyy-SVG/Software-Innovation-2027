# 在 RTX 4060 上微调手写公式识别模型

本流程使用独立 Python 环境。仅使用 MathWriting 2024 官方归档和本地 Pix2Text-MFR 模型。权重、缓存、归档都位于仓库外，采集服务与原 ONNX 识别入口保持独立。

## 重现步骤

在仓库根目录运行 PowerShell。已完成环境与缓存准备时，可以直接从 score 或 read 开始。

~~~powershell
uv venv --python 3.12 ..\.mathgpu
$py = '..\.mathgpu\Scripts\python.exe'
uv pip install --python $py torch==2.7.1 --index-url https://download.pytorch.org/whl/cu128
uv pip install --python $py -r requirements-gpu.txt
& $py formula_ocr.py --download
& $py prepare_formula.py --count 12000
& $py train_formula.py check
& $py train_formula.py train --count 12000 --epochs 3 --batch 16
& $py train_formula.py score
& $py train_formula.py read --source .\expression.inkml
& $py -m unittest test_formula test_training
~~~

- 准备阶段读取同级 InkMind_Data/mathwriting-2024.tgz，按归档顺序分别取得 train、valid 和 test，检查样本文件名重复。把轨迹渲染成 384×384 灰度图，标注单独存放在同级 mfr 下。重新运行会覆盖对应缓存，请使用一致的 count。
- 转换阶段恢复 DeiT 编码器和 TrOCR 解码器参数，严格检查参数名和形状，在固定随机输入上对比 ONNX 和 PyTorch 的隐藏状态与输出分数。模型版本和文件摘要见 formula_ocr.py。
- 训练使用 BF16 混合精度、AdamW、OneCycleLR，编码器和解码器的峰值学习率分别为 2e-5 和 1e-5。随机种子 42，GPU 运算可能有细微差异。标签超过 126 个子词的训练样本跳过。每轮计算验证集非填充位置的平均交叉熵，只有优于初始模型及之前轮次时才覆盖同级 mfr/mathwriting.pt。
- score 在同一批 100 道公开题上依次测试原始模型和最佳权重。贪心解码最多 128 步，未结束视为失败。沿用 evaluate_formula.py 的整式分词匹配规则。公式参考标签只参与评分。
- read 支持单公式 MathWriting InkML 或单公式工作台 JSON。输出仅供复核。模型未接入正式采集服务。原始 ONNX 的 CPU 推理仍使用 formula_ocr.py。

## 本次实验

RTX 4060 Laptop GPU，12,000 条训练样本全部参与，共 2,250 次参数更新。256 条验证样本上的平均损失从 2.07866 依次降至 0.21198、0.18784、0.18684，选取第 3 轮。

与上次评测的 100 条 MathWriting test 样本逐条核对编号，三组样本编号互不重叠。GPU 上原模型整式匹配 13 条，微调后 41 条，均无空输出。提升 28 个百分点。该结果只描述这批样本，不能直接推断完整测试集或实际学生的表现。
