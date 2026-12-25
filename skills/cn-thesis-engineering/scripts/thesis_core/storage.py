"""Confined paths, atomic ledgers, semantic snapshots, and resumable state."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile

from .contracts import PREFIXES, LEDGERS, VERSION, schema, PROJECT_SCHEMA

class ThesisError(Exception):
    def __init__(self, message, code=2):
        super().__init__(message)
        self.code = code

def now():
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")

def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)

def signature(record):
    value = {k: v for k, v in record.items() if k not in {"created_at", "updated_at", "dependency_signatures"}}
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()

def validate(value, contract):
    try:
        from jsonschema import Draft202012Validator
    except ImportError as error:
        raise ThesisError("Install base dependencies: PyYAML and jsonschema", 3) from error
    problems = sorted(Draft202012Validator(contract).iter_errors(value), key=lambda e: str(e.path))
    if problems:
        raise ThesisError("; ".join(f"{'.'.join(map(str, e.path)) or '<record>'}: {e.message}" for e in problems))

def read_config(path):
    text = Path(path).read_text(encoding="utf-8-sig")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        try:
            import yaml
        except ImportError as error:
            raise ThesisError("YAML needs PyYAML; JSON is also accepted", 3) from error
        return yaml.safe_load(text)

def atomic_write(path, text, *, overwrite=True):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        raise ThesisError(f"Output already exists: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".thesis-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except PermissionError as error:
        raise ThesisError(f"File is locked or not writable: {path}; choose a new output path") from error
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

def write_json(path, value, **kwargs):
    atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", **kwargs)

class Project:
    def __init__(self, root, config=None):
        self.root = Path(root).resolve()
        config_path = self.path(config or "thesis.yaml")
        if not config_path.is_file():
            raise ThesisError(f"Project config missing: {config_path}. Use init first.")
        self.config = read_config(config_path)
        validate(self.config, PROJECT_SCHEMA)
        self.config_path = config_path

    def path(self, relative):
        candidate = (self.root / relative).resolve()
        if not candidate.is_relative_to(self.root):
            raise ThesisError(f"Path escapes project: {relative}")
        return candidate

    def relative(self, path):
        return self.path(path).relative_to(self.root).as_posix()

    def configured(self, key, default):
        return self.path(self.config.get("paths", {}).get(key, default))

    @contextmanager
    def lock(self):
        path = self.path("state/write.lock")
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as error:
            raise ThesisError(f"Another writer or interrupted operation holds {path}; inspect before removing") from error
        try:
            os.write(fd, canonical({"pid": os.getpid(), "created_at": now()}).encode())
            os.close(fd)
            self._locked = True
            yield
        finally:
            self._locked = False
            path.unlink(missing_ok=True)

    def event(self, action, **details):
        path = self.path("state/events.jsonl")
        # Caller holds the single-writer lock when the event accompanies a mutation.
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        atomic_write(path, old + canonical({"at": now(), "action": action, **details}) + "\n")

    def records(self, kind=None):
        if not getattr(self, "_locked", False):
            with self.lock():
                return self.records(kind)
        if self.path("state/pending-ledger-transaction.json").exists():
            raise ThesisError("Interrupted ledger transaction found; run recover before reading or writing")
        result = {}
        for record_kind in ([kind] if kind else PREFIXES):
            path = self.path(f"evidence/{LEDGERS[record_kind]}.jsonl")
            if not path.exists():
                continue
            for line_no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
                if not line.strip():
                    continue
                try:
                    item = json.loads(line)
                    validate(item, schema(record_kind))
                except (ValueError, ThesisError) as error:
                    raise ThesisError(f"Invalid ledger {path.name}:{line_no}: {error}") from error
                if item["id"] in result:
                    raise ThesisError(f"Duplicate ID: {item['id']}")
                result[item["id"]] = item
        return result

    def _save_records(self, rows):
        journal = self.path("state/pending-ledger-transaction.json")
        write_json(journal, {"records": rows, "created_at": now()})
        self._write_ledgers(rows)
        journal.unlink()

    def _write_ledgers(self, rows):
        for kind, name in LEDGERS.items():
            values = [v for v in rows.values() if v["kind"] == kind]
            values.sort(key=lambda value: value["id"])
            atomic_write(self.path(f"evidence/{name}.jsonl"), "".join(canonical(value) + "\n" for value in values))

    def recover(self):
        journal = self.path("state/pending-ledger-transaction.json")
        if not journal.exists():
            return {"status": "no_pending_transaction"}
        with self.lock():
            rows = read_config(journal)["records"]
            for value in rows.values():
                validate(value, schema(value["kind"]))
            self._assert_acyclic(rows)
            self._write_ledgers(rows)
            journal.unlink()
            self.event("recover", record_count=len(rows))
        return {"status": "recovered", "record_count": len(rows)}

    def next_id(self, kind, rows=None, prefix=None):
        rows = self.records() if rows is None else rows
        prefix = prefix or PREFIXES[kind]
        maximum = max([int(key.split("-")[1]) for key in rows if key.startswith(prefix + "-")] or [0])
        return f"{prefix}-{maximum + 1:04d}"

    def put(self, value):
        value = copy.deepcopy(value)
        kind = value.get("kind")
        if kind not in PREFIXES:
            raise ThesisError(f"Unknown record kind: {kind}")
        with self.lock():
            rows = self.records()
            value.setdefault("id", self.next_id(kind, rows, "TAB" if kind == "asset" and value.get("asset_type") == "table" else None))
            prefix = value["id"].split("-")[0]
            if prefix != PREFIXES[kind] and not (kind == "asset" and prefix == "TAB"):
                raise ThesisError(f"ID prefix does not match kind {kind}")
            previous = rows.get(value["id"], {})
            value.setdefault("schema_version", VERSION)
            value["created_at"] = previous.get("created_at", now())
            value["updated_at"] = now()
            value.setdefault("freshness", "current")
            value.setdefault("depends_on", [])
            references = list(value["depends_on"])
            if kind == "formula":
                references += [item["record_id"] for item in value.get("variables", {}).values() if "record_id" in item]
                references += value.get("assumptions", [])
            elif kind == "result":
                references += [value.get("formula_id"), value.get("run_id")]
                references += [item["record_id"] for item in value.get("inputs", {}).values() if "record_id" in item]
            elif kind == "claim":
                references += value.get("evidence_ids", []) + value.get("result_ids", [])
            elif kind == "review":
                references += [value.get("target_id")]
            value["depends_on"] = list(dict.fromkeys(item for item in references if item))
            if value["id"] in value["depends_on"]:
                raise ThesisError("Self dependency is not allowed")
            for dependency in value["depends_on"]:
                if dependency not in rows:
                    raise ThesisError(f"Unknown dependency: {dependency}")
            value["dependency_signatures"] = {key: signature(rows[key]) for key in value["depends_on"]}
            file_records = []
            for item in value.get("files", []):
                name = item if isinstance(item, str) else item["path"]
                path = self.path(name)
                if not path.is_file():
                    raise ThesisError(f"Evidence file missing: {name}")
                file_records.append({"path": self.relative(path), "sha256": sha256(path)})
            value["files"] = file_records
            validate(value, schema(kind))
            rows[value["id"]] = value
            self._assert_acyclic(rows)
            self._save_records(rows)
            self.event("put", record_id=value["id"], signature=signature(value))
        return value

    @staticmethod
    def _assert_acyclic(rows):
        seen, active = set(), set()
        def visit(key):
            if key in active:
                raise ThesisError(f"Dependency cycle at {key}")
            if key in seen or key not in rows:
                return
            active.add(key)
            for parent in rows[key]["depends_on"]:
                visit(parent)
            active.remove(key)
            seen.add(key)
        for key in rows:
            visit(key)

    def chapter_files(self):
        paths = sorted(self.configured("manuscript", "manuscript/chapters").glob("*.md"))
        return [p for p in paths if p.name != "00-outline.md" or
                "待作者根据任务书与证据填写" not in p.read_text(encoding="utf-8-sig")]

    def freshness(self, rows=None):
        rows = self.records() if rows is None else rows
        self._assert_acyclic(rows)
        stale = {}
        for key, value in rows.items():
            reasons = []
            if value["freshness"] == "stale":
                reasons.append("previously_invalidated")
            if value["kind"] == "review" and value["dimension"] == "writing":
                recorded = {item["path"] for item in value["files"]}
                if any(self.relative(p) not in recorded for p in self.chapter_files() + [self.config_path, self.path("sources/bibliography.bib")]):
                    reasons.append("manuscript_expanded")
            if value["kind"] == "review" and value["dimension"] == "support":
                anchor = rows.get(value["target_id"], {}).get("anchor")
                if anchor:
                    recorded = {item["path"] for item in value["files"]}
                    if any(self.relative(p) not in recorded and anchor in p.read_text(encoding="utf-8-sig") for p in self.chapter_files()):
                        reasons.append("claim_text_added")
            for item in value["files"]:
                path = self.path(item["path"])
                if not path.is_file() or sha256(path) != item["sha256"]:
                    reasons.append(f"file_changed:{item['path']}")
            for dependency in value["depends_on"]:
                if dependency not in rows or value["dependency_signatures"].get(dependency) != signature(rows[dependency]):
                    reasons.append(f"dependency_changed:{dependency}")
            if reasons:
                stale[key] = reasons
        for _ in range(len(rows)):
            changed = False
            for key, value in rows.items():
                inherited = [f"upstream_stale:{parent}" for parent in value["depends_on"] if parent in stale]
                if inherited and key not in stale:
                    stale[key] = inherited
                    changed = True
            if not changed:
                break
        return stale

    def refresh(self):
        with self.lock():
            rows = self.records()
            stale = self.freshness(rows)
            for key in stale:
                rows[key]["freshness"] = "stale"
            self._save_records(rows)
            self.event("refresh", stale=stale)
            checkpoint = {**read_config(self.path("state/checkpoint.json")), "schema_version": VERSION, "updated_at": now(), "mode": self.config.get("workflow", {}).get("mode"),
                          "config_sha256": sha256(self.config_path), "record_count": len(rows), "stale": stale}
            write_json(self.path("state/checkpoint.json"), checkpoint)
            return checkpoint

    def review(self, target, dimension, verdict, reviewer, method, note, evidence):
        rows = self.records()
        if target not in rows:
            raise ThesisError(f"Unknown review target: {target}")
        if target in self.freshness(rows):
            raise ThesisError("Refresh/recompute stale target before reviewing")
        value = {"kind": "review", "title": f"{dimension}: {target}", "target_id": target,
                 "target_signature": signature(rows[target]), "dimension": dimension, "verdict": verdict,
                 "reviewer": reviewer, "method": method, "note": note, "evidence": evidence,
                 "depends_on": [target], "files": [item["path"] for item in rows[target]["files"]]}
        if dimension == "writing":
            value["files"] += [self.relative(path) for path in self.chapter_files()]
            value["files"] += ["sources/bibliography.bib", self.relative(self.config_path)]
            value["files"] += [name for name in ["manuscript/writing-plan.json", "manuscript/terminology.csv"] if self.path(name).exists()]
            value["files"] = list(dict.fromkeys(value["files"]))
        elif dimension == "support" and rows[target]["kind"] == "claim":
            anchor = rows[target]["anchor"]
            value["files"] += [self.relative(p) for p in self.chapter_files() if anchor in p.read_text(encoding="utf-8-sig")]
            value["files"].append("sources/bibliography.bib")
        return self.put(value)

def init_project(root, title, degree="bachelor", thesis_type="engineering-design", *, dry_run=False):
    root = Path(root).resolve()
    directories = ["requirements/task-book", "requirements/school-template", "sources/originals", "sources/extracted",
                   "evidence", "data/raw", "data/processed", "analysis/scripts", "analysis/runs", "manuscript/chapters",
                   "figures/editable", "figures/exported", "reviews", "output", "state"]
    if (root / "thesis.yaml").exists():
        raise ThesisError("Project already initialized; use status to resume")
    reserved = ["requirements/school-profile.yaml", "sources/bibliography.bib", "state/checkpoint.json"]
    reserved += [f"evidence/{name}.jsonl" for name in LEDGERS.values()]
    if any((root / name).exists() for name in reserved):
        raise ThesisError("Initialization would overwrite existing workspace files; choose a new directory")
    if dry_run:
        return {"root": str(root), "directories": directories, "dry_run": True}
    for folder in directories:
        (root / folder).mkdir(parents=True, exist_ok=True)
    config = {"schema_version": VERSION, "project_id": root.name, "title": title, "degree": degree,
              "thesis_type": thesis_type, "language": "zh-CN", "timezone": "Asia/Shanghai",
              "deliverables": ["markdown", "docx", "pdf"], "school_profile": "requirements/school-profile.yaml",
              "source_of_truth": "manuscript", "workflow": {"mode": "full-project", "review_level": "standard"},
              "tools": {"network": "auto", "remote_compute": "disabled", "simulation": "detect"},
              "paths": {"manuscript": "manuscript/chapters", "raw_data": "data/raw", "results": "evidence/results.jsonl"}}
    write_json(root / "thesis.yaml", config, overwrite=False)
    write_json(root / "requirements/school-profile.yaml", {"schema_version": VERSION, "profile_id": "unconfirmed",
               "status": "unconfirmed", "requirements": {}, "conflicts": [], "template": None,
               "format": {"numbering": "chapter", "equation_layout": "right"}}, overwrite=False)
    atomic_write(root / "sources/bibliography.bib", "", overwrite=False)
    for name in LEDGERS.values():
        atomic_write(root / f"evidence/{name}.jsonl", "", overwrite=False)
    write_json(root / "state/checkpoint.json", {"schema_version": VERSION, "stage": "intake", "status": "planned"})
    return {"root": str(root), "status": "initialized", "degree": degree, "thesis_type": thesis_type}
