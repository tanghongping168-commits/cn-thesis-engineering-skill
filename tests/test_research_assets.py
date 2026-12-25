import csv

import pytest

from conftest import assumption, formula
from thesis_core.assets import plot_csv, result_table
from thesis_core.science import compute
from thesis_core.storage import ThesisError, sha256


def test_plot_preserves_sources_and_produces_editable_vectors(project):
    pytest.importorskip("matplotlib")
    from PIL import Image

    path = "data/raw/response.csv"
    source = project.path(path)
    source.write_text("time,temp,low,high\n2,20.2,19.8,20.8\n1,20.0,19.6,20.3\n", encoding="utf-8")
    options = dict(x="time", y="temp", x_unit="s", y_unit="°C", title="Thermal response",
                   origin="synthetic_example")
    asset = plot_csv(project, path, mode="scatter", y_lower="low", y_upper="high",
                     interval_label="Illustrative bounds", **options)
    assert asset["data"]["mode"] == "scatter"
    assert asset["data"]["y_interval"] == {
        "lower_column": "low", "upper_column": "high", "label": "Illustrative bounds",
    }
    files = {file["path"]: file["sha256"] for file in asset["files"]}
    assert files[path] == sha256(source)
    assert len(files) == 4
    svg = project.path("figures/editable/FIG-0001.svg").read_text(encoding="utf-8")
    assert "<text" in svg and "Illustrative bounds" in svg and "Synthetic example" in svg
    assert project.path("figures/exported/FIG-0001.pdf").read_bytes().startswith(b"%PDF-")
    with Image.open(project.path(asset["output_path"])) as png:
        assert png.info["dpi"] == pytest.approx((300, 300), abs=0.1)
    legacy = plot_csv(project, path, **options)
    assert legacy["data"]["mode"] == "line"
    assert "y_interval" not in legacy["data"]


def test_plot_rejects_inconsistent_bounds_before_export(project):
    pytest.importorskip("matplotlib")
    path = "data/raw/response.csv"
    project.path(path).write_text("time,temp,low,high\n1,20.0,20.1,20.3\n", encoding="utf-8")
    with pytest.raises(ThesisError, match="CSV line 2: expected lower <= y <= upper"):
        plot_csv(project, path, x="time", y="temp", x_unit="s", y_unit="°C", origin="measurement",
                 title="Thermal response", y_lower="low", y_upper="high", interval_label="Observed range")
    assert not project.path("figures/exported/FIG-0001.png").exists()
    assert not project.records()


def test_result_table_preserves_display_precision_and_provenance(project):
    docx = pytest.importorskip("docx")
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn

    parent = assumption(project, "0.1234", "kg")
    result = compute(project, formula(project, parent, unit="kg")["id"], decimal_places=3)
    ids = [result["id"]]
    path = "output/results.docx"
    result_table(project, ids, path)
    document = docx.Document(project.path(path))
    table = document.tables[0]
    assert [cell.text for cell in table.rows[1].cells] == ["产能计算", "0.123", "kg", result["id"]]
    assert table.rows[1].cells[1].paragraphs[0].alignment == WD_ALIGN_PARAGRAPH.RIGHT
    borders = table._tbl.xpath("./w:tblPr/w:tblBorders")[0]
    assert borders.find(qn("w:top")).get(qn("w:sz")) == "8"
    assert borders.find(qn("w:bottom")).get(qn("w:sz")) == "8"
    assert borders.find(qn("w:insideV")).get(qn("w:val")) == "nil"
    assert table.rows[0]._tr.xpath("./w:trPr/w:tblHeader")
    divider = table.rows[0].cells[0]._tc.xpath("./w:tcPr/w:tcBorders/w:bottom")[0]
    assert divider.get(qn("w:sz")) == "4"
    assert result["run_id"] in document.paragraphs[-1].text
    assert "含设计假设" in document.paragraphs[-1].text
    path = "output/results.csv"
    result_table(project, ids, path)
    with project.path(path).open(encoding="utf-8", newline="") as handle:
        exported = next(csv.DictReader(handle))
    assert (exported["原始数值"], exported["展示数值"]) == ("0.1234", "0.123")

    parent["value"] = "0.3"
    project.put(parent)
    with pytest.raises(ThesisError, match="Result missing or stale"):
        result_table(project, ids, "output/stale.docx")
