# 工科论文写作 · 快速使用

在 Codex 里打开论文目录，附上任务书、本届学校规范、导师意见和你已有的研究文件。材料不全可以先做已有部分。加载技能后直接发送下面这段话。

> 使用 $cn-thesis-engineering，按我的任务书和本届校规推进工科毕业论文。先读已有材料并接续进度，核验中英文原文，复算关键参数并检查单位与边界。围绕方案取舍、误差、验证和局限逐章写作。保留可编辑图表与 Word 原生公式，更新目录和交叉引用，导出 PDF 并逐页检查。缺失数据明确标注，不虚构文献或实验。仅在影响实质结论时向我确认。

只修改某一章时，把最后的交付要求改为“只修订第 3 章，标出受影响的上下文和待复核数据”。硕博项目补充研究问题、预期贡献与已有对照实验。

## 可安装包

解压 Skill ZIP，将完整的 `cn-thesis-engineering` 目录放入 Agent Skills 目录。检查目录根部有 SKILL.md，勿重复嵌套同名目录。当前环境如已同步，直接在新会话调用即可。开发源码包用于修改、复现实例和回归测试。命令行依赖可在独立环境按 assets 下的 requirements 文件安装。文档和计算任务需要对应扩展，使用技能内 `scripts/thesis_cli.py doctor` 查看依赖清单。真实 Word 更新域和导出需要 Windows 桌面版 Word。

## 复现验收样例

从源码目录运行。演示数据来自写明的教学假设。独立工程目录初次运行应为空。已有数据的项目按实际任务操作，不直接运行示例生成脚本。

```powershell
uv sync --all-extras --frozen
$env:PYTHONPATH=(Resolve-Path skills/cn-thesis-engineering/scripts).Path
./.venv/Scripts/python.exe examples/beam_case.py evals/workspaces/beam-new --render
./.venv/Scripts/python.exe -m thesis_core.cli --project evals/workspaces/beam-new pages
./.venv/Scripts/python.exe examples/chemistry_case.py evals/workspaces/chem-new --render
./.venv/Scripts/python.exe evals/run_evals.py
```

示例默认从已核题录复现排版，离线运行只登记元数据。若要复查全文，先用 `init` 初始化新的练习目录，按[检索指南](../skills/cn-thesis-engineering/references/literature-workflow.md)获取期刊原文并保留核验记录，再对该练习目录运行 beam_case.py。未安装 Word 时可省略 --render 构建 DOCX。逐页复核必须查看新的 PDF，不能复用历史判定。
