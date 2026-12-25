# 检索、筛查与原文核对

## 中文优先的检索次序

先把题目拆成对象、方法、关键变量、约束和可替代解释。各组写中文同义词、术语缩写和英文表达。例如，悬臂梁、端部位移或挠度、厚度公差或尺寸偏差。首轮不把所有限定词同时设为必需，先看一组种子题录，补入作者关键词，再查否定结果、替代方法和边界。任务书有年限或来源类型要求时另行筛选并保留依据。

1. 优先查期刊官网、学会、图书馆订阅的知网、万方、维普、学位论文库和高校机构库。按可用权限检索。无数据库访问时主动检索期刊公开页、中文索引和公开仓储，说明哪些库未直接查到。不得声称已登录付费数据库。
2. 收集正式导出。支持 RIS、BibTeX、CSL JSON、EndNote XML、EndNote 标签文本和 RefWorks 标签文本。优先 UTF-8，必要时读取 GB18030。核对题录条数、首末条、多人作者、学位类型、页码和 DOI，转换损失需回原页补。只有本地导出时显式使用 `--sources local`。
3. 英文与跨语言扩检。中文语言过滤可能漏掉英文元数据收录的中文论文。对题名或 DOI 单库无结果时换期刊官网、卷期目录或其他索引。平台按语义返回的近邻仍需逐篇核对。

```powershell
cn-thesis literature-search --sources openalex-zh --query "悬臂梁" --concept "悬臂梁|cantilever beam" --concept "挠度|变形|deflection"
cn-thesis literature-search --sources local --library 万方.ris --library 知网.enw --query "悬臂梁" --concept "挠度|变形"
cn-thesis literature-search --sources openalex,crossref,semantic --query "deflection of cantilever beams under transverse point load" --limit 10
cn-thesis literature-search --sources references,citations --seed W2566314672 --query "cantilever beam" --limit 20
```

- `openalex-zh` 使用语种过滤。`semantic` 调用 [OpenAlex 语义检索](https://help.openalex.org/api/semantic-search/)，权限、网络和配额由服务端决定。`--concept` 是本地别名分组，用竖线表示同义项，重复传入表示多个概念组。排序优先降低撤稿标记项，再看同一记录命中的概念组数、查询词覆盖、独立端点与来源排序。不能把关键词覆盖率解释为学术质量分。
- `references` 追踪种子引用的文献，`citations` 查引用种子的文章。先核对种子的 OpenAlex W 号、DOI 和版本。追踪时 query 用于结果排序，追踪关系由 W 号决定。检查 [索引覆盖](https://help.openalex.org/data/works/references/) 和请求截断。空列表需与原文参考文献对照。保留种子、方向、命中、纳入理由、方法和局限。
- 将交叉来源的作者、题名、出版年、卷期页、在线版本、预印本关联 DOI 并列。留意撤稿、更正、同名异文、后续正式版与不同语言标题。数字、结论、图或算法关键步骤优先核对原始发表版本。真伪、内容支撑和迁移到本论文条件的合理性分开判断。

## 全文和引用

```powershell
cn-thesis fetch-pdf "https://pubs.cstam.org.cn/data/article/mie/preview/pdf/20150616.pdf" --title "基于MATLAB的悬臂梁大变形分析" --citekey wang2015
cn-thesis citation-check SRC-0001 --locator pdf_page_index:4 --quote "考虑了变形时梁沿水平方向投影长度的缩短"
cn-thesis doi wang2015
```

仅向明确且有权使用的 HTTPS 公开全文地址发起下载。OA 线索要核对版本及使用许可。付费或登录文件使用已获授权的本地副本和 `ingest 文件.pdf --role paper --access full_text --citekey 键`。服务错误保留失败事实。PDF 文件页从 1 开始，手工核对印刷页。PDFium 优先处理旧中文字体映射，扫描件或乱码页需要对比原页并按需 OCR。识别错误不可据此宣称原文没有相关内容。

`citation-check` 忽略空白，核对指定页或行的简短原文，带 `--claim CLM-0001` 时额外检查证据关系。命中只能说明摘录在该位置出现。核对上下文、否定词、单位和条件。例中印刷页 753 下半页已切换到下一篇文章，应限定在第 7 节。该文可支撑大变形时水平投影缩短的讨论，不能证明本项目任何给定厚度的挠度与安全性。[期刊原页](https://pubs.cstam.org.cn/article/id/mie_145673)

把已核事实和定位写到来源或阅读卡，保留对比矩阵。身份确认后更新 authenticity 再提交 identity 审核。内容支持须另外审阅实际主张及正文段落，并按 support 登记。核心主张引用的研究论文需要原文。付费原文未取得时可把摘要用于发现与范围说明，缩窄核心断言或列缺口。参考文献库由经核对条目组成，候选池、同一篇的不同记录、失败日志都不自动进入文后列表。
