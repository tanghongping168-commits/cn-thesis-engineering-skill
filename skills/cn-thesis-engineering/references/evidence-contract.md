# 证据合同

所有实体位于 `evidence/*.jsonl`，一行一个记录。使用 `record` 写入，自动分配 ID、快照依赖与文件哈希、验证 schema、拒绝循环依赖。可用 `schemas` 导出运行时同源 JSON Schema。ID 仅表示稳定身份，不表示可信度。

| 实体 | ID | 关键字段 |
|---|---|---|
| 来源 | SRC | origin_kind、role、access_level、authenticity、files/url、locator、citekey |
| 参数/假设 | ASM | value 字符串、unit、basis、range、depends_on |
| 公式 | FML | expression、latex、variables、output_unit、assumptions |
| 运行 | RUN | execution、method、environment、outputs、files |
| 结果 | RES | raw_value、display、unit、formula_id、run_id、inputs、checks、support |
| 主张 | CLM | text、anchor、evidence_ids、result_ids、core、quantitative、conditions、support |
| 图/表 | FIG/TAB | asset_type、origin_kind、status、purpose、output_path、files |
| 缺口/修订/审核 | GAP/REV/CHK | 影响对象或定位、实际状态、处理依据 |

文件必须在工程内，`ingest` 可从外部读取并复制到保留区。禁止引用工程外可变文件作为未保留证据。source 的 access_level 如实记录 metadata/abstract/full_text/raw_data/secondary；只看摘要不能声称读过全文。

## 最小输入示例

```json
{"kind":"assumption","title":"设计运行时间","origin_kind":"design_assumption","value":"8000","unit":"hour","basis":"任务书第2页规定；不是测量值","depends_on":["SRC-0001"]}
```

```json
{"kind":"formula","title":"小时处理量","expression":"mass/hours","latex":"\\dot m=M/t","variables":{"mass":{"record_id":"ASM-0001"},"hours":{"record_id":"ASM-0002"}},"output_unit":"tonne/hour","assumptions":["ASM-0001","ASM-0002"],"domain":{"hours":{"min_exclusive":0}}}
```

来源文献、任务书、程序实现和测量数据分别注册；不要把文献中的实验数值登记成本人的实验。运算所得结果使用 derived_calculation，依赖闭包保留其假设或合成数据属性。

## 审核记录

`review` 读取 JSON，字段为 target、dimension、verdict、reviewer、method、note、evidence。evidence 每项必须包含 locator 和 observation。维度：identity、support、model、page、originality、writing、standard。审核针对当前目标签名；来源或上游变化后自动失效。只有实际完成检查才能写 pass，不能批量生成“已核验”。同目标同维度以最新审核为准。

```json
{"target":"FML-0001","dimension":"model","verdict":"pass","reviewer":"实际审查者","method":"对照任务书与量定义","note":"处理量除以有效运行时间；不用于证明转化率","evidence":[{"locator":"SRC-0001:page:2","observation":"给定年处理量与有效运行时间，分母为正"}]}
```

`freshness=current` 仅代表当前依赖签名未变；不表示来源真实、模型适用或结论被支持。supported/conditional/partial/unsupported/contradicted 不与 pass/fail 混用。设计假设驱动的核心主张应为 conditional 并明确条件。
