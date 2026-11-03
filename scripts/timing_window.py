"""Pure helpers for assessing a readiness-delimited sensor timing window."""


def assess_timing_window(window, *, bound_seconds=0.5, minimum_seconds=60.0):
    """Return an explicit verdict without treating startup timing as scored timing."""
    duration = window.get("duration_seconds", 0.0)
    samples = window.get("samples", {})
    expected = window.get("expected_topics", [])
    reasons = []
    if duration < minimum_seconds:
        reasons.append(f"duration {duration:.3f}s is below {minimum_seconds:.3f}s")
    for topic in expected:
        value = samples.get(topic)
        if not value or value.get("count", 0) < 3:
            reasons.append(f"{topic} has fewer than 3 samples")
            continue
        gap = value.get("max_receive_gap_seconds")
        if gap is None or gap > bound_seconds:
            reasons.append(f"{topic} max gap {gap!r}s exceeds {bound_seconds:.3f}s")
        if value.get("header_regressions", 0):
            reasons.append(f"{topic} has header regressions")
        if value.get("negative_header_stamp_count", 0):
            reasons.append(f"{topic} has negative header stamps")
    if window.get("clock_regressions", 0):
        reasons.append("clock regressed during the readiness window")
    return {
        "status": "passed" if not reasons else "failed",
        "bound_seconds": bound_seconds,
        "minimum_seconds": minimum_seconds,
        "reasons": reasons,
    }
