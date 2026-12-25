"""A clearly synthetic, runnable demo. It intentionally cannot pass thesis submission gates."""
from pathlib import Path
import argparse

from thesis_core.assets import plot_csv, result_table
from thesis_core.audit import audit
from thesis_core.documents import build, render_pages
from thesis_core.ingest import ingest
from thesis_core.science import compute
from thesis_core.storage import Project, init_project, read_config, write_json

def create_demo(root, render=False):
    init_project(root, "工科本科论文技能：合成演示工程")
    project = Project(root)
    source = project.path("requirements/task-book/demo-task.md")
    source.write_text("# 合成演示任务书\n\n仅用于技能验证，不是实际研究资料。\n\n假设年处理量100000吨、年运行时间8000小时。计算小时处理量。\n", encoding="utf-8")
    retained = ingest(project, source, role="task_book", origin="synthetic_example")["source"]
    parameters = []
    for title, value, unit in [("演示年处理量", "100000", "tonne"), ("演示年运行时间", "8000", "hour")]:
        parameters.append(project.put({"kind": "assumption", "title": title, "value": value, "unit": unit,
                                       "origin_kind": "synthetic_example", "basis": "合成演示任务书；不代表实测",
                                       "depends_on": [retained["id"]]}))
    formula = project.put({"kind": "formula", "title": "小时处理量", "expression": "mass/hours",
                           "latex": r"\dot{m}=\frac{M}{t}", "output_unit": "tonne/hour",
                           "variables": {"mass": {"record_id": parameters[0]["id"]}, "hours": {"record_id": parameters[1]["id"]}},
                           "assumptions": [p["id"] for p in parameters]})
    result = compute(project, formula["id"])
    project.put({"kind": "claim", "title": "演示设计结果", "origin_kind": "synthetic_example",
                 "text": "在合成任务书给定条件下，小时处理量为12.50吨每小时", "anchor": "<!-- claim:CLM-0001 -->",
                 "evidence_ids": [retained["id"]], "result_ids": [result["id"]], "core": True, "quantitative": True,
                 "conditions": "合成演示年处理量与运行时间", "support": "conditional"})
    data = project.path("data/raw/synthetic-sensitivity.csv")
    data.write_text("年处理量,小时处理量,lower,upper\n90000,11.25,11.00,11.50\n100000,12.50,12.25,12.75\n110000,13.75,13.50,14.00\n",
                    encoding="utf-8")
    asset = plot_csv(project, project.relative(data), x="年处理量", y="小时处理量",
                     title="合成设计情景比较", origin="synthetic_example", x_unit="t", y_unit="t/h",
                     mode="scatter", y_lower="lower", y_upper="upper", interval_label="上下限为合成情景范围",
                     dependencies=[result["id"]])
    table = result_table(project, [result["id"]], "output/editable-result-table.docx")
    config = read_config(project.config_path)
    config["frontmatter"] = {"author": "技能合成演示", "abstract_zh": "本工程用于验证证据台账、计算绑定与文档生成。所用数据均为合成示例，不能作为真实毕业论文证据。",
                            "abstract_en": "This synthetic example validates evidence records, calculation bindings and document production. It is not empirical research."}
    write_json(project.config_path, config)
    project.config = config
    project.path("manuscript/chapters/01-introduction.md").write_text(r"""# 工程问题与证据边界

本工程是技能的合成演示，用于检查计算与文档流程。任务书中的参数不代表实际生产数据。

## 计算方法

定义年处理量为 $M$，年运行时间为 $t$，小时处理量为 $\dot{m}$。分母应大于零；运行时间的定义应排除停车时段。

{{EQ:FML-0001}}

{{CAPTION:FML-0001}}

# 结果与局限

<!-- claim:CLM-0001 -->
根据式 {{REF:FML-0001}}，在合成演示任务书的条件下，小时处理量为 {{RES-0001}} 吨每小时。

| 量 | 符号 | 单位 | 来源 |
|:---|:---:|:---:|:---|
| 年处理量 | $M$ | t | 合成任务书 |
| 年运行时间 | $t$ | h | 合成任务书 |

: 表 1　演示输入参数

图 {{REF:FIG-0001}} 展示三种合成设计情景，上下限用于验证图形排版。

![合成参数示例](figures/exported/FIG-0001.png){width=12cm}

{{CAPTION:FIG-0001}}

## 适用范围

该计算只表达处理量与时间的定义关系。它不能证明反应转化率、设备可靠性或产品质量。

排版验证另用 $25\,{}^\circ\mathrm{C}$ 和 $\mathrm{SO}_4^{2-}$ 展示正体单位与化学离子。

$$2\,\mathrm{H}_2+\mathrm{O}_2\rightarrow2\,\mathrm{H}_2\mathrm{O}$$
""", encoding="utf-8")
    manifest = build(project, render=render)
    if render:
        render_pages(project)
    report = audit(project, "all", report="reviews/final-audit.json")
    return {"root": str(root), "result": result["display"]["value"], "asset": asset["id"],
            "document": manifest["docx"], "editable_table": table["path"],
            "audit_status": report["status"], "submission_ready": report["submission_ready"]}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    print(create_demo(args.root.resolve(), args.render))
