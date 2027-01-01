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

## 答题前查看公式

进入高数题的手写页后，题目旁的「查看公式」可在第一笔前或书写过程中打开。60 道题按题号对应 references.json 的标题、通用公式和使用说明，不显示本题解答。可跳过，也可重复打开，不消耗分步提示次数。

每次打开记录 formula_view 事件，包含题号、时间和是否尚未落笔。管理页显示次数和首次查看阶段。清洗后的题目摘要和分段特征使用 formula_views 统计各自时间范围内的次数。旧版本没有这个入口，历史记录中的零次不能解释为主动跳过。

## 答题后识别手写公式

正式采集版本在「完成回顾」后的回放区提供「识别手写公式」。它使用整题最终画面，与当前回放进度无关。多行解答请逐行框选，点「识别选区」，从最多四个候选中选一项，直接点按公式中的错误位置，用退格和数学键盘改写。点「分数」后输入分子，点「下一格」再输入分母。也可以「清空重写」。需要源码时再展开高级输入。点「确认公式」后可再次编辑或移除，每题最多 20 条。完成所有片段标注并看到同步成功提示后再退出。跳过识别不影响采集。

- 电脑端通过同级 .mathgpu/Scripts/python.exe 延迟启动 GPU 进程，使用同级 mfr 下的 tokenizer.json、基础 ONNX 文件和 mathwriting-extended.pt。安装与训练步骤见 TRAINING.md。部署新代码后需重启正式服务并重新配对。
- 配对设备通过 HTTPS 向 /formula 发送 384×384 的灰度选区，推理进程通过本地管道通信。识别图片不另存文件。GPU 忙或模型不可用时可稍后重试，也可直接输入。预览使用本地 KaTeX 0.19.8 的 MathML 输出，许可证见 licenses/katex.txt。
- 已确认内容写入同一答题记录的 attempt.formulas。每项保存相对整页的归一化矩形 box（左、上、右、下）、候选 candidates、最终 latex、模型 model 和来源 source。最终值与格式修复后的候选之一相同记为 candidate，否则为 manual。未调用模型时 model 为空。回放页显示确认结果，旧记录无需迁移。原始笔迹不因修改公式而改变。
- 可视化编辑器采用本地 MathLive 0.112.1（licenses/mathlive.txt），复用项目字体。修复已知环境名的分词空格，例如将 \begin { m a t r i x } 还原为 \begin{matrix}，保留原始候选。无法渲染的内容仍可保存为草稿。
- 模型返回候选后即请求保存，输入停止约 350 毫秒后自动同步。收起编辑框仍可点「继续纠错」。同一题同时保留一份未确认草稿 attempt.formula_draft，可包含未选择的候选或不完整的纠错文本。确认后草稿转入已确认列表，移入历史后保留上次确认的内容。重新识别前会提示替换旧候选。
- 清空重写、替换候选、重新识别、移出草稿或已确认公式时保留最近 8 份历史快照（attempt.formula_history）。点「找回历史草稿」可在当前题回顾阶段恢复为待确认草稿。历史与候选保存在同一条记录，电脑端回放可展开查看。它们不是训练标签。旧版已经丢失的内容无法回填。
- 电脑端 /formula-draft 按会话和题目记录编号定位回顾中的记录，用 formula_revision 拒绝过期写入。完成提交后禁止迟到草稿覆盖。提交标注前如仍有草稿，会提醒返回纠错或将草稿单独提交。电脑回放页可展开未确认草稿。草稿不能作为确认答案或训练标签。
- 未收到确认时自动重试。请保持原页面打开，看到「已自动保存到电脑 E 盘」后再离开。设备端不永久存储笔迹或草稿，刷新后不能自动恢复编辑现场。
- 仅做格式预览，不判断数学对错。确认内容属于学生反馈，进入训练前仍需授权与复核。

在已配置的电脑上运行以下隔离测试，使用临时数据库和模拟触控笔迹。

~~~powershell
$env:TEST_MODE='workspace'
$env:TEST_FORMULA='1'
..\.venv\Scripts\python -X utf8 test_flow.py
~~~
