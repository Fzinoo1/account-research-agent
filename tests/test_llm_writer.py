import json
from types import SimpleNamespace

from account_research import llm
from account_research.pipeline import draft_account


class FakeClient:
    def __init__(self, drafts, stop_reason="end_turn"):
        self.calls = []
        payload = json.dumps({"drafts": drafts})
        self.response = SimpleNamespace(
            stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=payload)])
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


GOOD_A = {"channel": "email", "variant": "A", "subject": "24 open roles",
          "body": "Acme Robotics lists 24 open roles on its job board. Screening at that "
                  "volume takes time. Worth a short call?\n\n[Your name]",
          "signal_ids": ["roles"]}
BAD_B = {"channel": "email", "variant": "B", "subject": "Quick idea",
         "body": "Hope you're well! Companies like yours raised a Series F and save 70% "
                 "with us.", "signal_ids": []}


def test_request_uses_sonnet_and_no_temperature(acme):
    client = FakeClient([GOOD_A])
    llm.draft_with_claude(acme, client=client)
    call = client.calls[0]
    assert call["model"] == "claude-sonnet-5-5"
    assert "temperature" not in call
    assert "Acme Robotics" in call["messages"][0]["content"]


def test_passing_llm_draft_kept_failing_one_replaced(acme):
    checked, log = draft_account(acme, use_llm=True, client=FakeClient([GOOD_A, BAD_B]))
    by = {d.variant: (d, r) for d, r in checked}
    assert by["A"][0].writer == "claude-sonnet-5-5"
    assert by["B"][0].writer == "template"
    assert by["C"][0].writer == "template"  # missing variant falls back too
    assert all(r.passed for _, r in checked)
    assert any("B failed QA" in x for x in log)


def test_no_refusal_fallback_in_request(acme):
    client = FakeClient([GOOD_A])
    llm.draft_with_claude(acme, client=client)
    call = client.calls[0]
    assert "fallbacks" not in call
    assert "betas" not in call


def test_declined_request_is_logged_and_skipped(acme):
    client = FakeClient([GOOD_A], stop_reason="refusal")
    client.response.stop_details = SimpleNamespace(category="cyber")
    checked, log = draft_account(acme, use_llm=True, client=client)
    assert len(client.calls) == 1  # not retried
    assert all(d.writer == "template" for d, _ in checked)
    assert log == ["Claude declined the request (category: cyber); skipped the Claude "
                   "writer for this account and used template drafts."]
