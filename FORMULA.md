# 单个手写公式转 LaTeX

本地 CPU 推理模块，使用 [Pix2Text-MFR](https://huggingface.co/breezedeus/pix2text-mfr) 的 MIT 预训练 ONNX 权重。没有用 MathWriting 训练或微调。保留采集系统独立运行，识别结果仅供人工复核，不回写数据库。

在仓库根目录用 PowerShell 执行。首次安装需要联网，模型文件保存在仓库外的同级 mfr 目录，按固定版本和 SHA-256 校验。已有模型时推理和评测均可离线运行。

~~~powershell
uv venv --python 3.12 ..\.formula
uv pip install --python ..\.formula\Scripts\python.exe -r requirements-formula.txt
$py = '..\.formula\Scripts\python.exe'
& $py formula_ocr.py --download
& $py -m unittest test_formula
& $py formula_ocr.py .\expression.inkml
& $py formula_ocr.py .\expression.json
& $py -X utf8 evaluate_formula.py ..\InkMind_Data\mathwriting-2024.tgz --count 100
~~~

输入任选一个单公式文件。MathWriting InkML 读取 trace 的前两列坐标。工作台 JSON 读取 attempt.actions 或顶层 actions，按回放顺序处理 pen、erase、undo、redo 和 clear。请提供完整的单公式操作序列。没有自动分割多行解答或识别中文的功能。两种输入的笔宽处理不同，识别结果可能不同。

程序裁剪可见笔迹、留白后缩放到 384×384，按模型配置归一化，贪心解码至结束符，最多 128 个解码步骤。空白、空输出或超长会报错。输出为未经验证的 LaTeX 字符串，不应直接执行或用于自动评分。

## 基线评测

MathWriting 2024 官方 test 目录按压缩包顺序取前 100 条，不筛选难度。只将轨迹送入模型，normalizedLabel 仅供评分。按 LaTeX 命令和非空白字符分词，保留大小写、括号和命令差异。未生成结果也计入分母。

本机实测 100 条均输出，13 条整式匹配。常见错误包括大小写、相似字母与上下标。小样本结果不能代表完整测试集或学生设备准确率。建议后续用官方 train 微调、valid 调参，另留未参与开发的样本做最终评估。
