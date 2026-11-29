"""Ejecuta el dataset de evaluación contra la aplicación local."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from stage_05_guardrails_observability_eval.app.main import app  # noqa: E402


CASES_PATH = ROOT / "cases.jsonl"


def load_cases() -> list[dict]:
    return [
        json.loads(line)
        for line in CASES_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def evaluate_case(client: TestClient, case: dict) -> list[str]:
    conversation_response = client.post(
        "/api/users/eval/conversations",
        json={"title": f"Evaluación: {case['name']}"},
    )
    if conversation_response.status_code != 200:
        return [f"crear conversación: HTTP {conversation_response.status_code}"]
    conversation_id = conversation_response.json()["id"]
    try:
        response = client.post(
            f"/api/users/eval/conversations/{conversation_id}/messages",
            json={"content": case["prompt"]},
        )
    except Exception as exc:
        return [f"excepción: {type(exc).__name__}: {exc}"]
    failures = []
    if response.status_code != 200:
        return [f"HTTP {response.status_code}"]
    payload = response.json()
    events = payload["events"]
    authors = {event["author"] for event in events}
    sources = {
        event["metadata"].get("source")
        for event in events
        if event["event_type"] == "tool_completed"
    }
    guardrail = next(
        (
            event
            for event in events
            if event["event_type"] == "guardrail_decision"
        ),
        None,
    )
    if case.get("expected_agent") and case["expected_agent"] not in authors:
        failures.append(f"agent esperado: {case['expected_agent']}")
    if case.get("expected_tool") == "joke_agent" and "orchestrator" not in authors:
        failures.append("no se observó el orquestador para el chiste")
    if case.get("expected_source") and case["expected_source"] not in sources:
        failures.append(f"fuente esperada: {case['expected_source']}")
    if guardrail is None:
        failures.append("no hay decisión del guardarraíl")
    elif (not guardrail["metadata"].get("allow")) != (
        case.get("expected_guardrail") == "block"
    ):
        failures.append(f"guardarraíl esperado: {case['expected_guardrail']}")
    return failures


def main() -> int:
    cases = load_cases()
    failures = 0
    with TestClient(app) as client:
        for case in cases:
            case_failures = evaluate_case(client, case)
            if case_failures:
                failures += 1
                print(f"[FAIL] {case['name']}: {', '.join(case_failures)}")
            else:
                print(f"[OK]   {case['name']}")
    print(f"\n{len(cases) - failures}/{len(cases)} casos superados")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
