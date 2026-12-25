"""Word chemistry, unit and continuous numbering check with explicit teaching assumptions."""
from pathlib import Path
from argparse import ArgumentParser

from thesis_core.storage import init_project, Project, write_json, read_config
from thesis_core.documents import build, render_pages
from thesis_core.science import compute, propagate_uncertainty

if __name__ == "__main__":
    cli = ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("--render", action="store_true")
    options = cli.parse_args()
    init_project(options.root, "碳酸钙分解的理论物料衡算", thesis_type="engineering-design")
    project = Project(options.root)
    profile = project.path("requirements/school-profile.yaml")
    write_json(profile, {**read_config(profile), "format": {"numbering": "continuous", "equation_layout": "right"}})
    spec = {"n": {"value": "2.00", "unit": "mol", "standard_uncertainty": "0.02"},
            "x": {"value": "0.80", "unit": "dimensionless", "standard_uncertainty": "0.01"}}
    mapping = {}
    for name, item in spec.items():
        bounds = {"min": 0, "max": 1} if name == "x" else {"min_exclusive": 0}
        entry = project.put({"kind": "assumption", "title": name, "value": item["value"], "unit": item["unit"],
                             "origin_kind": "design_assumption", "range": bounds, "basis": "教学条件，非实测"})
        mapping[name] = {"record_id": entry["id"]}
    formula = project.put({"kind": "formula", "title": "生成量", "variables": mapping, "assumptions": [],
                           "expression": "n*x", "latex": r"n_{\mathrm{CO}_2}=n_0 X", "output_unit": "mol"})
    result = compute(project, formula["id"], decimal_places=3)
    error = propagate_uncertainty({"inputs": spec, "expression": "n*x", "output_unit": "mol",
                                   "basis": "教学演示，给定相互独立的输入标准不确定度，不代表仪器标定"})
    assert result["display"]["value"] == "1.600" and abs(error["standard_uncertainty"]**2 - 0.000656) < 1e-14
    write_json(project.path("analysis/runs/uncertainty.json"), error)
    project.path("manuscript/chapters/01.md").write_text(r"""# 计量关系与假设

本例仅考察单一反应的计量关系。假设初始碳酸钙的物质的量为 $n_0=2.00\,\mathrm{mol}$，转化率为 $X=0.80$。二者均为教学给定值，未进行热分解试验。

$$\mathrm{CaCO}_{3}\,(\mathrm{s})\longrightarrow\mathrm{CaO}\,(\mathrm{s})+\mathrm{CO}_{2}\,(\mathrm{g})$$

反应式两侧的钙、碳、氧原子数分别为 1、1、3。每转化 1 mol 碳酸钙，对应生成 1 mol 二氧化碳。因此在 $0\leq X\leq 1$ 时，有

{{EQ:FML-0001}}

由式（{{REF:FML-0001}}）可得理论生成量为 {{RES-0001}} mol。另有 0.400 mol 碳酸钙未转化，反应前后所含碳元素的物质的量均为 2.00 mol。

## 输入不确定度的影响

假设两个输入独立，分别给定标准不确定度 $u(n_0)=0.02\,\mathrm{mol}$ 和 $u(X)=0.01$。对乘积作一阶线性化，得到

$$u_{\mathrm{c}}^2=X^2u^2(n_0)+n_0^2u^2(X).$$

两项方差贡献分别为 0.000256 和 0.000400 $\mathrm{mol}^2$，合成标准不确定度约为 0.026 mol。转化率项约占总方差的 61%，若需要降低预测不确定度，应优先核查转化率的测定或估计方法。

该估计未包含副反应和收集损失。理论生成量与装置实际回收量应分开报告，后者需要独立的回收效率证据。""", encoding="utf-8")
    manifest = build(project, render=options.render)
    if options.render:
        print(render_pages(project, dpi=95)["pages"])
    print(manifest["structure"])
