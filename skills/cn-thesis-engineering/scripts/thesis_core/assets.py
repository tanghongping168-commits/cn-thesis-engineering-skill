"""Generate scientific figures and result tables from retained project evidence."""
from __future__ import annotations

import csv
import io
import math
import re
from textwrap import fill

from .storage import ThesisError, atomic_write


def plot_csv(project, filename, *, x, y, title, origin, x_unit, y_unit, dependencies=None,
             mode="line", y_lower=None, y_upper=None, interval_label=None, group=None, x_label=None, y_label=None,
             embedded=False):
    try:
        from matplotlib import rc_context
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
        from matplotlib.font_manager import fontManager
    except ImportError as error:
        raise ThesisError("Scientific plots need science extra", 3) from error

    if mode not in {"line", "scatter"}:
        raise ThesisError("Plot mode must be line or scatter")
    if not x_unit.strip() or not y_unit.strip():
        raise ThesisError("Provide both axis units, using '1' for a dimensionless quantity")
    interval = any(part is not None for part in (y_lower, y_upper, interval_label))
    if interval and not (y_lower and y_upper and interval_label and interval_label.strip()):
        raise ThesisError("An interval requires both bound columns and a label describing the bounds")
    columns = [x, y, y_lower, y_upper] if interval else [x, y]
    series = {}
    source = project.path(filename)
    with source.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = reader.fieldnames or []
        if any(headers.count(column) != 1 for column in columns + ([group] if group else [])):
            raise ThesisError("CSV must contain each requested plot column exactly once")
        for row in reader:
            try:
                numbers = tuple(float(row[column] or "") for column in columns)
            except (ValueError, OverflowError) as error:
                raise ThesisError(f"CSV line {reader.line_num}: plot columns must contain finite numbers") from error
            if not all(math.isfinite(number) for number in numbers):
                raise ThesisError(f"CSV line {reader.line_num}: plot columns must contain finite numbers")
            if interval and not numbers[2] <= numbers[1] <= numbers[3]:
                raise ThesisError(f"CSV line {reader.line_num}: expected lower <= y <= upper")
            label = (row[group] or "").strip() if group else ""
            if group and not label:
                raise ThesisError(f"CSV line {reader.line_num}: missing series label")
            series.setdefault(label, []).append(numbers)
    if not series:
        raise ThesisError("CSV has no observations to plot")

    xlabel, ylabel = f"{x_label or x} ({x_unit})", f"{y_label or y} ({y_unit})"
    chinese = re.search(r"[\u3400-\u9fff]", f"{title}{xlabel}{ylabel}{source.name}{interval_label or ''}{''.join(series)}")
    source_note = f"来源 {source.name}" if chinese else f"Source: {source.name}"
    if origin == "synthetic_example":
        source_note = ("合成样例 · " if chinese else "Synthetic example · ") + source_note
    if interval:
        source_note += f"\n{interval_label.strip()}"
    font_family = ["DejaVu Sans"]
    if chinese:
        available = {font.name for font in fontManager.ttflist}
        cjk_font = next((name for name in ("Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC", "SimSun")
                         if name in available), None)
        if cjk_font is None:
            raise ThesisError("Chinese figure labels require an installed Chinese font such as Noto Sans CJK SC", 3)
        font_family = [cjk_font, *font_family]

    key = project.next_id("asset")
    svg = project.path(f"figures/editable/{key}.svg")
    png = project.path(f"figures/exported/{key}.png")
    pdf = project.path(f"figures/exported/{key}.pdf")
    if any(path.exists() for path in (svg, png, pdf)):
        raise ThesisError("Asset destination exists; register/reconcile it first")

    styles = [("#176288", "o", "-"), ("#BC4B09", "s", "--"), ("#007C60", "^", "-."),
              ("#824984", "D", ":"), ("#333333", "v", "--"), ("#976B00", "P", "-.")]
    note = "\n".join(fill(line, width=50 if chinese else 68) for line in source_note.splitlines())
    note_height = 0 if embedded else 0.20 * (note.count("\n") + 1)
    with rc_context({"font.family": font_family, "font.size": 10, "axes.linewidth": 0.8,
                     "svg.fonttype": "none", "pdf.fonttype": 42}):
        size = (5.25, 3.40) if embedded else (6.4, 4.2 + note_height)
        figure = Figure(figsize=size, layout="constrained", facecolor="white")
        figure.get_layout_engine().set(w_pad=0.10, h_pad=0.08)
        FigureCanvasAgg(figure)
        if embedded:
            axis = figure.subplots()
        else:
            axis, footer = figure.subplots(2, 1, gridspec_kw={"height_ratios": [3.8, note_height]})
            axis.set_title(title, loc="left", fontsize=11, fontweight="bold", pad=10)
            footer.set_axis_off()
            footer.text(0, 0.5, note, va="center", fontsize=8, color="#3e4b51", transform=footer.transAxes)
        for index, (label, points) in enumerate(series.items()):
            xx, yy, *limits = zip(*points)
            color, marker, linestyle = styles[index % len(styles)]
            axis.plot(xx, yy, color=color, marker=marker, label=label, markersize=4.5, linewidth=1.4,
                      linestyle=linestyle if mode == "line" else "none", zorder=3)
            if interval:
                lower, upper = limits
                yerr = [[value - low for value, low in zip(yy, lower)],
                        [high - value for value, high in zip(yy, upper)]]
                axis.errorbar(xx, yy, yerr=yerr, fmt="none", ecolor=color, elinewidth=0.95,
                              capsize=3, zorder=2)
        if group:
            axis.legend(frameon=False, loc="best", fontsize=9)
        axis.set(xlabel=xlabel, ylabel=ylabel)
        axis.spines[["top", "right"]].set_visible(False)
        axis.grid(axis="y", color="#d9e0e5", linewidth=0.55, zorder=0)
        svg.parent.mkdir(parents=True, exist_ok=True)
        png.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(svg)
        figure.savefig(png, dpi=300)
        figure.savefig(pdf)

    data = {"x": x, "y": y, "x_unit": x_unit, "y_unit": y_unit, "rows": sum(map(len, series.values())), "mode": mode}
    if group:
        data.update(group=group, series=list(series))
    if embedded or x_label or y_label:
        data.update(embedded=embedded, x_label=x_label, y_label=y_label, source_note=source_note)
    if interval:
        data["y_interval"] = {"lower_column": y_lower, "upper_column": y_upper, "label": interval_label.strip()}
    return project.put({"kind": "asset", "id": key, "title": title, "asset_type": "data_plot",
                        "origin_kind": origin, "status": "generated", "ai_image_allowed": False,
                        "purpose": "Show retained CSV observations", "output_path": project.relative(png),
                        "files": [project.relative(path) for path in (source, svg, png, pdf)],
                        "depends_on": dependencies or [], "data": data})


