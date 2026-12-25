"""Bounded arithmetic, symbolic/unit checks, and traceable scientific execution."""
from __future__ import annotations

import ast
from decimal import Decimal, localcontext, ROUND_HALF_UP
from fractions import Fraction
import math
import platform
import sys

from .storage import ThesisError, signature, write_json

OPERATIONS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b,
              ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b}

def parse_expression(expression):
    if len(expression) > 5000:
        raise ThesisError("Expression exceeds 5000 characters")
    try:
        root = ast.parse(expression, mode="eval")
    except SyntaxError as error:
        raise ThesisError(f"Invalid expression: {error.msg}") from error
    if len(list(ast.walk(root))) > 1000:
        raise ThesisError("Expression is too complex")
    allowed = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Name, ast.Load, ast.Constant,
               ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.UAdd, ast.USub, ast.Call)
    for node in ast.walk(root):
        if not isinstance(node, allowed):
            raise ThesisError(f"Unsupported expression syntax: {type(node).__name__}")
        if isinstance(node, ast.Call) and (not isinstance(node.func, ast.Name) or node.func.id not in {"sqrt", "log", "exp", "sin", "cos", "abs"} or len(node.args) != 1 or node.keywords):
            raise ThesisError("Only bounded one-argument mathematical functions are supported")
        if isinstance(node, ast.Constant) and (isinstance(node.value, bool) or not isinstance(node.value, (int, float))):
            raise ThesisError("Only real numeric literals are accepted")
        if isinstance(node, ast.Constant) and (not math.isfinite(node.value) or abs(node.value) > 1e100):
            raise ThesisError("Numeric literal is nonfinite or exceeds the supported magnitude")
    return root

def evaluate(expression, variables, *, symbolic=False, units=False):
    root = parse_expression(expression)
    if symbolic:
        try:
            import sympy as sp
        except ImportError as error:
            raise ThesisError("Symbolic checks need SymPy", 3) from error
        functions = {"sqrt": sp.sqrt, "log": sp.log, "exp": sp.exp, "sin": sp.sin, "cos": sp.cos, "abs": sp.Abs}
        def number(value):
            return sp.Rational(str(value))
    else:
        functions = {"sqrt": math.sqrt, "log": math.log, "exp": math.exp, "sin": math.sin, "cos": math.cos, "abs": abs}
        if units:
            functions["sqrt"] = lambda value: value ** Fraction(1, 2)
        def number(value):
            return Fraction(str(value))
    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant):
            return number(ast.get_source_segment(expression, node) if isinstance(node.value, float) else node.value)
        if isinstance(node, ast.Name):
            if node.id not in variables:
                raise ThesisError(f"Undefined symbol: {node.id}")
            return variables[node.id]
        if isinstance(node, ast.UnaryOp):
            value = visit(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.BinOp):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow):
                magnitude = left.magnitude if hasattr(left, "magnitude") else left
                if not symbolic and (abs(float(right)) > 1000 or abs(float(magnitude)) > 1e100):
                    raise ThesisError("Power exceeds computation limits")
                if symbolic and right.is_number and abs(float(right)) > 1000:
                    raise ThesisError("Symbolic exponent exceeds computation limits")
                return left ** right
            return OPERATIONS[type(node.op)](left, right)
        if isinstance(node, ast.Call):
            return functions[node.func.id](visit(node.args[0]))
        raise ThesisError("Unsupported arithmetic")
    try:
        answer = visit(root)
        if not symbolic and not units and not math.isfinite(float(answer)):
            raise ThesisError("Nonfinite calculation result")
        return answer
    except (ZeroDivisionError, ValueError, OverflowError, TypeError) as error:
        raise ThesisError(f"Calculation domain error: {error}", 1) from error

def decimal_string(value):
    with localcontext() as context:
        context.prec = 40
        if isinstance(value, Fraction):
            result = Decimal(value.numerator) / Decimal(value.denominator)
        else:
            result = Decimal(str(value))
        if not result.is_finite():
            raise ThesisError("Nonfinite result")
        return str(+result)

def display_value(value, decimal_places=2):
    if not 0 <= decimal_places <= 15:
        raise ThesisError("decimal_places must be between 0 and 15")
    with localcontext() as context:
        context.prec = 80
        return str(Decimal(decimal_string(value)).quantize(Decimal(1).scaleb(-decimal_places), rounding=ROUND_HALF_UP))

