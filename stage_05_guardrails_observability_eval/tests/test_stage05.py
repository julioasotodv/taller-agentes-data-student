import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from stage_05_guardrails_observability_eval.app.agents.guardrail_agent import (
    GuardrailDecision,
)
from stage_05_guardrails_observability_eval.app.tools.allanamientos import _validate_sql
from stage_05_guardrails_observability_eval.app.execution import trace_store
from stage_05_guardrails_observability_eval.app.execution.events import ExecutionEvent
from stage_05_guardrails_observability_eval.app.execution.trace import _finalise_events


class Stage05SecurityTests(unittest.TestCase):
    def test_guardrail_decision_contract_supports_blocking(self):
        decision = GuardrailDecision(
            allow=False,
            reason="Tema prohibido",
            safe_response="No puedo ayudar con esa petición.",
        )
        self.assertFalse(decision.allow)
        self.assertTrue(decision.safe_response)

    def test_sql_mutation_is_rejected(self):
        with self.assertRaises(ValueError):
            _validate_sql("DROP TABLE allanamientos")

    def test_sql_outside_authorized_views_is_rejected(self):
        with self.assertRaises(ValueError):
            _validate_sql("SELECT * FROM secretos")

    def test_jsonl_trace_can_be_listed_and_loaded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace.jsonl"
            path.write_text(
                json.dumps(
                    {
                        "invocation_id": "abc",
                        "author": "user",
                        "event_type": "user_message",
                        "content": "hola",
                        "metadata": {"user_key": "test"},
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            original = trace_store.TRACE_PATH
            trace_store.TRACE_PATH = path
            try:
                traces = trace_store.list_traces("test")
                self.assertEqual(traces[0]["invocation_id"], "abc")
                self.assertEqual(trace_store.get_trace("abc", "test")["conversation_id"], None)
            finally:
                trace_store.TRACE_PATH = original

    def test_trace_events_have_spans_parent_and_duration(self):
        started = datetime.now(timezone.utc)
        events = [
            ExecutionEvent(
                invocation_id="abc",
                author="orchestrator",
                event_type="llm_request",
                created_at=started,
            ),
            ExecutionEvent(
                invocation_id="abc",
                author="orchestrator",
                event_type="llm_response",
                created_at=started + timedelta(milliseconds=125),
            ),
        ]
        _finalise_events(events)
        self.assertEqual([event.sequence for event in events], [1, 2])
        self.assertEqual(events[0].span_id, events[1].span_id)
        self.assertEqual(events[0].duration_ms, 125.0)
        self.assertEqual(events[1].status, "completed")


if __name__ == "__main__":
    unittest.main()
