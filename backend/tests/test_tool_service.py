import json
import threading
import time

import pytest

from app.services.settings_service import SettingsService
from app.services.tool_service import ToolService
from app.services.tools.base import CONFIRM, DANGER, FREE, Tool, ToolContext, ToolResult, schema
from app.utils.json_store import JsonStore


def make_tools(calls):
    def handler(name):
        def run(args, ctx):
            calls.append((name, args))
            if args.get("falhar"):
                raise ValueError("deu ruim")
            return ToolResult(text=f"{name} ok", summary="feito", items=[{"label": "x", "path": "C:/x"}])

        return run

    return [
        Tool("livre", "Livre", "", schema({"falhar": {"type": "boolean"}}), handler("livre"), risk=FREE),
        Tool("pergunta", "Pergunta", "", schema(), handler("pergunta"), risk=CONFIRM, confirm="Pode?"),
        Tool("perigo", "Perigo", "", schema(), handler("perigo"), risk=DANGER),
    ]


@pytest.fixture
def setup(tmp_path):
    calls, actions = [], []
    settings = SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="")
    service = ToolService(make_tools(calls), ToolContext(services={}), settings, tmp_path / "acoes.jsonl")
    service.set_listener(actions.append)
    return service, settings, calls, actions


def answer_when_asked(service, actions, decision):
    """Simula o usuário clicando no cartão assim que a pergunta aparece."""

    def worker():
        for _ in range(200):
            awaiting = [a for a in actions if a["status"] == "awaiting"]
            if awaiting:
                service.decide(awaiting[-1]["id"], decision)
                return
            time.sleep(0.01)

    threading.Thread(target=worker, daemon=True).start()


def test_free_tool_runs_and_publishes_card(setup):
    service, _, calls, actions = setup
    result = service.call_mcp("livre", {})
    assert result == {"content": [{"type": "text", "text": "livre ok"}], "isError": False}
    assert [a["status"] for a in actions] == ["running", "done"]
    assert actions[-1]["items"][0]["path"] == "C:/x"
    assert calls == [("livre", {})]


def test_errors_become_mcp_errors(setup):
    service, _, _, actions = setup
    result = service.call_mcp("livre", {"falhar": True})
    assert result["isError"] is True and "deu ruim" in result["content"][0]["text"]
    assert actions[-1]["status"] == "error"


def test_confirm_allow_once(setup):
    service, settings, calls, actions = setup
    answer_when_asked(service, actions, "allow")
    assert service.call_mcp("pergunta", {})["isError"] is False
    assert calls == [("pergunta", {})]
    assert settings.get()["ai"]["always_allow"] == []


def test_confirm_deny_does_not_run(setup):
    service, _, calls, actions = setup
    answer_when_asked(service, actions, "deny")
    result = service.call_mcp("pergunta", {})
    assert "NEGOU" in result["content"][0]["text"]
    assert calls == []
    assert actions[-1]["status"] == "denied"


def test_always_allow_skips_next_confirmation(setup):
    service, settings, calls, actions = setup
    answer_when_asked(service, actions, "always")
    service.call_mcp("pergunta", {})
    assert settings.get()["ai"]["always_allow"] == ["pergunta"]
    actions.clear()
    service.call_mcp("pergunta", {})  # não pergunta de novo
    assert "awaiting" not in [a["status"] for a in actions]
    assert len(calls) == 2


def test_danger_always_asks_even_if_marked(setup):
    service, settings, calls, actions = setup
    settings.update({"ai": {"always_allow": ["perigo"]}})
    answer_when_asked(service, actions, "allow")
    service.call_mcp("perigo", {})
    assert any(a["status"] == "awaiting" and a["allow_always"] is False for a in actions)


def test_cancel_pending_denies(setup):
    service, _, calls, actions = setup

    def stop_soon():
        for _ in range(200):
            if service.pending_count():
                service.cancel_pending()
                return
            time.sleep(0.01)

    threading.Thread(target=stop_soon, daemon=True).start()
    service.call_mcp("pergunta", {})
    assert calls == [] and actions[-1]["status"] == "denied"


def test_log_is_written_and_readable(setup, tmp_path):
    service, _, _, _ = setup
    service.call_mcp("livre", {"falhar": False})
    lines = (tmp_path / "acoes.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[-1])["tool"] == "livre"
    assert service.recent_log()[0]["status"] == "done"
    service.clear_log()
    assert service.recent_log() == []


def test_unknown_tool_and_quick_run_without_confirmation(setup):
    service, _, calls, _ = setup
    assert service.call_mcp("nao_existe", {})["isError"] is True
    assert service.run("pergunta", {}, confirm=False)["status"] == "done"
    assert calls == [("pergunta", {})]


def test_decide_rejects_unknown(setup):
    service, _, _, _ = setup
    with pytest.raises(ValueError):
        service.decide("x", "allow")
    with pytest.raises(ValueError):
        service.decide("x", "talvez")
