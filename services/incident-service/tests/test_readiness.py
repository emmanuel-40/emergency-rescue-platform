"""Readiness turns probe results into stable HTTP outcomes."""

from __future__ import annotations

from app.core.readiness import DependencyReport, build_readiness


def test_critical_failure_is_unavailable() -> None:
    code, payload = build_readiness(
        [
            DependencyReport(
                name="postgres", ok=False, critical=True, error="OSError"
            )
        ]
    )
    assert code == 503
    assert payload["status"] == "unavailable"
    assert payload["dependencies"]["postgres"]["error"] == "OSError"
