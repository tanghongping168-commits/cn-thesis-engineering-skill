import pytest

from thesis_core.storage import Project, init_project

@pytest.fixture
def project(tmp_path):
    root = tmp_path / "中文 论文工程"
    init_project(root, "测试工程")
    return Project(root)

def assumption(project, value="100000", unit="tonne/year", origin="design_assumption"):
    return project.put({"kind": "assumption", "title": "设计产能", "origin_kind": origin,
                        "value": value, "unit": unit, "basis": "测试任务书明确给定；不是测量"})

def formula(project, parent, expression="capacity", unit="tonne/year"):
    return project.put({"kind": "formula", "title": "产能计算", "expression": expression,
                        "latex": r"P=P_0", "variables": {"capacity": {"record_id": parent["id"]}},
                        "output_unit": unit, "assumptions": [parent["id"]]})

def claim(project, result, *, origin="derived_calculation", support="conditional"):
    return project.put({"kind": "claim", "title": "产能结论", "origin_kind": origin,
                        "text": "在设计条件下得到产能计算值", "anchor": "<!-- claim:CLM-0001 -->",
                        "evidence_ids": [], "result_ids": [result["id"]], "core": True,
                        "quantitative": True, "conditions": "给定年运行时间和处理能力", "support": support})
