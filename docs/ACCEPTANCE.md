# v0.1.0 验收记录

日期：2026-10-10。环境：Windows 10、Python 3.12.14、Microsoft Word 16.0、Pandoc（documents依赖）、Poppler。产品定位为通用技能与可运行首版工具链，优先工科本科，兼容硕博合同。

## 已实际执行

- 76项pytest执行通过，含非法输入、依赖失效、事务恢复、精确计算与单位缩放、数学恒等、化工失败类别、引用解析、CSV原行复核、Word结构/骨架/手工修改保护、中文Word样式ID与直接大纲语义、图表传播和12种学位×路径组合。
- E01—E24均有自动回归合同映射。原始证据为 `evals/results/pytest.xml`、`pytest.log` 与 `scenario-results.json`；这是确定性回归，不是独立模型行为评分。
- ruff检查通过；官方skill-creator quick_validate通过；技能内部引用和导出schema纳入发布验证。
- 实际生成6页Word/PDF，Word更新1个目录、图号REF和SEQ，公式为原生OMML。使用Poppler生成全部页面并查看，记录当前PDF哈希与具体逐页观察。
- 真实渲染发现并修复合并库嵌套书签错配、图题重复和前置首页页码缺失。修正加入回归测试，目录不再重复章节，图号不再包含后续正文。
- 从wheel安装到新的基础Python环境：仅基础依赖即可init/status/evidence审计；未安装的文档/科学模块如实报告缺失，空工程审计返回fail。
- 原工程20个受保护论文/脚本/数据/图片文件以开发前哈希核对，检查结果另存preservation-check.json。

## 演示的预期失败

`evals/workspaces/release-demo` 是明确标示的合成工程，产能计算结果12.50吨/小时。页面检查通过不使它成为真实论文。其全文审计保留合成核心证据、学校规范未确认、来源/模型/主张实质审核未完成等阻断，`submission_ready=false` 是正确行为。

开发方实际页面观察不等同于导师、学校或独立审查者批准。没有将演示数据标记为实测，没有使用占位审核消除科学阻断。

## 未作出的能力声明

尚未完成真实学校专用模板/完整GB/T 7714—2025 CSL验收、Linux/macOS实际渲染、外部CAD/CFD求解、任意Word无损双向转换、独立模型语义评测。LaTeX源码输出已测试，当前环境无xelatex/latexmk，未声称编译成功。

这些功能按需通过学校配置、外部protocol、adopt-render与语义评测规程扩展。已有代码提供明确失败和降级状态，不把未执行能力写成已通过。

## 发行物

`dist/cn-thesis-engineering-skill-0.1.0.zip`：便携技能、资料、脚本、schema和分层依赖。

`dist/cn_thesis_engineering-0.1.0-py3-none-any.whl`：Python工具包，包含Word渲染脚本。

`dist/cn-thesis-engineering-source-0.1.0.zip`：开发源码、测试、文档与评测合同，不含虚拟环境、上游快照和用户论文。

发行清单与校验结果位于 `dist/release-manifest.json` 和 `evals/results/artifact-verification.json`。代码测试通过不代表任何真实论文已取得可提交批准。
