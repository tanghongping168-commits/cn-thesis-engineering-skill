"""Run deterministic regressions and map real JUnit outcomes to the 24 scenario contracts."""
from pathlib import Path
import json
import subprocess
import sys
import xml.etree.ElementTree as ET

def main():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "skills/cn-thesis-engineering/scripts"))
    from thesis_core import __version__
    results = root / "evals/results" / __version__
    results.mkdir(parents=True, exist_ok=True)
    process = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml=" + str(results / "pytest.xml")],
                             cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    (results / "pytest.log").write_text(process.stdout + process.stderr, encoding="utf-8")
    cases = json.loads((root / "evals/cases/evals.json").read_text(encoding="utf-8"))
    nodes = list(ET.parse(results / "pytest.xml").getroot().iter("testcase"))
    report = []
    for case in cases:
        tests = []
        for name in case["tests"]:
            matched = [node for node in nodes if node.get("name").split("[")[0] == name]
            tests.append({"name": name, "executions": len(matched),
                          "passed": bool(matched) and all(not list(node) for node in matched)})
        report.append({**case, "checks": tests, "deterministic_regression": "pass" if all(t["passed"] for t in tests) else "fail"})
    summary = {"evaluation_type": "deterministic regression mapping; not independent agent evaluation",
               "pytest_exit_code": process.returncode, "test_executions": len(nodes), "scenarios": report,
               "independent_agent_evaluation": "not_run", "human_semantic_rubric": "not_graded",
               "limitations": ["Unit/integration assertions cover explicit contracts, not every possible assistant behavior",
                               "Scope control, writing quality, literature reading and model judgment require real task evaluation"]}
    (results / "scenario-results.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"tests": len(nodes), "scenario_contracts_passed": sum(r["deterministic_regression"] == "pass" for r in report),
                      "independent_agent_evaluation": "not_run"}, ensure_ascii=False))
    return process.returncode or (1 if any(r["deterministic_regression"] != "pass" for r in report) else 0)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
