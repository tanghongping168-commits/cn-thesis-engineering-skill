# 工科论文技能 0.1.1 审阅与升级

2026-11-29。以工科本科毕业论文和毕业设计为主要场景，沿用设计、实验、仿真、软件四条研究路径与硕博配置。用现有 CLI、证据台账和文档构建器完成升级。

| 审阅发现 | 修改与验收 |
|---|---|
| 主题发现只有已知条目核对入口 | 加入 OpenAlex、Crossref 和可选 arXiv 的主题检索与留档。聚合同 DOI 的候选时保留各来源记录，分别保存不同 DOI 和可识别的预印本版本。用公开的换热器压降查询实测三源，合并后得到四个候选。候选保留元数据或摘要访问级别及待核验状态。 |
| 图形局限于折线，结果表仅导出 CSV | 保留折线并加入散点和显式上下限，保存原始 CSV 关联、可编辑 SVG、矢量 PDF 和 300 dpi PNG。Word 正文和独立结果表都能使用原生三线表，独立结果表保留数值精度、单位与结果台账来源。 |
| 单位换算比例会在混合单位或温标零点时丢失 | 计算和复审直接取带单位的实际换算结果。回归验证 `1 m - 1 cm = 0.99 m` 和 `0 °C = 273.15 K`，并复审旧记录中的错误零值。不确定度按各输入自己的单位计算一阶灵敏度，验证零标称值和混合单位的情形。 |
| Word 导出可能静默退化公式或丢失式号，学校样式可能在合并时被覆盖 | 阻止数学退化覆盖上一次成功稿。验证可编辑分式、化学式、电荷上下标、题注编号与交叉引用。保留学校模板的现有样式和主题，支持用学校配置指定固定磅值行距。 |

## 复核入口

```powershell
cn-thesis --project "<论文目录>" literature-search --query "板式换热器 压降" --query "plate heat exchanger pressure drop" --sources openalex,crossref,arxiv
cn-thesis --project "<论文目录>" audit --scope calculation
cn-thesis --project "<论文目录>" build --format docx --render
cn-thesis --project "<论文目录>" pages
```

已有项目加载新版后可直接复审计算。发现历史数值不一致时，从当前输入重新计算，再更新依赖它的结果文字与图表。

使用说明见 [检索与写作](../skills/cn-thesis-engineering/references/research-and-writing.md)、[科研图表](../skills/cn-thesis-engineering/references/figures-and-tables.md)、[公式与计算](../skills/cn-thesis-engineering/references/formulas-and-calculation.md) 和 [Word 生产](../skills/cn-thesis-engineering/references/word-production.md)。复用源码的版本和 MIT 署名见 [第三方说明](../THIRD_PARTY_NOTICES.md)。

验证样稿使用合成数据。通用 Word 公式编号位于下一段并连续编号。学校专用的行末式号、按章编号、专用 CSL 和实际学校版式须以学校要求和模板逐项验收。
