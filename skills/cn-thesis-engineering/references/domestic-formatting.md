# 学校规范与国内标准

学校配置不是猜测出的样式表。每项要求记录 value、source、locator、checked_at、applies_to。权威来源优先学校/学院当前正式指南与用户明确提供的适用文件；导师补充要求保留独立来源。旧论文只能提供格式线索，不能自动当成当前学校规范。

`requirements/school-profile.yaml` 初始为 unconfirmed。确认学校、学院、学位层次、年份/批次和论文类型后逐项录入：纸张、页边距、字体字号、行距、标题层级、封面和声明、摘要、目录、图表公式编号、分节和页码、参考文献、附录、盲审要求。对文档/配置不一致或不同文件的冲突列入 conflicts；解决依据写清后再移出。构建遇到未解决冲突会停止。

本仓库 `school-profile.example.yaml` 给的是通用草稿参数，学校合规须按适用文件核验。`format` 字段支持 CJK/拉丁字体、正文/标题字号、行距及页边距。倍数行距用 `line_spacing`，例如 `1.5`。固定磅值用 `line_spacing_pt`，例如 `22`。按学校要求选其中一项。`reference_doc` 提供生成稿的 Word 样式，`template` 保留学校骨架及其共有样式，`citation_style` 使用已核验的 CSL。学校专有结构可通过模板适配并加入独立案例。

## 标准基线与时效

本轮查询的国家标准公开页列出 [GB/T 7713.1—2025](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=36C05B5738C54D42B4B262525320B52F) 自 2026-02-01 实施，[GB/T 7714—2025](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=C6CE52E55AC09B9C79A20AEA77CEDD14) 自 2026-07-01 实施，两者均为现行。量与符号另查 [GB/T 3101—1993](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=6B20B8B934FD23161550CF80BEC0F507)。每次定稿重新记录状态、适用届别、实施和替代关系。公开目录只能支持版本判断，引用条款需读有权使用的原文。

可选 `citation_style` 值为 `gbt7714-2025-numeric`、`gbt7714-2025-author-date` 或项目内 CSL 文件路径。内置两份样式来自 CSL 社区，未随包附标准全文。按学校指定版本实测期刊、学位论文、会议、专利、标准与在线资料，核查中英文作者、截断、文献类型、卷期页、DOI 和访问日期。学校明确指向旧版时保留学校依据，使用对应文件。

## 合规结论

自动样式应用只能验证部分机器可检查内容。学校配置来源、章节构成、编号规则、参考文献细则和真实渲染页面均检查后，才能针对已覆盖范围报告合规。未知规范可继续写作与构建，但交付保留“格式草稿/待学校确认”。
