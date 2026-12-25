# CN Thesis Engineering Skill · 中文工科毕业论文证据驱动写作套件（v0.2.0）

![License: All Rights Reserved](https://img.shields.io/badge/License-All%20Rights%20Reserved%20(Non--Open--Source)-d93025.svg) ![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python) ![CLI](https://img.shields.io/badge/CLI-cn--thesis-009688) ![v0.2.0](https://img.shields.io/badge/Version-0.2.0-success)

## 一、项目定位与核心痛点

工科毕业论文/毕业设计最大的风险在于“计算参数前后打架、图表与正文数值脱节、文献引用凭记忆编造、Word 排版与公式编号反复返工”。

我设计并实现了 **CN Thesis Engineering Skill** —— 证据驱动的工科论文工作流与 Python CLI 工具套件，贯穿「任务书解析 → 文献核验 → 参数与工程公式计算 → 科研绘图 → 章节写作 → 学校格式适配 → Word/LaTeX 交付与逐页审查」，本科优先，兼容硕博（支持设计、实验、仿真、软件四类路径）。

## 二、核心功能与技术亮点

- **全链路证据台账**：统一管理 `SRC / ASM / FML / RUN / RES / CLM / FIG / TAB / GAP / REV / CHK` 实体，正文通过 `{{RES-0001}}` 与 `{{EQ:FML-0001}}` 绑定计算结果和原生公式，杜绝手抄误差。
- **工程计算与校核**：支持 `sympy` 符号计算、`pint` 单位换算、不确定度与敏感性分析及结果重算审计。
- **科研图表与三线表**：输出矢量 SVG / PDF 与 300 dpi PNG，支持原生 Word 三线表生成与题注交叉引用。
- **文献检索与真实核验**：提供中英文题录检索、DOI/引用摘录分离核验与哈希依赖追踪。
- **Word 模板适配与逐页审阅**：支持原生标题与 OMML 公式、分节页码、目录与图表域、实际 Word/PDF 渲染及逐页审核记录。
- **单写入锁与事务恢复**：保障长周期论文项目的版本哈希一致性与手工修改保护。

## 三、架构与目录说明

```text
cn-thesis-engineering-skill/
├── skills/cn-thesis-engineering/
│   ├── SKILL.md                  # 技能核心入口与执行门禁
│   ├── references/               # 工科写作、文献、计算与排版参考规范
│   └── scripts/thesis_core/      # Python 核心 CLI 与文档/计算/审计模块
├── scripts/                      # 安装器与辅助工具
├── assets/ & examples/           # 模板与示例配置
├── evals/ & tests/               # 回归测试与验证用例
└── docs/                         # 快速上手、升级记录与说明文档
```

> **CSL 样式说明**：为保持清晰的非开源版权边界，本仓库未随包捆绑 CC BY-SA 3.0 的社区 GB/T 7714—2025 `.csl` 样式文件。如需启用 GB/T 7714 引用渲染，请前往 [CSL Styles 官方仓库](https://github.com/citation-style-language/styles) 独立下载并配置本地路径。

## 四、本地安装与快速开始

**环境要求**：Python `3.10+`（推荐 3.12）；Word 域更新与实渲染需 Windows + Microsoft Word。

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[documents,science,dev]"
.venv\Scripts\python.exe skills/cn-thesis-engineering/scripts/thesis_cli.py doctor

# 初始化论文项目示例
cn-thesis --project "<论文目录>" init --title "论文题目" --type engineering-design
cn-thesis --project "<论文目录>" ingest "<任务书.docx>" --role task_book
cn-thesis --project "<论文目录>" plan
cn-thesis --project "<论文目录>" status
```

将 `skills/cn-thesis-engineering` 安装到你的技能目录：

```powershell
python scripts/install_skill.py --destination "<你的技能目录>/cn-thesis-engineering" --dry-run
```

## 五、效果展示

> *待补充效果截图（推荐补充：CLI 审计报告输出、生成的 300dpi 科研图表与原生 Word 三线表渲染对比）。*

<!-- ![Word 渲染效果](docs/screenshots/word-render.png) -->

---

## 版权与非开源声明（All Rights Reserved）

**Copyright © 2026 tanghongping168-commits. All Rights Reserved.**

本项目整体源码仅供**公开展示与个人作品集浏览**，**不构成任何形式的开源授权**。

- 未经作者书面授权，严禁任何个人或组织以任何形式对本项目原创代码、扩展模块、架构设计、文档及衍生内容进行复制、修改、商用、集成、外包交付或二次分发。
- 详情请参阅根目录 [`LICENSE`](LICENSE) 文件。
- 项目中涉及的少量第三方基础组件/字体许可归属已于 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) 中单独列明，相关第三方部分保留其原权利声明。
- 如需商业使用、技术交流或定制授权，请通过 GitHub 主页联系作者获取书面许可。