def unit_inputs(inputs):
    try:
        import pint
    except ImportError as error:
        raise ThesisError("Unit checks need Pint", 3) from error
    registry = pint.UnitRegistry(non_int_type=Fraction)
    values = {key: registry.Quantity(Fraction(str(item["value"])), item["unit"]) for key, item in inputs.items()}
    return registry, values

def evaluate_quantity(expression, registry, values, output_unit):
    from pint.errors import DimensionalityError

    try:
        calculated = evaluate(expression, values, units=True)
        if not hasattr(calculated, "to"):
            calculated = registry.Quantity(calculated)
        return calculated.to(output_unit)
    except DimensionalityError as error:
        raise ThesisError(f"Incompatible units in expression or target {output_unit!r}") from error

def checked_quantity(expression, inputs, output_unit):
    try:
        registry, values = unit_inputs(inputs)
        converted = evaluate_quantity(expression, registry, values, output_unit)
        if isinstance(converted.magnitude, complex):
            raise ThesisError("Nonreal calculation result")
        # Pint's default formatter cannot render Fraction powers on Python 3.10–3.12.
        dimensions = " * ".join(name if power == 1 else f"{name} ** {power}"
                                 for name, power in converted.dimensionality.items())
        report = {"status": "pass", "converted_value": decimal_string(converted.magnitude),
                  "unit": output_unit, "dimensionality": dimensions or "dimensionless"}
        return converted.magnitude, report
    except ThesisError as error:
        if error.code == 3:
            raise
        return None, {"status": "fail", "error": str(error), "unit": output_unit}
    except Exception as error:
        return None, {"status": "fail", "error": str(error), "unit": output_unit}

def unit_check(expression, inputs, output_unit):
    return checked_quantity(expression, inputs, output_unit)[1]

def symbolic_equal(left, right, variable_names):
    try:
        import sympy as sp
    except ImportError as error:
        raise ThesisError("Symbolic checks need SymPy", 3) from error
    variables = {name: sp.Symbol(name, real=True) for name in variable_names}
    delta = sp.simplify(evaluate(left, variables, symbolic=True) - evaluate(right, variables, symbolic=True))
    return {"status": "pass" if delta == 0 else "fail", "difference": str(delta),
            "limitation": "Algebraic identity only; domain and physical applicability need separate review"}

def formula_inputs(formula, rows, stale, overrides=None):
    inputs = {}
    for name, specification in formula["variables"].items():
        record_id = specification["record_id"]
        parent = rows.get(record_id)
        if not parent or parent["kind"] not in {"assumption", "result"}:
            raise ThesisError(f"Input {name} needs an assumption or result record")
        if record_id in stale:
            raise ThesisError(f"Input is stale: {record_id}", 1)
        value = (overrides or {}).get(name, parent.get("raw_value", parent.get("value")))
        number = Decimal(str(value))
        if not number.is_finite():
            raise ThesisError(f"Nonfinite input {name}")
        for boundaries in (parent.get("range") or {}, formula.get("domain", {}).get(name, {})):
            for bound, limit in boundaries.items():
                if bound not in {"min", "max", "min_exclusive", "max_exclusive"}:
                    raise ThesisError(f"Unknown input bound {bound!r} for {name}")
                limit = Decimal(str(limit))
                valid = {"min": number >= limit, "max": number <= limit,
                         "min_exclusive": number > limit, "max_exclusive": number < limit}[bound]
                if not valid:
                    raise ThesisError(f"Input {name} violates {bound}={limit}", 1)
        inputs[name] = {"record_id": record_id, "value": value, "unit": parent["unit"], "signature": signature(parent)}
    return inputs


