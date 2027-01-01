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

## 工作台公式确认

正式采集版本在「完成回顾」后的回放区提供「识别手写公式」。它使用整题最终画面，与当前回放进度无关。多行解答请逐行框选，点「识别选区」，选择最多四个候选之一，或在 LaTeX 输入框中修改后预览。点「确认公式」后可再次编辑或移除，每题最多 20 条。完成所有片段标注并看到同步成功提示后再退出。跳过识别不影响采集。

- 电脑端通过同级 .mathgpu/Scripts/python.exe 延迟启动 GPU 进程，使用同级 mfr 下的 tokenizer.json、基础 ONNX 文件和 mathwriting-extended.pt。安装与训练步骤见 TRAINING.md。部署新代码后需重启正式服务并重新配对。
- 配对设备通过 HTTPS 向 /formula 发送 384×384 的灰度选区，推理进程通过本地管道通信。识别图片不另存文件。GPU 忙或模型不可用时可稍后重试，也可直接输入。预览使用本地 KaTeX 0.19.8 的 MathML 输出，许可证见 licenses/katex.txt。
- 确认内容随最终标注写入同一答题记录的 attempt.formulas。每项保存相对整页的归一化矩形 box（左、上、右、下）、候选 candidates、最终 latex、模型 model 和来源 source。最终值与候选之一相同记为 candidate，否则为 manual。未调用模型时 model 为空。回放页显示确认结果，旧记录无需迁移。原始笔迹不因修改公式而改变。
- 仅做格式预览，不判断数学对错。确认内容属于学生反馈，进入训练前仍需授权与复核。

在已配置的电脑上运行以下隔离测试，使用临时数据库和模拟触控笔迹。

~~~powershell
$env:TEST_MODE='workspace'
$env:TEST_FORMULA='1'
..\.venv\Scripts\python -X utf8 test_flow.py
~~~
