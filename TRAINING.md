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

## 72,000 条样本的续训与多候选识别

以 mathwriting-expanded.pt 为起点。先分析原模型在验证集上的差异，再准备扩展缓存、训练和评测。

~~~powershell
$py = '..\.mathgpu\Scripts\python.exe'
& $py train_formula.py analyze --extended
& $py prepare_formula.py --extended --count 72000
& $py train_formula.py train --extended --count 72000 --epochs 1 --batch 16
& $py train_formula.py score --extended
& $py train_formula.py read --extended --beam --source .\expression.inkml
& $py -m unittest test_decode test_training test_formula
~~~

本次在 512 条验证样本中，上一版贪心解码完全匹配 284 条。按分词后的差异片段统计，18 条仅涉及大小写替换，60 条涉及其他单符号替换，24 条有一个其他差异片段，126 条有多个差异片段。常见混淆包括希腊字母与形似拉丁字母、上下标和分组边界。这是输出差异统计，无法单独确定笔迹或模型的因果影响。

实际参与训练 71,995 条，5 条超过长度限制。36,003 条符合复杂公式规则，额外复训其中 11,999 条。沿用扩展版的增强和学习率，一轮共 5,250 次参数更新。本次关机后在同一训练命令后加 --resume，从第 750 步继续。断点为 mathwriting-extended.resume.pt，验证损失改善时另存 mathwriting-extended.pt。恢复时保持原模型、缓存和参数不变。

使用官方 test 按归档顺序第 1,101 至 2,100 条，跳过此前的所有测试样本。按样本编号去重，未验证书写者身份。两版模型都评测贪心解码和宽度 4 的束搜索。候选按模型分数排序，优先保留花括号配对完整的结果，规范化去重后最多返回 4 条。不会用答案选择首选结果。

原始整式指标沿用分词匹配。规范化统一少数命令别名、分式样式、单个字母或数字的上下标分组，保留大小写和符号差异，不做代数等价推断。候选覆盖率指至少一条候选经规范化后匹配，仅反映供人工挑选时的可能性。

### 续训结果

验证损失从 0.15141 下降至 0.13748。下表为相同的 1,000 条新测试样本，其中 374 条满足复杂公式规则。

| 模型 | 贪心整式匹配 | 四候选首选整式匹配 | 复杂公式首选匹配 | 四候选覆盖 |
|---|---:|---:|---:|---:|
| 上一版 | 486 | 501 | 167 / 374 | 701 |
| 续训版 | 522 | 544 | 184 / 374 | 724 |

四组首选输出均无空结果，规范化前后整式匹配数相同。按贪心解码比较，续训提高 3.6 个百分点。续训版改用束搜索后再提高 2.2 个百分点。仍有 456 条首选与参考答案不匹配，输出需要复核。