def sensitivity(project, formula_id, variable, values, output=None):
    import csv
    import io
    from .storage import atomic_write
    rows = project.records()
    formula = rows.get(formula_id, {})
    stale = project.freshness(rows)
    if variable not in formula.get("variables", {}) or formula_id in stale:
        raise ThesisError("Use a current formula and one of its direct variables")
    inputs = formula_inputs(formula, rows, stale)
    registry, quantities = unit_inputs(inputs)
    baseline = evaluate_quantity(formula["expression"], registry, quantities, formula["output_unit"]).magnitude
    scenarios = []
    for value in values:
        test = formula_inputs(formula, rows, stale, {variable: str(value)})
        varied = registry.Quantity(Fraction(test[variable]["value"]), inputs[variable]["unit"])
        result = evaluate_quantity(formula["expression"], registry, {**quantities, variable: varied},
                                   formula["output_unit"]).magnitude
        scenarios.append({"input": str(value), "result": decimal_string(result),
                          "relative_change_pct": decimal_string((result - baseline) / abs(baseline) * 100) if baseline else None})
    report = {"formula_id": formula_id, "formula_signature": signature(formula), "inputs": inputs,
              "variable": variable, "input_unit": inputs[variable]["unit"], "output_unit": formula["output_unit"],
              "baseline": decimal_string(baseline), "scenarios": scenarios,
              "scope": "one direct input varied, others held fixed; conditional scenarios, no probability assigned"}
    if output:
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=["input", "result", "relative_change_pct"])
        writer.writeheader()
        writer.writerows(scenarios)
        atomic_write(project.path(output), stream.getvalue(), overwrite=False)
        write_json(project.path(output + ".json"), report)
    return report


def recalculate(project, *, dry_run=False):
    """Re-run affected arithmetic in dependency order. Leave human judgments untouched."""
    rows = project.records()
    stale = project.freshness(rows)
    from graphlib import TopologicalSorter
    ordered = TopologicalSorter({k: r["depends_on"] for k, r in rows.items()}).static_order()
    updated, skipped = [], {}
    for key in ordered:
        if key not in stale or rows[key]["kind"] not in {"formula", "result"}:
            continue
        row = rows[key]
        blocked = any(reason.startswith("file_changed:") for reason in stale[key])
        if row["kind"] == "formula":
            inputs = {item["record_id"] for item in row["variables"].values()}
            blocked |= any(dep in stale and dep not in updated or dep not in inputs and
                           "dependency_changed:" + dep in stale[key] for dep in row["depends_on"])
        else:
            run = rows[row["run_id"]]
            blocked |= (row["origin_kind"] != "derived_calculation" or run["method"] != "bounded-arithmetic-and-pint"
                        or row["formula_id"] in stale and row["formula_id"] not in updated
                        or any(s.startswith("file_changed:") for s in stale.get(run["id"], [])))
        if blocked:
            skipped[key] = stale[key]
            continue
        if not dry_run:
            if row["kind"] == "formula":
                formula_inputs(row, project.records(), set())
                project.put({**row, "freshness": "current"})
            else:
                compute(project, row["formula_id"], result_id=key, decimal_places=row["display"]["decimal_places"])
        updated.append(key)
    return {"dry_run": dry_run, "order": updated, "skipped": skipped,
            "remaining_stale": project.freshness(), "next": "Rebuild figures and text, repeat model/claim checks and render"}


def compute(project, formula_id, *, decimal_places=2, result_id=None):
    rows = project.records()
    formula = rows.get(formula_id)
    if not formula or formula["kind"] != "formula":
        raise ThesisError("Expected a formula ID")
    stale = project.freshness(rows)
    if formula_id in stale:
        raise ThesisError("Formula is stale; update its evidence before computing", 1)
    if result_id in rows and rows[result_id].get("formula_id") != formula_id:
        raise ThesisError("Cannot overwrite a different calculation or a raw observation")
    inputs = formula_inputs(formula, rows, stale)
    dependencies = [formula_id, *(item["record_id"] for item in inputs.values())]
    exact, units = checked_quantity(formula["expression"], inputs, formula["output_unit"])
    if units["status"] != "pass":
        raise ThesisError(f"Dimension check failed: {units['error']}", 1)
    raw = units["converted_value"]
    display = display_value(exact, decimal_places)
    origin_set = {rows[key].get("origin_kind") for key in dependencies}
    support = "conditional" if "design_assumption" in origin_set or "synthetic_example" in origin_set or any(rows[key].get("support") == "conditional" for key in dependencies) else "partial"
    run = project.put({"kind": "run", "title": f"Evaluate {formula_id}", "execution": "pass",
                       "method": "bounded-arithmetic-and-pint", "depends_on": dependencies,
                       "environment": {"python": sys.version, "platform": platform.platform()},
                       "outputs": {"raw_value": raw, "unit": formula["output_unit"], "units": units}})
    execution_path = project.path(f"analysis/runs/{run['id']}.execution.json")
    write_json(execution_path, {"formula": formula, "inputs": inputs, "outputs": run["outputs"], "environment": run["environment"]}, overwrite=False)
    run["files"] = [project.relative(execution_path)]
    run = project.put(run)
    result = {"kind": "result", "title": formula["title"], "origin_kind": "derived_calculation",
              "raw_value": raw, "unit": formula["output_unit"], "formula_id": formula_id, "run_id": run["id"],
              "inputs": inputs, "display": {"value": display, "decimal_places": decimal_places,
                                          "rounding": "ROUND_HALF_UP"},
              "checks": {"recalculation": "pass", "units": "pass", "model": "not_run"},
              "support": support, "depends_on": dependencies + [run["id"]]}
    if isinstance(exact, Fraction):
        result["exact_value"] = {"numerator": exact.numerator, "denominator": exact.denominator}
    if result_id:
        result["id"] = result_id
    stored = project.put(result)
    write_json(project.path(f"analysis/runs/{run['id']}.json"), {"run": run, "result": stored})
    return stored

