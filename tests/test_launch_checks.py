"""
E-mail and AI checked before the launch (DECISIONS.md D234; the owner's yes to both). What must
hold: the review page says what the server is set to send and to ask, naming the server, the
sender and the models, never a password or a key; a test e-mail goes to the SMTP server now and
what it answered is on the page; a test question goes to the coach's model, counted in the ledger
and under the month's cap like any call, its words or the error's kind on the page.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from html import unescape

import pytest

from cps import ai, mail, service
from cps.store import Store

NOW = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)
ADMIN = "owner-key-" + "x" * 20


class Fake:
    """A model that answers what it is told to, or fails as the SDK's errors do."""

    def __init__(self, data=None, model=ai.COACH_MODEL, error=None):
        self.data, self.model, self.error, self.calls = data, model, error, []

    def ask(self, system, prompt, schema, max_tokens):
        self.calls.append((system, prompt, schema, max_tokens))
        if self.error:
            raise ai.AIError(self.error)
        return ai.fake_answer(self.data, self.model)


@pytest.fixture
def web(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    for name in ("CPS_SMTP_HOST", "CPS_MAIL_FROM", "CPS_MAIL_PROVIDER", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    sent: list[mail.Message] = []
    cached = ai.coach_from_env  # replaced by some tests; its cache cleared after each
    cached.cache_clear()
    config = Config(
        store=tmp_path,
        clock=lambda: NOW,
        background=False,
        sweep_every=None,
        admin_token=ADMIN,
        contact="owner@example.org",
    )
    client = TestClient(create_app(config))
    client.config, client.sent, client.path = config, sent, tmp_path
    with client:
        yield client
    cached.cache_clear()


def test_with_nothing_set_both_are_off_and_say_how_to_turn_them_on(web):
    page = unescape(web.get(f"/admin/{ADMIN}/checks").text)
    assert page.count("<b>Off</b>") == 2 and "CPS_SMTP_HOST" in page and "ANTHROPIC_API_KEY" in page
    assert "Send a test e-mail" not in page and "Ask the model a test question" not in page
    refused = web.post(f"/admin/{ADMIN}/checks/mail", data={"to": "owner@example.org"})
    assert refused.status_code == 400 and "sends no e-mail" in unescape(refused.text)
    assert web.get("/admin/wrong-key-" + "x" * 20 + "/checks").status_code == 404
    assert f'href="/admin/{ADMIN}/checks"' in web.get(f"/admin/{ADMIN}").text


def test_a_test_e_mail_goes_to_the_smtp_server_now(web, monkeypatch):
    monkeypatch.setenv("CPS_SMTP_HOST", "smtp-relay.example.com")
    monkeypatch.setenv("CPS_MAIL_FROM", "Repetita <ciao@example.eu>")
    monkeypatch.setenv("CPS_SMTP_PASSWORD", "hunter2-not-shown")
    web.config.mailer = web.sent.append
    page = unescape(web.get(f"/admin/{ADMIN}/checks").text)
    assert "smtp-relay.example.com" in page and "ciao@example.eu" in page
    assert "hunter2" not in page and 'value="owner@example.org"' in page
    done = web.post(f"/admin/{ADMIN}/checks/mail", data={"to": "owner@example.org"})
    assert done.status_code == 200 and "Sent to owner@example.org" in unescape(done.text)
    assert [m.to for m in web.sent] == ["owner@example.org"]
    assert "confirms their address" in web.sent[0].body and "http" not in web.sent[0].body

    def refusing(message):
        raise mail.MailError("SMTPAuthenticationError: (535, b'Authentication failed')")

    web.config.mailer = refusing
    failed = web.post(f"/admin/{ADMIN}/checks/mail", data={"to": "owner@example.org"})
    assert failed.status_code == 400 and "535" in unescape(failed.text)
    wrong = web.post(f"/admin/{ADMIN}/checks/mail", data={"to": "not an address"})
    assert wrong.status_code == 400 and "type the address" in unescape(wrong.text)


def test_a_test_question_is_answered_counted_and_kept_under_the_cap(web, monkeypatch):
    model = Fake({"answer": "The study planner's AI is working."})
    monkeypatch.setattr(ai, "coach_from_env", lambda: model)
    page = unescape(web.get(f"/admin/{ADMIN}/checks").text)
    assert "<b>On</b>" in page and "claude-haiku-5-5" in page
    answered = unescape(web.post(f"/admin/{ADMIN}/checks/ai").text)
    assert "claude-haiku-5-5 answered: “The study planner's AI is working.”" in answered
    assert len(model.calls) == 1 and "English" in model.calls[0][1] and "Repetita" in model.calls[0][1]
    assert ai.spent_this_month(Store(web.path), NOW) > 0  # in the ledger, as any call
    # AUDIT 165: the cost as a number is written, never "3.9e-05".
    cost = re.search(r"out, ([0-9.,]+) US dollars\)", answered)
    assert cost and float(cost[1]) > 0 and not re.search(r"\de-\d", answered)
    # The SDK's error, said by its kind; a refusal or a cut answer, said as such.
    monkeypatch.setattr(ai, "coach_from_env", lambda: Fake(error="AuthenticationError"))
    failed = web.post(f"/admin/{ADMIN}/checks/ai")
    assert failed.status_code == 502 and "gave no answer: AuthenticationError" in unescape(failed.text)
    monkeypatch.setattr(ai, "coach_from_env", lambda: Fake(None))
    assert "no usable answer" in unescape(web.post(f"/admin/{ADMIN}/checks/ai").text)
    # Past the month's cap, the question is not asked.
    monkeypatch.setenv("CPS_AI_MONTHLY_CAP_USD", "0")
    capped = Fake({"answer": "no"})
    monkeypatch.setattr(ai, "coach_from_env", lambda: capped)
    assert "the month's cap" in unescape(web.post(f"/admin/{ADMIN}/checks/ai").text) and capped.calls == []


def test_a_key_the_app_cannot_use_is_said(web, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-not-a-real-key")
    monkeypatch.setenv("CPS_AI_COACH_MODEL", "not-a-priced-model")
    ai.coach_from_env.cache_clear()
    view = service.launch_checks_view(web.path, NOW)
    assert view["ai"]["key"] and not view["ai"]["on"]
    page = unescape(web.get(f"/admin/{ADMIN}/checks").text)
    assert "A key is set, but the app cannot use it" in page and "sk-ant" not in page


def test_the_e_mails_are_signed_with_the_apps_name_in_every_language():
    # AUDIT 159: the French e-mails said "plan d'études" where the pages said "Plan de révision";
    # since D235 every e-mail is signed with the app's name, Repetita, the same in every language.
    from cps import APP_NAME
    from cps.locales import es, fr, it

    signed = [key for key in fr.MESSAGES if key.startswith("Hello,")]
    assert len(signed) == 2 and all(key.endswith("\n\n" + APP_NAME) for key in signed)
    for language in (fr, it, es):
        assert all(language.MESSAGES[key].endswith("\n\n" + APP_NAME) for key in signed)
    assert not [text for text in fr.MESSAGES.values() if "plan d'études" in text.lower()]


def test_the_page_says_why_the_api_refused(web, monkeypatch):
    # AUDIT 162: the kind alone, "BadRequestError", did not say why; the API's own sentence does.
    anthropic = pytest.importorskip("anthropic")
    httpx2 = pytest.importorskip("httpx2")
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    body = {
        "type": "error",
        "error": {"type": "invalid_request_error", "message": "Your credit balance is too low."},
    }
    refused = anthropic.BadRequestError(
        "Error code: 400", response=httpx2.Response(400, request=request), body=body
    )
    assert ai.api_said(refused) == "BadRequestError (400): Your credit balance is too low."
    assert (
        ai.api_said(anthropic.APIConnectionError(request=request)) == "APIConnectionError: Connection error."
    )

    provider = ai.AnthropicProvider("sk-ant-not-a-real-key", ai.COACH_MODEL)

    def fail(**_):
        raise refused

    monkeypatch.setattr(provider._client.messages, "create", fail)
    monkeypatch.setattr(ai, "coach_from_env", lambda: provider)
    page = unescape(web.post(f"/admin/{ADMIN}/checks/ai").text)
    assert "BadRequestError (400): Your credit balance is too low." in page
    assert "sk-ant-not-a-real-key" not in page
