from fractions import Fraction

import pytest

from conftest import assumption, formula
from thesis_core.audit import audit
from thesis_core.science import check_engineering_case, compute, evaluate, propagate_uncertainty, symbolic_equal, unit_check
from thesis_core.storage import ThesisError
from thesis_core.writing import comparison_change

def test_exact_arithmetic_and_display(project):
    result = compute(project, formula(project, assumption(project, "0.1", "kg"), "capacity*3", "kg")["id"], decimal_places=2)
    assert result["raw_value"] == "0.3"
    assert result["exact_value"] == {"numerator": 3, "denominator": 10}
    assert result["support"] == "conditional" and result["checks"]["model"] == "not_run"

def test_E06_repeated_arithmetic_does_not_override_unit_error(project):
    model = formula(project, assumption(project, "3", "kg"), "capacity", "kW")
    with pytest.raises(ThesisError, match="Dimension"):
        compute(project, model["id"])
    assert unit_check("m*m", {"m": {"value": "2", "unit": "meter"}}, "meter**2")["status"] == "pass"
    assert unit_check("m**2", {"m": {"value": "2", "unit": "meter"}}, "meter**2")["status"] == "pass"

def test_unit_scale_conversion(project):
    result = compute(project, formula(project, assumption(project, "2", "tonne"), "capacity", "kg")["id"])
    assert result["raw_value"] == "2000.0" or result["raw_value"] == "2000"

def test_unit_conversion_preserves_decimal_input_precision(project):
    result = compute(project, formula(project, assumption(project, "1.234567890123456789", "tonne"), "capacity", "kg")["id"])
    assert result["raw_value"] == "1234.567890123456789"

def test_unit_aware_arithmetic_and_reaudit_of_old_results(project):
    model = formula(project, assumption(project, "1", "m"), "capacity-b", "m")
    smaller = assumption(project, "1", "cm")
    model["variables"]["b"] = {"record_id": smaller["id"]}
    model["assumptions"].append(smaller["id"])
    project.put(model)
    result = compute(project, model["id"])
    assert result["raw_value"] == "0.99"
    assert result["exact_value"] == {"numerator": 99, "denominator": 100}
    result["raw_value"] = "0"
    result["display"]["value"] = "0.00"
    project.put(result)
    report = audit(project, scope="calculation")
    assert "recalculation-mismatch" in {finding["code"] for finding in report["findings"]}

def test_temperature_offset_and_uncertainty_units(project):
    model = formula(project, assumption(project, "0", "degC"), "capacity", "kelvin")
    assert compute(project, model["id"])["raw_value"] == "273.15"
    report = propagate_uncertainty({
        "expression": "a-b",
        "inputs": {"a": {"value": "1", "unit": "m", "standard_uncertainty": "0.03"},
                   "b": {"value": "100", "unit": "cm", "standard_uncertainty": "4"}},
        "output_unit": "m", "basis": "Illustrative independent inputs",
    })
    assert report["nominal_value"] == 0
    assert report["jacobian"] == [1, -0.01]
    assert report["standard_uncertainty"] == pytest.approx(0.05)

def test_unit_aware_sqrt_and_incompatible_dimensions():
    inputs = {"a": {"value": "4", "unit": "cm**2"}}
    assert unit_check("sqrt(a)", inputs, "m")["converted_value"] == "0.02"
    assert unit_check("a", inputs, "kW")["status"] == "fail"

def test_E14_math_object_can_still_be_wrong():
    assert symbolic_equal("(a+b)**2", "a*a+2*a*b+b*b", ["a", "b"])["status"] == "pass"
    assert symbolic_equal("(a+b)**2", "a*a+b*b", ["a", "b"])["status"] == "fail"

@pytest.mark.parametrize("expression", ["__import__('os')", "x.__class__", "[1,2]", "True", "2**1000000", "1/0", "sqrt(-1)"])
def test_expression_bounds_and_no_code_execution(expression):
    with pytest.raises(ThesisError):
        evaluate(expression, {})

def test_E03_E05_chemical_constraints_find_original_failure_classes():
    report = check_engineering_case({
        "heat_exchangers": [{"id": "HX", "hot_mass_kg_s": 1, "hot_cp_kj_kg_k": 2, "hot_in_c": 80, "hot_out_c": 40,
                             "cold_mass_kg_s": 1, "cold_cp_kj_kg_k": 1, "cold_in_c": 20, "cold_out_c": 70}],
        "equipment": [{"id": "P", "unit_capacity": 40, "operating_units": 2, "required_capacity": 100, "installed_units": 2, "standby_units": 1}],
        "reactors": [{"id": "R", "working_volume_m3": 1, "operating_units": 1, "complete_stream_m3_h": 3, "required_residence_h": 1}],
        "heaters": [{"id": "H", "mass_kg_s": 1, "cp_kj_kg_k": 2, "outlet_c": 60, "actual_inlet_c": 40, "reported_kw": 80}],
        "reaction_model": {"claims_high_ffa": True, "includes_ffa": False},
        "parameters": [{"name": "r_meoh", "configured": 6, "used": 3}], "product_meets_standard": True})
    assert report["status"] == "fail"
    assert {"heat-balance-mismatch", "insufficient-operating-capacity", "installed-standby-conflict", "insufficient-residence-time",
            "enthalpy-reference-double-count", "ffa-model-incomplete", "configuration-not-applied", "quality-claim-without-measurements"} <= {f["code"] for f in report["findings"]}

def test_empty_domain_check_cannot_pass():
    assert check_engineering_case({})["status"] == "fail"

def test_percentage_direction_and_zero_baseline():
    assert comparison_change(8, 10, higher_is_better=False)["improvement_percent"] == "20.0"
    assert comparison_change(12, 10)["improvement_percent"] == "20.0"
    with pytest.raises(ThesisError):
        comparison_change(1, 0)

def test_fraction_parser_no_binary_float_drift():
    assert evaluate("a/3", {"a": Fraction("0.3")}) == Fraction("0.1")