def check_engineering_case(case):
    """Independent physical constraints, explicitly supplied by the domain case."""
    findings = []
    def issue(code, detail):
        findings.append({"severity": "error", "code": code, "detail": detail})
    positive = {"hot_mass_kg_s", "hot_cp_kj_kg_k", "cold_mass_kg_s", "cold_cp_kj_kg_k", "unit_capacity",
                "operating_units", "required_capacity", "working_volume_m3", "complete_stream_m3_h", "required_residence_h", "mass_kg_s", "cp_kj_kg_k"}
    for group in ["heat_exchangers", "equipment", "reactors", "heaters"]:
        for item in case.get(group, []):
            for field in positive & item.keys():
                if not isinstance(item[field], (int, float)) or not math.isfinite(item[field]) or item[field] <= 0:
                    issue("invalid-physical-input", {"id": item.get("id"), "field": field, "value": item[field]})
    if findings:
        return {"status": "fail", "findings": findings, "coverage": {}, "limitation": "Invalid inputs; no physical calculation executed"}
    for item in case.get("heat_exchangers", []):
        hot = item["hot_mass_kg_s"] * item["hot_cp_kj_kg_k"] * (item["hot_in_c"] - item["hot_out_c"])
        cold = item["cold_mass_kg_s"] * item["cold_cp_kj_kg_k"] * (item["cold_out_c"] - item["cold_in_c"])
        tolerance = item.get("relative_tolerance", 0.01)
        if min(hot, cold) < 0 or abs(hot - cold) > tolerance * max(abs(hot), abs(cold), 1e-12):
            issue("heat-balance-mismatch", {"id": item["id"], "hot_kw": hot, "cold_kw": cold})
        if item["hot_in_c"] <= item["cold_out_c"] or item["hot_out_c"] <= item["cold_in_c"]:
            issue("infeasible-temperature-approach", item["id"])
    for item in case.get("equipment", []):
        available = item["unit_capacity"] * item["operating_units"]
        if available < item["required_capacity"]:
            issue("insufficient-operating-capacity", {"id": item["id"], "available": available})
        if item.get("installed_units", item["operating_units"]) < item["operating_units"] + item.get("standby_units", 0):
            issue("installed-standby-conflict", item["id"])
    for item in case.get("reactors", []):
        actual = item["working_volume_m3"] * item["operating_units"] / item["complete_stream_m3_h"]
        if actual + 1e-12 < item["required_residence_h"]:
            issue("insufficient-residence-time", {"id": item["id"], "actual_h": actual})
    for item in case.get("heaters", []):
        expected = item["mass_kg_s"] * item["cp_kj_kg_k"] * (item["outlet_c"] - item["actual_inlet_c"])
        if not math.isclose(expected, item["reported_kw"], rel_tol=item.get("relative_tolerance", 0.01), abs_tol=1e-9):
            issue("enthalpy-reference-double-count", {"id": item["id"], "expected_kw": expected})
    reaction = case.get("reaction_model", {})
    if reaction.get("claims_high_ffa") and (not reaction.get("includes_ffa") or not reaction.get("includes_water_generation")):
        issue("ffa-model-incomplete", reaction)
    for parameter in case.get("parameters", []):
        if parameter.get("configured") != parameter.get("used"):
            issue("configuration-not-applied", parameter)
    if case.get("product_meets_standard") and not case.get("quality_measurements"):
        issue("quality-claim-without-measurements", "Mass closure is not a product-quality test")
    if not any(case.get(key) for key in ("heat_exchangers", "equipment", "reactors", "heaters", "parameters", "reaction_model", "product_meets_standard")):
        issue("empty-coverage", "No engineering constraints supplied")
    return {"status": "fail" if findings else "pass", "findings": findings,
            "coverage": {key: len(case.get(key, [])) for key in ["heat_exchangers", "equipment", "reactors", "heaters", "parameters"]},
            "limitation": "Checks only the declared case constraints; not a full process simulator"}

