# 图表与缺图

先确定图表用途和证据类型。数据图来自保留数据和计算脚本，工程图来自结构/尺寸/物料定义，方法示意图用于解释流程，引用图片保留出处与许可，表格来自当前结果。不能用生成图片补造实验曲线、显微照片、CAD 尺寸或仿真云图。

`plot` 从保留的 CSV 生成 300 dpi PNG、文字可编辑的 SVG 和矢量 PDF，并把 CSV 与三个图文件的 SHA-256 校验值、来源类型和依赖一起写入 FIG 记录。轴标签使用 CSV 列名并显示单位，无量纲量填写 `1`。中文图在 Windows 可用微软雅黑，也可安装 Noto Sans CJK SC。SVG 编辑时需有图中字体。

沿时间或工况顺序排列的观测点可用默认折线，连线使用 CSV 行顺序。离散工况之间没有连续采样依据时用 `--mode scatter`。区间用与纵轴同单位的上下限列，纵坐标须位于区间内。同步声明区间含义，如“均值 ± 1 SD，n=5”或“95% CI，n=20”。区间由保留的数据或分析计算提供。图下注明 CSV 文件名，合成示例在图内标明。多组对比、复杂统计图和工程尺寸图保留专门的绘图脚本或 CAD 源文件，并登记资产和来源。

```powershell
cn-thesis --project "论文目录" plot data/raw/curve.csv --x time --y temperature --title "Temperature response" --origin measurement --x-unit s --y-unit K --depends-on SRC-0001
cn-thesis --project "论文目录" plot data/raw/run_summary.csv --x speed --y deviation --title "Deviation by speed" --origin measurement --x-unit rpm --y-unit mm --mode scatter --y-lower lower_mm --y-upper upper_mm --interval-label "95% CI, n=20 per speed" --depends-on SRC-0002
cn-thesis --project "论文目录" table RES-0001 RES-0002 --output data/processed/results.csv
cn-thesis --project "论文目录" table RES-0001 RES-0002 --output output/results.docx
```

`table` 从当前 RES 记录取值。CSV 保留原值、展示值、单位和证据状态。独立 DOCX 输出为可编辑三线表，跨页重复表头，数字按 RES 登记的展示精度右对齐。来源注列出结果记录、计算运行号、关联来源编号和证据状态，并标示合成输入或设计假设。原始数据和计算精度可从登记记录追溯。写进论文时使用学校模板的表题编号和正文交叉引用，并按论文最终字号、打印尺寸核查。

图表记录到 generated 后，按最终插图比例核查文字和单位、数值和区间、颜色和打印可辨性、与正文结论一致性以及留白、裁切。核对完成再更新 final。数字随登记结果修订后重生成，保留绘图数据、脚本和矢量图。

## 缺图请求

`asset-request request.json` 要求 title、asset_type、purpose、origin_kind、required_content、source_requirements、acceptance，可加入布局、尺寸、输出格式、depends_on。缺图状态为 missing；完整写明需要什么资料、图中显示什么、如何验收，不填装饰性占位图片假装完成。

AI 图像仅可用于明确标示的方法/概念示意。需要具体工具、外部运行或人工补充的请求，在不虚构完成状态的前提下交付给相应提供者。引用图先确认可用权限并按学校要求标注来源。

## Word 中的资产

使用工程相对路径嵌入图片，`{{CAPTION:FIG-0001}}` 生成图题，正文写 `图 {{REF:FIG-0001}}`。表题用 TAB，放在表格上方。新项目按章编号，图、表、式分别计数。图像使用留存的本地文件。

## 分组曲线与工程示意

长表每行一条观测。使用 `plot data/processed/design.csv --x thickness --y displacement --x-label 实际厚度 --y-label 端部挠度 --x-unit mm --y-unit mm --group series --title 厚度与挠度 --origin derived_calculation --depends-on FML-0003 --embedded`。同组按原始行序连线，先检查排序与回程。超过六组可分面，避免样式重复。图例同时用线型、标记和颜色区分。embedded 省去重复图题和来源，须在外部补充来源、合成身份、区间含义及样本量。最终插入后按学校字号检查，横纵比服务于比较，截轴须解释。

独立表格加 `--title` 可登记 TAB 编号。正文用可编辑表格加 RES 占位，复查每列单位、有效位数、缺失值符号、续表与正文结论。图表值变化时，先审阅新源数据再重绘和核对。

受力图应画支承、载荷方向、坐标与作用点、关键尺寸和截面方向。流程图标示流向、设备编号、边界和回流。电气图标示信号入出、单位和供电参考。保留 SVG、绘图脚本或 CAD 原件以及导出图，非比例图明确标注。示意图不能替代有比例、材料、尺寸公差及签审的正式加工图。
