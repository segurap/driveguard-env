# Result contract version 1

The packaged `driveguard_core/result.schema.json` declares the JSON structure.
`driveguard_core.results` validates that structure and scenario-dependent rules
without ROS, AWSIM or additional runtime dependencies. Unknown fields, unsupported
versions, non-finite numbers, negative durations and malformed identities are rejected.

## Delivery and acceptance

This document accompanies the offline contract delivery candidate for
[WBS 2.2](https://github.com/segurap/driveguard-env/issues/11).
Shared producer integration, exact published-commit validation and team review
remain separate from live qualification. See the [scenario contract](scenario-contract.md)
and [offline installation and usage](offline-core.md).

Each result includes:

- A run ID, the complete scenario snapshot (including seed and criteria), its
  canonical JSON SHA-256, and matching configuration identity.
- Software and map manifest/content digests. Keep the manifests themselves as
  artifacts so their versions and inputs remain reviewable.
- Simulation clock origin, run-start semantics, requested fault schedule and actual
  activation/deactivation times relative to that origin. Baselines use `fault: null`.
- Evaluator metrics, explicit seconds/metres/milliseconds units, outcome and explanation.
- Evidence completeness and issues; artifact paths or URLs with content SHA-256 digests.

Use `build_result` with a validated `Scenario`, an `EvaluationResult`, software/map
identities and the recorded simulation-clock origin. For fault runs, supply both
actual interval endpoints; use `None` for unavailable observations, never guessed
timestamps. `evidence_issues` records collector limitations. Missing clock, route,
collision or actual fault interval evidence converts a scored outcome to `invalid`.
An operator abort remains `aborted`, even with incomplete evidence. Malformed
provenance or structure raises `ValueError` and must be corrected before persistence.

`serialize_result(data)` validates and returns deterministic UTF-8 JSON bytes with
sorted object keys, two-space indentation, literal Unicode and one LF terminator.
Array order is retained. Identical values produce identical bytes; this is not a
cross-language numeric canonicalization standard.

`save_result(path, data)` validates and serializes before touching the destination.
It writes a unique sibling temporary file, flushes and fsyncs it, closes it, then
uses `os.replace`. On filesystems supporting atomic replacement, readers see the
previous complete result or the new complete result. Errors and ordinary interrupts
before replacement preserve the old file and clean up the temporary file. An absent
destination remains absent on failure. `load_result(path)` rejects duplicate keys,
non-finite JSON constants, truncated JSON and invalid contracts.
The parent directory must exist. The bundled schema ships inside
the Python wheel. The Python validator implements the schema keywords used by this
version and additionally checks scenario digests, requested fault equality, actual
interval ordering, pass thresholds and evidence/outcome consistency.

Concurrent writers use separate temporary files; the last successful replacement
wins. There is no run-ID reservation or multi-file transaction. Abrupt process
termination may leave a `.tmp` file, which is not a completed result. File fsync
does not guarantee directory-entry durability after power loss; network storage and
sync providers may offer different guarantees. Artifact writes are separate.

Identity and artifact validation checks syntax and consistency, not file contents or
remote availability. Callers must compute digests from retained inputs and verify
artifacts. The result serializer does not recompute an evaluation from raw telemetry;
call the independent evaluator first. The schema is an offline contract, not a claim
that live launchers already emit it. Existing runtime reports retain their original
formats and are not retroactively converted or requalified.

From the repository root, run:

```text
python -m pytest src/driveguard_core/test/test_results.py -v
python -m pytest -q
```
