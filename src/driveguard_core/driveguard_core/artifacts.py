"""Verify recorded artifact bytes within an explicitly selected run directory."""

import hashlib
from pathlib import Path, PureWindowsPath

from .results import validate_result


def artifact_path(root, recorded):
    relative = Path(recorded.replace("\\", "/"))
    if relative.is_absolute() or PureWindowsPath(recorded).drive or ".." in relative.parts:
        raise ValueError("artifact path must be relative and cannot traverse parents")
    resolved = (Path(root).resolve() / relative).resolve()
    if not resolved.is_relative_to(Path(root).resolve()):
        raise ValueError("artifact path escapes run directory")
    return resolved


def verify_artifacts(result, root):
    """Reject missing, changed, duplicate or escaping artifacts; stream large files."""
    validate_result(result)
    checked, failures, seen = [], [], set()
    if not result["artifacts"]:
        failures.append(dict(path=None, reason="artifact manifest is empty"))
    for item in result["artifacts"]:
        recorded = item["path"]
        try:
            path = artifact_path(root, recorded)
            identity = str(path).casefold()
            if identity in seen:
                raise ValueError("duplicate artifact path")
            seen.add(identity)
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
            actual = "sha256:" + digest.hexdigest()
            if actual != item["sha256"]:
                raise ValueError("artifact SHA-256 mismatch")
            checked.append(dict(path=recorded, sha256=actual))
        except (OSError, ValueError) as error:
            failures.append(dict(path=recorded, reason=str(error)))
    return dict(schema_version=1, run_id=result["run_id"], status="failed" if failures else "passed",
                root=str(Path(root).resolve()), verified_count=len(checked), verified=checked, failures=failures)


def protect_output(output, result_path, result, root):
    """Do not let a derived report replace its source or any listed artifact."""
    destination = Path(output).resolve()
    if destination == Path(result_path).resolve():
        raise ValueError("output cannot replace input result")
    for item in result["artifacts"]:
        try:
            path = artifact_path(root, item["path"])
        except ValueError:
            continue
        if destination == path:
            raise ValueError("output cannot replace a recorded artifact")
