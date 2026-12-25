# 开发手册需求追踪

对应上级 `THESIS_SKILL_DEVELOPMENT_MANUAL.md` v1.3（设计内容沿用v1.2）。首版范围为工科本科、四种论文路径、证据闭环与中文 Word 交付，硕博采用相同合同并提高论证要求。以下“实现”指代码/技能流程已交付，不表示任意学校或论文已经通过。

| 任务 | 实现与验证证据 |
|---|---|
| D01 范围 | README、SKILL、bachelor/master/doctor 与四路径配置测试 |
| D02 原工程基线 | 上级 project_snapshot.json；preservation-check.json 比较20个原文件 |
| D03 上游许可 | 上级 UPSTREAM_RESEARCH/manifest；THIRD_PARTY_NOTICES，未复制上游源码 |
| D04 证据合同 | contracts.py；12份导出schema；有效与非法记录测试 |
| D05 ID/路径/写入 | storage.py；循环依赖、路径越界、锁与中断事务恢复测试 |
| D06 能力探测 | doctor；开发环境与干净基础环境报告，未把安装检测冒充运行成功 |
| D07 依赖失效 | E04/E07；参数、原文件、运行日志、正文审核失效测试 |
| D08 恢复/局部 | status/refresh/recover/stage；检查点与唯一文本局部修订测试 |
| D09 接入/定位 | ingest；DOCX/PDF接口、文本定位、旧DOC保留/降级测试 |
| D10 参数与假设 | ASM来源、依据、范围与签名；合成数据不得改标测量测试 |
| D11 公式/单位/边界 | AST/Fraction/Decimal/Pint/SymPy、domain、不确定性；E06/E14和零分母 |
| D12 实际执行/绑定 | compute保存执行日志；import-results核对原始行；RES绑定与stale阻断 |
| D13 化工约束 | 换热、容量/备用、停留时间、焓差、FFA、配置、产品质量；E03—E05 |
| D14 图表绑定 | CSV→SVG/PNG+哈希；参数改变后资产失效；当前结果表导出 |
| D15 主张发现/审核 | CLM依赖闭包、核心支持审核、部分定量候选发现；E20/E24 |
| D16 身份/支持 | Crossref元数据记录、身份与支持独立审核；E08/E09，作者仍需审核 |
| D17 引用解析/编号 | bibtexparser、Markdown tokens、Pandoc citeproc；E10；正式CSL由学校适配提供 |
| D18 中文论证 | 九份资料中的资料卡、比较矩阵、问题—方法—证据—贡献、术语与双语检查 |
| D19 学校配置 | SCHOOL_SCHEMA、来源/适用性核查、冲突阻断；E15；未知学校保持unconfirmed |
| D20 文档/模板 | Pandoc AST、原生DOCX/OMML、骨架插入与页眉保留测试 |
| D21 目录/公式/分节 | TOC/REF/SEQ、标题大纲、罗马/阿拉伯页码；E11—E14，真实6页PDF |
| D22 更新/渲染/页面 | Word16.0实际更新与导出、Poppler全部页面、绑定PDF的逐页观察记录 |
| D23 导师/双向保护 | revision响应、备份和哈希；手工Word编辑拒绝覆盖；E21 |
| D24 当前审计/交付 | 四类审计+快照+覆盖；delivery哈希清单与显式draft包 |
| D25 降级 | 基础依赖独立运行、离线DOI返回3、外部运行protocol、空检查失败 |
| D26 短技能/按需资料 | SKILL、9份references、openai.yaml；官方quick_validate通过 |
| D27 隔离评测 | 76次pytest执行、24场景合同映射、隔离tmp工程、真实渲染示例；独立模型行为评测未运行，另附语义规程 |
| D28 安装/来源 | MIT、分层依赖、uv.lock、wheel、技能ZIP、源码ZIP、干净环境安装、包内容检查 |
| D29 后续适配 | 12种学位×路径配置回归；真实学校专用模板、完整2025版CSL、CFD/CAD提供者是后续适配，尚未验收 |

## 验证边界

自动测试验证具体合同，不能替代独立使用者的写作质量评测。启发式定量发现并不覆盖全部因果/范围主张；真实材料阅读、模型适用、文献内容支持和学校要求仍需实际审查。未声称完整实现所有学校的格式规范、任意专用求解器或全平台渲染。

以上边界作为产品的显式状态和扩展接口保留，不通过虚构结果填平。独立模型评测未运行时，报告不会写“24项独立行为评测全部通过”。
