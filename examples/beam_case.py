"""Reproducible design exercise. All loads, dimensions and limits are teaching assumptions."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import shutil

from thesis_core.assets import plot_csv, result_table
from thesis_core.documents import build
from thesis_core.ingest import ingest
from thesis_core.science import compute, sensitivity, symbolic_equal
from thesis_core.storage import Project, init_project, read_config, write_json
from thesis_core.writing import plan

TITLE = "厚度负偏差对矩形悬臂梁刚度选型的影响"
PAPER = "基于MATLAB的悬臂梁大变形分析"
BIB = """@article{wang2015,
  title = {基于{MATLAB}的悬臂梁大变形分析},
  author = {王逸维 and 王杰 and 沈杰 and 陈梦羽 and 余晓平},
  journal = {力学与实践}, year = {2015}, volume = {37}, number = {6},
  pages = {750--753}, doi = {10.6052/1000-0879-14-312}, language = {zh-CN}
}
"""


def diagram(p, parameters):
    from matplotlib import rc_context
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle
    with rc_context({"font.family": "DejaVu Sans", "mathtext.fontset": "stix", "svg.fonttype": "none",
                     "pdf.fonttype": 42, "font.size": 12}):
        fig = Figure(figsize=(6.4, 1.92))
        ax = fig.add_axes((0, 0, 1, 1))
        ax.set(xlim=(-1.1, 11.8), ylim=(-1.8, 2.15))
        ax.axis("off")
        color, steel = "#1A394E", "#E3EEF2"
        ax.add_patch(Rectangle((0, -.14), 7, .28, facecolor=steel, edgecolor=color, linewidth=1.4))
        ax.add_patch(Rectangle((-.45, -.86), .45, 1.72, facecolor="white", edgecolor=color, hatch="///"))
        ax.plot([0, 0], [-.88, .88], color=color, lw=2)
        ax.plot([0, 7.2], [0, 0], color=color, linestyle="-.", lw=.65)
        ax.plot([9.1, 11.1], [0, 0], color=color, linestyle="-.", lw=.65)
        ax.annotate("", xy=(7, .12), xytext=(7, 1.55), arrowprops={"arrowstyle": "-|>", "lw": 1.6, "color": "#B34409"})
        ax.text(6.8, 1.36, r"$F=15\ \mathrm{N}$", ha="right", color="#B34409")
        ax.text(3.5, .5, r"$E=200\ \mathrm{GPa}$", ha="center", color=color)
        ax.add_patch(Rectangle((9.2, -.27), 1.8, .54, facecolor=steel, edgecolor=color, linewidth=1.3))
        ax.plot([9, 11.2], [0, 0], color=color, linestyle="-.", lw=.65)
        for start, end, height, label in [(0, 7, -.14, r"$L=200\ \mathrm{mm}$"), (9.2, 11, -.27, r"$b=20\ \mathrm{mm}$")]:
            for x in (start, end):
                ax.plot([x, x], [height - .08, -1.13], color=color, lw=.65)
            ax.annotate("", xy=(start, -.96), xytext=(end, -.96), arrowprops={"arrowstyle": "<->", "color": color})
            ax.text((start + end) / 2, -1.49, label, ha="center", color=color)
        for y in (-.27, .27):
            ax.plot([11.05, 11.6], [y, y], color=color, lw=.65)
            ax.annotate("", xy=(11.39, y), xytext=(11.39, 4*y), arrowprops={"arrowstyle": "->", "color": color})
        ax.text(11.57, -.06, "$h$", color=color)
        ax.text(10.1, .79, r"$A=b h$", ha="center", color=color)
        paths = ["figures/editable/FIG-0001.svg", "figures/exported/FIG-0001.png", "figures/exported/FIG-0001.pdf"]
        for name in paths:
            fig.savefig(p.path(name), dpi=300)
    shutil.copyfile(__file__, p.path("analysis/scripts/beam_case.py"))
    p.put({"kind": "asset", "asset_type": "schematic", "origin_kind": "design_assumption",
           "title": "悬臂梁受力与矩形截面示意（非比例）", "purpose": "定义力、约束、跨度和弯曲方向",
           "files": paths + ["analysis/scripts/beam_case.py"], "output_path": paths[1], "status": "generated",
           "ai_image_allowed": False, "depends_on": list(parameters.values())})


def setup(p):
    if p.chapter_files() or p.records("formula"):
        raise ValueError("Use a fresh exercise workspace or --rebuild for the generated draft")
    p.path("sources/bibliography.bib").write_text(BIB, encoding="utf-8")
    if not p.records("source"):
        src = ingest(p, p.path("sources/bibliography.bib"), title=PAPER, citekey="wang2015", access="metadata")
        print("Only metadata retained", src["source"]["id"])
    spec = p.path("requirements/task-book/teaching-brief.md")
    spec.write_text("教学假设。梁宽 20 mm，跨度 200 mm，力 15 N，弹性模量 200 GPa，挠度上限 1.00 mm。"
                    "名义厚度 5.0、5.5、6.0 mm，负偏差限 0.10 mm。比较满足刚度要求的最薄备选。", encoding="utf-8")
    task = ingest(p, spec, origin="design_assumption", role="task_book")["source"]["id"]
    plan(p)
    inputs = {}
    for symbol, value, unit in [("b", "20", "mm"), ("h", "5.0", "mm"), ("L", "200", "mm"),
                                ("F", "15", "N"), ("E", "200", "GPa"), ("limit", "1.00", "mm"),
                                ("h1", "4.9", "mm"), ("h2", "5.4", "mm"), ("h3", "5.9", "mm")]:
        inputs[symbol] = p.put({"kind": "assumption", "title": symbol, "value": value, "unit": unit,
                                "origin_kind": "design_assumption", "range": {"min_exclusive": "0"},
                                "basis": "教学任务书第 1 行，h1 至 h3 为名义厚度减去负偏差限", "depends_on": [task]})["id"]
    diagram(p, inputs)
    def model(title, expression, latex, mapping, unit):
        rec = p.put({"kind": "formula", "title": title, "expression": expression, "latex": latex,
                     "variables": {k: {"record_id": v} for k, v in mapping.items()}, "assumptions": [],
                     "output_unit": unit})
        return compute(p, rec["id"], decimal_places=4)
    inertia = model("截面二次矩", "b*h**3/12", r"I=\frac{b h^3}{12}", {k: inputs[k] for k in ("b", "h")}, "mm**4")
    common = {k: inputs[k] for k in ("F", "L", "E")}
    nominal = model("名义端挠度", "F*L**3/(3*E*I)", r"\delta=\frac{F L^3}{3 E I}",
                    {**common, "I": inertia["id"]}, "mm")
    results = []
    for index in range(1, 4):
        results.append(model(f"方案 {index} 下限厚度端挠度", "4*F*L**3/(E*b*h**3)",
                             r"\delta=\frac{4 F L^3}{E b h^3}", {**common, "b": inputs["b"], "h": inputs[f"h{index}"]}, "mm"))
    direct = symbolic_equal("F*L**3/(3*E*(b*h**3/12))", "4*F*L**3/(E*b*h**3)", ["F", "L", "E", "b", "h"])
    scan = sensitivity(p, "FML-0003", "h", [f"{n/10:.1f}" for n in range(49, 61)], "data/processed/scan.csv")
    with p.path("data/processed/design.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["thickness", "displacement", "series"])
        for item in scan["scenarios"]:
            writer.writerow([item["input"], item["result"], "计算挠度"])
        for t in ("4.9", "6.0"):
            writer.writerow([t, 1, "挠度限值"])
    plot_csv(p, "data/processed/design.csv", x="thickness", y="displacement", x_unit="mm", y_unit="mm",
             x_label="实际厚度", y_label="端部挠度", group="series", title="实际厚度与端部挠度的关系",
             origin="derived_calculation", dependencies=["FML-0003", inputs["limit"]], embedded=True)
    result_table(p, [r["id"] for r in results], "output/scenarios.docx", title="候选厚度在负偏差限处的刚度校核")
    # Independent midpoint integration of bending moment times unit-load moment, all in N and mm.
    validation = []
    for n in (4, 8, 16):
        dx = 200 / n
        integral = sum(15 * (200 - (i + .5) * dx)**2 * dx for i in range(n)) / (200000 * (20*5**3 / 12))
        relative = abs(integral / float(nominal["raw_value"]) - 1)
        assert abs(relative - 1/(4*n*n)) < 1e-13
        validation.append({"n": n, "value_mm": integral, "relative_error": relative})
    threshold = (4*15*200**3 / (200000*20*1.0))**(1/3)
    assert float(results[0]["raw_value"]) > 1 > float(results[1]["raw_value"]) > float(results[2]["raw_value"])
    write_json(p.path("analysis/runs/independent.json"), {"symbolic": direct, "quadrature": validation,
                                                         "threshold_mm": threshold, "frontier_nominal_mm": threshold+.1})
    p.put({"kind": "claim", "title": "下偏差改变刚度选型", "text": "列出的候选中，5.5 mm 为满足挠度约束的最薄名义厚度",
           "anchor": "<!-- claim:CLM-0001 -->", "origin_kind": "derived_calculation", "core": True, "quantitative": True,
           "conditions": "教学任务书中的几何、载荷、刚性固支及线弹性假设", "support": "conditional",
           "result_ids": [r["id"] for r in results], "evidence_ids": [task]})
    profile = p.path("requirements/school-profile.yaml")
    write_json(profile, {**read_config(profile), "citation_style": "gbt7714-2025-numeric",
               "format": {"numbering": "chapter", "number_separator": "-", "equation_layout": "right",
                          "chapter_new_page": True, "header_text": "工程力学　　悬臂梁刚度选型算例", "line_spacing": 1.32}})
    write_json(p.config_path, {**p.config, "frontmatter": {
        "major": "工程力学　教学算例", "date": "2026 年 12 月",
        "abstract_zh": "以三种名义厚度的等宽矩形悬臂梁为例，考察厚度负偏差是否会改变按端部挠度进行的选型。在末端集中力为 15 N、跨度为 200 mm、允许挠度为 1.00 mm 的教学工况下，采用线弹性小挠度模型计算，并用单位载荷法的数值积分复核解析式。\n\n名义厚度为 5.0 mm 时，端挠度为 {{RES-0002}} mm。厚度减至 4.9 mm 后，端挠度增至 {{RES-0003}} mm，超过给定限值。考虑 0.10 mm 的厚度负偏差后，5.5 mm 是三个候选中满足刚度约束的最薄规格。该选择依赖理想固支和材料参数，尚需独立校核强度及连接柔度。",
        "keywords_zh": ["悬臂梁", "挠度", "厚度公差", "刚度设计", "数值积分"],
        "abstract_en": "This design exercise examines whether a negative thickness tolerance changes the choice among three rectangular cantilevers. A 15 N transverse tip load acts on a 200 mm span. The allowable tip displacement is 1.00 mm. A small-deflection model is checked by numerical integration using a unit load.\n\nAt a nominal thickness of 5.0 mm, the calculated tip displacement is {{RES-0002}} mm. At the lower thickness limit of 4.9 mm, it reaches {{RES-0003}} mm and exceeds the allowable value. With a negative tolerance of 0.10 mm, the 5.5 mm option is the thinnest of the three that satisfies the stiffness constraint. Strength and support compliance require separate checks.",
        "keywords_en": ["cantilever beam", "deflection", "thickness tolerance", "stiffness design", "numerical integration"]}})
    for chapter in sorted(Path(__file__).with_name("beam").glob("*.md")):
        shutil.copyfile(chapter, p.path("manuscript/chapters/" + chapter.name))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--rebuild", action="store_true", help="Rebuild from existing exercise chapters without modifying them")
    args = parser.parse_args()
    if not args.rebuild:
        if not (args.workspace / "thesis.yaml").exists():
            init_project(args.workspace, TITLE)
        setup(Project(args.workspace))
    manifest = build(Project(args.workspace), render=args.render)
    print(manifest["structure"], manifest["render"])
