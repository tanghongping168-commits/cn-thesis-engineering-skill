# Word 与 LaTeX 文档生产

正文使用成熟 Pandoc Markdown AST，生成原生标题、OMML 公式、表格和图片。后处理应用学校样式，构建封面/中英文摘要/目录/正文分节，更新域并导出 PDF，最后逐页检查。源码、实际输出、渲染和页面审查各有哈希与状态。

## 正文约定

- `#`、`##`、`###` 为真实标题；加粗段落不代替标题。
- 行内 `$a$` 与独立 `$$a=b+c$$` 生成可编辑 OMML。`{{EQ:FML-0001}}` 使用登记的公式 LaTeX。元素符号用直体，化学计量数作下标、电荷作上标，例如 `$\mathrm{SO}_{4}^{2-}$`。
- 新项目中，一级标题之后独立一段写 `{{EQ:FML-0001}}`，正文写 `见式（{{REF:FML-0001}}）`。Word 用无边框等宽侧栏保证中间 OMML 居中、编号靠右且同页。可保留紧邻且同号的旧 CAPTION 段。禁用内嵌 TeX tag 和 label。转成纯文本的公式会阻止替换上次成功输出。一般不编号的展示公式可用双美元符号。
- `format.numbering` 支持 `chapter` 或 `continuous`，`number_separator` 选 `-` 或 `.`，`equation_layout` 选 `right` 或 `caption`。旧项目缺这些选项时沿用连续号和另段题注。章前缀按 Markdown 有编号的一级标题重建，Word 的 SEQ 域负责章内序号，REF 域引用完整书签。调换整章后须从正文源重新构建，更新 Word 域不能改写静态章前缀。长公式应按等号或运算符分行，在最终页宽下检查。章号采用中文数字、附录字母或学校复杂多级列表时单独适配。
- `{{RES-0001}}` 注入当前展示值，失效结果禁止进入文档。
- `[@citekey]` 通过 citeproc 排版，使用学校提供并核验的 CSL。
- 图片在工程内使用明确路径；图题/交叉引用使用资产绑定。独立图片的 alt 作为替代文本，不额外产生重复图题。
- 通用稿件的原生表格采用三线表，可编辑并保留 Markdown 列对齐和跨页重复表头。表题放在表格上方，普通表可用 `: 表 1 试验数据` 写为 Pandoc 表题，需要自动编号时在表格上一段用 `{{CAPTION:TAB-0001}}`。单独一段图题放在图的下一段。

## 两种模板

运行 `cn-thesis --report reviews/template.json template-inspect 学校样例.docx`，核对节页型、边距、页眉页脚、字号与行距、模板占位和原生结构。显式 XML 属性可能留空，检查继承样式、样段直设和学校规范原文后，填入 school-profile.yaml，记录规则及出处。通用前置页通过 thesis.yaml 的 frontmatter 读取 author、student_id、college、major、supervisor、date、abstract_zh、abstract_en、keywords_zh、keywords_en。关键词可用字符串列表，摘要可使用 RES 占位。正文页眉、章另起页、首行字符数由 format 下的 header_text、chapter_new_page、first_line_chars 控制。盲审稿另外查正文、附件、骨架与文件属性。

`reference_doc` 为生成稿提供样式，明确写入学校配置的字体、字号和行距可覆盖对应样式。建议从 Pandoc 的默认 Word 样式文件导出副本再按学校规范修改。[Pandoc 样式文件说明](https://pandoc.org/MANUAL.html#option--reference-doc)

学校原始骨架应保留为 `template`，在需插入正文的单独段落写 `{{THESIS_BODY}}`，恰好一次。构建保留骨架前后内容、共有样式及主模板页眉页脚。模板已有目录或声明时，按模板实际结构检查。选用学校样式文件或骨架时，正文表格优先采用模板样式。

文档合并器通过配对重编号保留嵌套书签，防止图号引用包含后续章节。每个新模板都应检验书签、关系、编号、节结构、图片与页眉；不要只检查 ZIP 中有 document.xml。

## 域更新与渲染

```powershell
cn-thesis --project "论文目录" build --format docx --render
cn-thesis --project "论文目录" pages --dpi 100
cn-thesis --project "论文目录" page-review reviews/my-page-review.json
```

Windows 有 Word 时，隐藏的独立 COM 实例关闭宏执行，更新各 story 的域和目录、重分页、保存并导出 PDF。不关闭用户的其他 Word 实例。失败保留 DOCX 和实际错误，状态不改为成功。没有 Word 时在可用编辑器中完成域更新与渲染，另存实际工具版本/日志后才接入审核。

`pages` 优先使用 PDFium 和 Pillow 转出全部页，也支持 Poppler。审查者实际查看每页后，按 reviews/page-review.json 的哈希与页号创建复核文件，包含 pdf_sha256、reviewer 和 pages 数组。每一项含 page、verdict（pass 或 fail）和具体 note。执行 `page-review 文件.json`。核对公式正斜体、化学式上下标、配平、图表尺寸、空白页、目录页码、分节数字、孤行、题注、参考文献换行和盲审身份。重建后重新逐页读，记录与新 PDF 哈希一致。

## 编辑保护

build-manifest 记录输出哈希。Word 被手工修改后，拒绝覆盖。选择保留为新版本、将修改同步回 Markdown，或明确把 Word 设为 source_of_truth 后继续在 Word 修订。工具不承诺任意 DOCX 与 Markdown 自动无损双向转换。新文件名可用于安全比较，不丢失导师修改。

盲审构建清空作者元数据，但不会无差别删除正文名称；审计进一步检查已知身份、页眉页脚、批注、修订。仍需按学校规则检查图片中的身份、附件和 PDF 元数据。

## LaTeX

`build --format latex` 生成 ctexbook 源码，保留可编辑数学。编译需用户环境的中文 TeX 引擎、字体和适配模板；本工具不捏造编译成功。编译关闭 shell escape，检查引用、标签与页码，并对实际 PDF 做逐页检查。Word 与 LaTeX 的式号布局和学校模板应分别验证。
