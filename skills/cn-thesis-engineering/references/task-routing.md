# 范围、能力与恢复

局部改写直接读取指定段落及必要上下文，保留原意、事实与引用；只输出请求的修订及关键理由。涉及数字或结论时指出证据依赖，不借润色扩大结论。单篇材料分析只产生材料卡与分析报告；已有工程使用原配置恢复。

全流程最少了解：学位层次、专业与论文类型、任务书/题目、学校模板、已有工作与数据、当前阶段、交付格式。可由材料确定的内容不重复追问。学校模板未知时先做通用草稿；研究数据未知时先规划与建模。仅询问会影响后续实质工作的缺失信息。

## 安装与能力分层

本技能提供标准 Python 包和独立脚本。仓库环境推荐 Python 3.12：

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[documents,science,dev]"
.venv/Scripts/python.exe skills/cn-thesis-engineering/scripts/thesis_cli.py doctor
```

安装后的 `cn-thesis` 与脚本入口等价。只用状态/台账需要 PyYAML、jsonschema；计算增加 science；文档增加 documents。技能目录单独分发时，使用 `assets/requirements-base.txt`、`requirements-science.txt`、`requirements-documents.txt` 安装对应依赖。不要把开发机虚拟环境路径写进用户工程。

`doctor` 只探测模块、可执行文件、Word 安装位置，不能证明 COM 渲染或远程运行已经成功。无法联网时保留待核验引用；无法计算时交付运行协议；无法渲染时交付 DOCX 和更新/导出步骤，并保留审计阻断。无需因单个不可用工具停止其他已授权工作。

## 状态与恢复

`status` 读取记录、依赖及阶段证据，workflow.changed_evidence 列出更改，resume_at 指向最早受到影响的已登记阶段。`refresh` 将受影响内容标为 stale 并保存检查点。编辑输入后先运行 `recalculate --dry-run`，按 [计算与改稿联动](formulas-and-calculation.md) 复算、重绘、重审。不要直接清空所有 stale 标记。

`stage planning needs_review --note "已梳理任务约束，等待作者补齐研究问题" --evidence manuscript/writing-plan.json` 保存阶段检查点。done需要实际证据文件，阶段完成不等于科学审计通过。

台账使用单写入锁、原子替换和事务日志。若存在 `state/pending-ledger-transaction.json`，`recover` 验证日志后完成写入。若残留 `state/write.lock`，先核实记录中的进程确已退出，保留故障信息后移走锁文件；不要删除活跃写入者的锁。校验失败时保留日志供诊断，不按空台账继续。

## 现有论文迁移

先清点并计算哈希，将原稿与生成文件分开。旧计算输出标记为待审核，旧 PASS 报告视为历史数据。梳理原始数据、假设、代码、公式、结果、主张的依赖，再选择一段计算链重新执行。未授权修改的原论文不写入，不把生成的新格式伪装成学校既有模板。