def propagate_uncertainty(request):
    """First-order propagation with an explicitly supplied covariance matrix."""
    try:
        import numpy as np
    except ImportError as error:
        raise ThesisError("Uncertainty propagation needs science extra", 3) from error
    inputs = request["inputs"]
    names = list(inputs)
    if not names or len(names) > 30:
        raise ThesisError("Uncertainty inputs must contain 1..30 variables")
    if not request.get("basis"):
        raise ThesisError("State the source of standard uncertainties and correlations")
    uncertainties = np.array([float(inputs[n]["standard_uncertainty"]) for n in names])
    if not np.isfinite(uncertainties).all() or (uncertainties < 0).any():
        raise ThesisError("Standard uncertainties must be finite and nonnegative")
    covariance = np.array(request.get("covariance", np.diag(uncertainties ** 2)), dtype=float)
    if covariance.shape != (len(names), len(names)) or not np.isfinite(covariance).all() or not np.allclose(covariance, covariance.T, atol=0):
        raise ThesisError("Covariance matrix must be finite, symmetric, and match input order")
    scale = np.outer(uncertainties, uncertainties)
    correlation = covariance / np.where(scale == 0, 1, scale)
    if (np.any(covariance[scale == 0]) or np.linalg.eigvalsh(correlation).min() < -1e-12
            or not np.allclose(np.diag(covariance), uncertainties ** 2, atol=0)):
        raise ThesisError("Covariance must be positive semidefinite with declared variances on its diagonal")
    expression, output_unit = request["expression"], request["output_unit"]
    registry, values = unit_inputs(inputs)
    nominal = evaluate_quantity(expression, registry, values, output_unit).magnitude
    sensitivities = []
    for name, center in values.items():
        step = (abs(center.magnitude) or Fraction(str(inputs[name]["standard_uncertainty"])) or Fraction(1)) / 1_000_000
        lower = registry.Quantity(center.magnitude - step, center.units)
        upper = registry.Quantity(center.magnitude + step, center.units)
        low_result = evaluate_quantity(expression, registry, {**values, name: lower}, output_unit)
        high_result = evaluate_quantity(expression, registry, {**values, name: upper}, output_unit)
        left, right = nominal - low_result.magnitude, high_result.magnitude - nominal
        if left * right < 0 and abs(left - right) > max(abs(left), abs(right)):
            half = registry.Quantity(center.magnitude + step / 2, center.units)
            delta = evaluate_quantity(expression, registry, {**values, name: half}, output_unit).magnitude - nominal
            if abs(delta) > abs(right) / 3:
                raise ThesisError(f"Unstable local derivative at {name}, check differentiability")
        sensitivities.append(float((high_result.magnitude - low_result.magnitude) / (2 * step)))
    jacobian = np.array(sensitivities)
    combined = math.sqrt(max(0, float(jacobian @ covariance @ jacobian)))
    if not math.isfinite(nominal) or not np.isfinite(jacobian).all() or not math.isfinite(combined):
        raise ThesisError("Uncertainty model produced a nonfinite result")
    return {"status": "pass", "method": "first-order-jacobian-covariance", "input_order": names,
            "nominal_value": float(nominal), "standard_uncertainty": combined, "unit": output_unit,
            "jacobian": jacobian.tolist(), "covariance": covariance.tolist(), "basis": request["basis"],
            "limitation": "Local linear approximation using central differences in input units; review domains, nonlinearity and systematic bias"}
