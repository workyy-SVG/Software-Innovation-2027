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

## 扩大训练与独立评测

在上一版 mathwriting.pt 及上述环境就绪后运行。保留上一版权重供配对比较。

~~~powershell
$py = '..\.mathgpu\Scripts\python.exe'
& $py prepare_formula.py --expanded --count 36000
& $py train_formula.py train --expanded --count 36000 --epochs 2 --batch 16
& $py train_formula.py score --expanded
& $py train_formula.py read --expanded --source .\expression.inkml
~~~

准备程序并行转换轨迹，对编号一致且图像存在的已有缓存直接复用。按官方归档顺序使用前 36,000 条 train、前 512 条 valid。test 中跳过上次评测的前 100 条，固定取第 101 至 1,100 条。按样本文件名校验不重复，未额外验证书写者身份。模型选择仅使用验证损失。

扩展训练从上一版权重开始，编码器和解码器峰值学习率分别为 1.2e-5、6e-6。每批约 65% 的样本随机施加缩放、平移、倾斜、轻微旋转及笔画加粗。每轮从复杂公式中不放回抽样，追加最多训练集大小的六分之一。复杂公式定义为满足下列任一条件的样本。

- 分词后至少 25 个符号。
- 分式、根号、上标和下标标记总计至少 3 个。
- 含积分、二重积分、求和、连乘、极限或环境起始命令。

增强和额外采样只在训练时使用。每 250 步保存一次 mathwriting-expanded.resume.pt。中断后在相同训练命令末尾添加 --resume，保持缓存、初始权重、训练参数和已保存的最佳权重不变。最终选用的权重单独存放在同级 mfr/mathwriting-expanded.pt。score 按顺序报告上一版和扩展版在相同样本上的表现。

### 扩展实验结果

两条训练样本超过长度限制，实际使用 35,998 条，其中复杂公式 18,047 条。每轮额外抽取 5,999 条复杂公式。每批 16 条，共两轮 5,250 次参数更新。验证损失由 0.18616 降到 0.15439、0.15141，选择第二轮。

| 独立测试范围 | 上一版 | 扩展版 |
| --- | ---: | ---: |
| 全部 1,000 条 | 419（41.9%） | 474（47.4%） |
| 其中复杂公式 363 条 | 133（36.6%） | 156（43.0%） |

两版均无空输出。这里比较的是组合改动的效果，无法单独归因于增强或专项采样。公开测试子集的结果不代表真实学生笔迹上的准确率。
