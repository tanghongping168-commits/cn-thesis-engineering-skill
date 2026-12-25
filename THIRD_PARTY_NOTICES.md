# Third-Party Notices

This repository as a whole is copyrighted by tanghongping168-commits and governed by the root `LICENSE` (All Rights Reserved — portfolio showcase only, no open-source license is granted).

> **Note on GB/T 7714 CSL Styles**: Community CC BY-SA 3.0 `.csl` files are **not bundled** in this repository to maintain clean licensing boundaries. Please download them directly from the official [CSL Styles repository](https://github.com/citation-style-language/styles) when configuring local citation rendering.

The following upstream open-source snippets remain attributed in compliance with their original permissive licenses:

---

# 来源与第三方说明



## 随包源码

（注：GB/T 7714—2025 CSL 样式文件未随本仓库分发，请按 README 指引从官方 CSL 仓库独立获取。）

模板检查模块 `school.py` 复用 [chinese-thesis-workbench-skill](https://github.com/ZyhSechub/chinese-thesis-workbench-skill) 的 `scripts/docx/analyze_docx.py` 中 `ooxml_text` 和 `w_attr`，源文件 Git blob 为 `d3cec6565e32f943884f91bf10c075fb96a5c790`。其余逻辑按本项目文档结构与校规流程编写。

```text
MIT License

Copyright (c) 2026 Zyhsec

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

OpenAlex 摘要还原复用 PyAlex 的 `invert_abstract`，来源是提交 `875c708cbb6e449feebc46d2a7a26af8ed8b2fdd` 的 `pyalex/api.py`。技能包的 `references/search-upstream-license.md` 与 Python wheel 的许可证目录保留 MIT 正文及 Jonathan de Bruin 的版权声明。

## 参考调研

开发前审查了 K-Dense scientific-agent-skills、ARIS、Auto-Empirical、1-pluto1/thesis-writing-skills、SCUT 本科论文技能、chinese-thesis-production 等项目的工作流思想。仓库、实际许可、目标文件边界和采用决策记录于上级目录 `docs/thesis-skill-development/UPSTREAM_RESEARCH.md` 与调研 manifest。采用的是证据分离、阶段工作流、学校配置、资料渐进加载等思想，未将对应来源文件装入本包。

许可不明的项目仅作概念参考；混合许可按文件判断。Anthropic docx 技能的受限材料已排除，未用于复制或衍生本实现。今后引入任何第三方文件，须先记录来源 URL、具体版本/哈希、目标文件许可、复制范围、修改和归属，不能以仓库主页标签代替文件许可。

## 安装依赖

依赖通过包管理器安装，未把其源码或可执行文件并入技能 ZIP。各依赖受自己的许可约束，以下用于识别，最终以安装版本发行包中的许可证为准。

| 依赖 | 用途 | 许可提示 |
|---|---|---|
| PyYAML、jsonschema | 配置与合同验证 | MIT |
| python-docx、docxcompose | Word 样式和文档组合 | MIT |
| pypandoc_binary / Pandoc | Markdown AST、DOCX/LaTeX、citeproc | 包装器 MIT；Pandoc GPL-2.0-or-later，独立程序 |
| pypdf | PDF 提取与页数 | BSD-3-Clause |
| bibtexparser | BibTeX 解析 | BSD 系列，查看实际版本 |
| markdown-it-py | Markdown 引用扫描 | MIT |
| SymPy、Pint、NumPy、SciPy | 代数、量纲、统计计算 | BSD 系列 |
| Matplotlib | 可编辑科学图 | Matplotlib/PSF 系列 |
| pytest、ruff、build、uv | 开发和验收 | 见各工具发行包；不随技能分发 |
| Microsoft Word、Poppler、TeX | 外部渲染/编译 | 独立安装，各自许可 |

## 实现依据

使用公开接口重新实现业务逻辑。文档合并书签配对修正为本项目原创扩展，针对嵌套书签的实际渲染失败加入回归测试。

- [Pandoc Manual](https://pandoc.org/MANUAL.html)：AST、引用和输出格式。
- [python-docx 样式文档](https://python-docx.readthedocs.io/en/latest/user/styles-using.html)：样式访问。
- [docxcompose 官方仓库](https://github.com/4teamwork/docxcompose)：组合接口。
- [Microsoft Word ExportAsFixedFormat](https://learn.microsoft.com/zh-cn/office/vba/api/word.document.exportasfixedformat)：PDF 导出接口。
- [Microsoft 更新域说明](https://support.microsoft.com/en-au/word/update-fields)：目录/引用更新与缓存的区别。

未附带任何国家标准全文或第三方 CSL。用户提供模板与样式文件时，保存原许可和适用说明；公开发布前排除私人任务书、原论文与原始数据。
