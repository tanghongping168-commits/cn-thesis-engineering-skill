import pytest

from conftest import assumption, formula
from thesis_core.audit import audit
from thesis_core.delivery import deliver
from thesis_core.ingest import ingest
from thesis_core.results import import_results
from thesis_core.science import compute, propagate_uncertainty
from thesis_core.storage import ThesisError

def test_formula_domain_blocks_zero_denominator_before_execution(project):
    model = formula(project, assumption(project, "0", "hour"), "1/capacity", "1/hour")
    model["domain"] = {"capacity": {"min_exclusive": 0}}
    project.put(model)
    with pytest.raises(ThesisError, match="min_exclusive"):
        compute(project, model["id"])
    assert not project.records("run")

def test_uncertainty_covariance_and_units():
    request = {"expression": "a+b", "inputs": {"a": {"value": "10", "unit": "kg", "standard_uncertainty": "3"},
                                                "b": {"value": "20", "unit": "kg", "standard_uncertainty": "4"}},
               "output_unit": "kg", "basis": "Test fixture standard uncertainties; independent inputs"}
    result = propagate_uncertainty(request)
    assert result["nominal_value"] == 30 and result["standard_uncertainty"] == 5
    request["covariance"] = [[9, 30], [30, 16]]
    with pytest.raises(ThesisError, match="positive"):
        propagate_uncertainty(request)

def test_delivery_blocks_false_submission_but_allows_labelled_draft(project):
    with pytest.raises(ThesisError, match="gates"):
        deliver(project)
    result = deliver(project, draft=True)
    assert result["status"] == "draft" and not result["submission_ready"]
    from zipfile import ZipFile
    with ZipFile(project.path(result["path"])) as archive:
        assert "DELIVERY_MANIFEST.json" in archive.namelist()
        assert not any(name.startswith("sources/originals") for name in archive.namelist())

def test_raw_measurement_import_and_independent_row_check(project):
    data = project.path("data/raw/measurements.csv")
    data.write_text("title,value,unit\nTest fixture load,10.125,kg\n", encoding="utf-8")
    source = ingest(project, data, origin="measurement", role="data", access="raw_data")["source"]
    log = project.path("analysis/runs/test-log.txt")
    log.write_text("Test fixture run log, not actual research", encoding="utf-8")
    run = project.put({"kind": "run", "title": "Measurement fixture", "method": "test data import", "execution": "pass",
                       "environment": {"fixture": True}, "outputs": {}, "files": [project.relative(log)]})
    result = import_results(project, project.relative(data), source["id"], run["id"], "measurement")["results"][0]
    assert result["formula_id"] is None and result["display"]["value"] == "10.125"
    report = audit(project, "calculation")
    assert "raw-method-unreviewed" in {f["code"] for f in report["findings"]}
    result["raw_value"] = "11"
    project.put(result)
    assert "raw-row-mismatch" in {f["code"] for f in audit(project, "calculation")["findings"]}

def test_simulation_import_cannot_use_unexecuted_protocol(project):
    data = project.path("data/raw/simulation.csv")
    data.write_text("title,value,unit\nfixture,10,kg\n", encoding="utf-8")
    source = ingest(project, data, origin="simulation", role="data", access="raw_data")["source"]
    run = project.put({"kind": "run", "title": "Planned simulation", "method": "external-protocol", "execution": "not_run",
                       "environment": {}, "outputs": {}})
    with pytest.raises(ThesisError, match="executed"):
        import_results(project, project.relative(data), source["id"], run["id"], "simulation")

def test_stage_checkpoint_preserved_by_refresh(project):
    from thesis_core.workflow import set_stage
    with pytest.raises(ThesisError, match="evidence"):
        set_stage(project, "intake", "done", "No real files", [])
    set_stage(project, "planning", "needs_review", "Task constraints recorded", ["thesis.yaml"])
    checkpoint = project.refresh()
    assert checkpoint["stage"] == "planning" and checkpoint["status"] == "needs_review"
