# 墨迹寻思 · 正式采集

## 扫码版工作台

扫码进入动态登录页，昵称仅在当前页面显示。游客同样需要在首次手写前确认匿名编号、授权单和知情同意。工作台提供三道例题、四种布局、查看推导和批量采集。点击返回工作台后，同一位参与者可以继续选题。换人时务必结束采集或退出登录。

确认结束书写后自动发送笔迹。管理端刷新后，零段标注的记录显示“笔迹已收 · 待标注”，可以回放。完成自评后再刷新，同一条记录会显示标注数量。导出时请根据 attempt.status 区分 review（仅笔迹）和 done（已标注）。尚未提交的书写、未同步的标注无法从电脑恢复。同步完成前保持平板原页打开。


## 现场操作

1. 电脑安装 Python 3.11 或以上，在仓库执行 python -m pip install -r requirements.txt。双击 start.cmd。默认取本机首个私网 IPv4，如选错，在仓库运行 python server.py 192.168.1.10（换成本机局域网地址）。无网卡时仅供本机试用。
2. 电脑自动打开管理页，关掉页面可重新打开 E:\软创大赛\InkMind_Student_Data\管理入口.html。只在可信、允许设备互访的局域网使用。电脑保持运行，若防火墙拦截，仅为该专用网络放行 TCP 8444。管理端口 8788 只绑定本机。
3. 让平板扫管理页二维码，使用新版浏览器。首次连接为本机自签 HTTPS，请核对电脑管理页与浏览器证书的 SHA-256 指纹。无法核对或设备不信任时，先请设备管理员配置可信证书再采集。不要分享配对地址、管理入口或 PEM 私钥。每次重启会更换配对码。不要用 GitHub Pages、index.html 或旧演示版录入真实数据。
4. 先做单题试采。告知用途、期限及撤回方式，取得同意。填写匿名编号、授权单代号，不录入姓名、学号或联系方式。纸质授权单独保管。选择题组和笔，书写、完成回顾，按片段填自评。确认结束书写时同步笔迹，标注最后一段后自动更新。记下撤回码。下一位同学请点结束采集。
5. 电脑点刷新，可按日期、编号、撤回码、题号筛选，点回放看时间线和自评。待每台设备显示已同步后再关闭服务窗口。退出前请检查人数、题数及标注段数。

## 数据边界

- 正式入口无录音，不使用浏览器数据库或本地缓存保存答案。平板仅在页面内存暂存。断网时每 6 秒重试，重启服务后同地址可在原页面更新配对地址。未确认前切勿刷新、关页、让系统回收页面或更换网络。单题上限 32 MiB，超限无法保存。
- 电脑本地库 E:\软创大赛\InkMind_Student_Data\collection.sqlite3。每题以 attempt_id 去重，按场次和题号防重复，确认在数据库提交之后返回。请用独立 Windows 账户限制本地目录访问，不要把目录放入云同步或 Git。
- 导出全部覆盖同目录 export.zip。包内按日期、参与者、场次、题号组织 JSON，attempt.actions 为笔画、擦除、撤销和暂停等事件，points 为坐标、时间、压感等，时间以本场开始为零点，单位毫秒。attempt.labels 为回放自评。停顿可由相邻笔画间隔分析，请区分主动暂停和离开。自评与算法推断分开使用。
- 撤回整场会删除本场答案及整个当前导出包，保留撤回码阻止重传，其他场次可重新导出。自行复制的副本请另行处理。到达约定期限后清理。服务不向 GitHub 上传答案。
- 测试使用临时库和模拟笔迹。安装 Node.js、Edge 及 npm install --no-save playwright-core 后执行 python test_flow.py。

## 公开资源调用

保留原目录结构，仓库与 InkMind_Data、原始 InkMind_2.0 ZIP 平级。原始数据不进 Git。catalog.json 是索引和本机文件校验基准，来源见 InkMind_Data/00_新增数据来源与校验.txt 和原包各 README。使用和再分发前核对各自许可。ASSISTments 预测值与学生自评不同，WIDER 仅用于人脸检测研究。

在仓库运行 python inkmind_data.py --verify --test 可校验文件并逐项试读。Python 示例

    from inkmind_data import DATASETS, load_dataset
    print(DATASETS)
    for row in load_dataset('scratchmath_middle', limit=3):
        print(row.keys())
    filename, inkml = next(load_dataset('mathwriting', limit=1))

PRM、MathDial、GSM8K、SciBench、ScratchMath、ASSISTments 和手写样例按记录返回。MathWriting 原包及 WIDER 返回文件名与字节，silero 返回模型字节。按需迭代，避免把大库一次性装入内存。

### 数据包校验

运行 `python inkmind_data.py --verify --test` 校验文件并试读全部入口。原始汇总包显示 original，2027 年 1 月重建包显示 rebuilt-2027-01。两版分别校验大小和 SHA-256。重建包的 MathWriting 样本为官方 2024 训练归档中前 300 条真人手写记录，与旧抽样可能不同。其他独立文件仍使用原校验值。校验失败时请核对文件来源和版本。

### 高等数学正式题库

扫码登录后，工作台可直接按章节、难度和题号选择 60 道题，切换布局后点「开始手写」。常用例题换元积分、复合函数求导、分部积分分别对应 C31、C11、C25。单题每次新建一场，场内顺序号为 Q1，跨场次按 attempt.bank_id 和 bank_version 关联。返回工作台继续选题可沿用本人的参与者代号，换人请点「结束采集」。离线 index.html 仅供演示。

工作台入口标为 entry=workspace。获准用于研究的场次需按 FIELDWORK.md 加入场次名单；清洗只接收正式题库且已完成标注的记录，片段还需通过质量检查才能成为训练候选。历史记录不回填。使用 TEST_MODE=workspace 运行 test_flow.py 可在临时库复测两种屏幕的触控采集及特征输出。

连续采集多道题时，进入工作台的「批量采集」。在「题组」中可预览题目。选择「单题体验」可按 C01–C60 点选任意一题。默认「试采 5 题」覆盖五类题型，「正式 12 题」每模块各两题。六个专项题组每组 10 题，也可选择「高等数学 60 题」连续采集。长场次建议分模块进行，未同步前不要关闭页面。校准、自定义和工作台三道演示例题保持独立。

| 题库编号 | 模块 |
|---|---|
| C01–C10 | 函数与极限 |
| C11–C20 | 导数与微分 |
| C21–C30 | 不定积分 |
| C31–C40 | 定积分 |
| C41–C50 | 多元函数微分 |
| C51–C60 | 综合应用 |

每模块基础 4 题、提高 4 题、挑战 2 题，难度为初始分级。calculus.json 中 hints 按解题思路分三级展开，answer 和 mistake 供研究人员核对，不随采集页下发。提示点击记录在 actions 的 hint 事件中。

分析数据时，使用 attempt.bank_version 和 attempt.bank_id 跨场次关联题目。question_id 表示场次内顺序。旧记录没有 bank_id，按已存题干识别，不要依据 Q1 等顺序号回填。新题库版本为 calculus-v1。

在 PowerShell 运行以下命令进行独立临时库全题回归测试，测试依赖同上。

```powershell
$env:TEST_MODE = 'bank'
python test_flow.py
Remove-Item Env:TEST_MODE
```