def result_table(project, result_ids, output, title=None):
    records = project.records()
    stale = project.freshness(records)
    rows = []
    for key in result_ids:
        row = records.get(key)
        if not row or row["kind"] != "result" or key in stale:
            raise ThesisError(f"Result missing or stale: {key}")
        rows.append(row)
    target = project.path(output)
    if target.suffix.lower() == ".docx":
        document = word_result_table(rows, records)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as handle:
            handle.write(document)
    else:
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(["ID", "名称", "原始数值", "展示数值", "单位", "证据状态"])
        for row in rows:
            writer.writerow([row["id"], row["title"], row["raw_value"], row["display"]["value"], row["unit"], row["support"]])
        atomic_write(target, stream.getvalue(), overwrite=False)
    result = {"path": output, "results": result_ids}
    if title:
        origins = {row["origin_kind"] for row in rows}
        origin = next(iter(origins)) if len(origins) == 1 else "derived_calculation"
        result["asset"] = project.put({"kind": "asset", "title": title, "asset_type": "table",
            "origin_kind": origin, "status": "generated", "ai_image_allowed": False,
            "purpose": "Report retained numerical results", "output_path": output,
            "files": [output], "depends_on": result_ids})
    return result


def word_result_table(rows, records):
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml import OxmlElement
        from docx.shared import Pt
    except ImportError as error:
        raise ThesisError("Editable Word tables need documents extra", 3) from error

    from .audit import closure
    from .documents import apply_three_line_table, configure_styles

    document = Document()
    configure_styles(document, {"format": {"body_size_pt": 10.5, "line_spacing": 1.15}})
    document.styles["Normal"].paragraph_format.space_after = Pt(4)
    caption = document.add_paragraph("工程计算与观测结果")
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.keep_with_next = True
    table = document.add_table(rows=1, cols=4)
    header = table.rows[0]
    header._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for cell, name in zip(header.cells, ("结果名称", "数值", "单位", "结果编号")):
        cell.text = name
        cell.paragraphs[0].runs[0].bold = True
    for row in rows:
        table_row = table.add_row()
        table_row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for cell, value in zip(table_row.cells, (row["title"], row["display"]["value"], row["unit"], row["id"])):
            cell.text = str(value)
        table_row.cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    apply_three_line_table(table)
    for row in rows:
        ancestry = closure(row["id"], records)
        sources = sorted(key for key in ancestry if records[key]["kind"] == "source")
        origins = {records[key].get("origin_kind") for key in ancestry}
        details = [row["origin_kind"], f"证据状态 {row['support']}"]
        if row.get("run_id"):
            details.append(row["run_id"])
        if sources:
            details.append("原始来源 " + "、".join(sources))
        if "synthetic_example" in origins:
            details.append("含合成输入")
        elif "design_assumption" in origins:
            details.append("含设计假设")
        document.add_paragraph(f"来源 {row['id']}（{'，'.join(details)}）")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
