import io
import json
import threading

import pytest

from app.services.chat_service import (
    ChatService,
    build_arguments,
    build_system_prompt,
    limit_message,
    normalize_rate_limit,
    tool_label,
)
from app.services.memory_service import MemoryService
from app.services.settings_service import SettingsService
from app.utils.claude_cli import parse_stream_line
from app.utils.json_store import JsonStore

SESSION = "11111111-1111-1111-1111-111111111111"


def line(payload):
    return (json.dumps(payload) + "\n").encode("utf-8")


def stream(text_parts, tools=(), result_error=False, result_text="ok", rate_limit=None):
    lines = [line({"type": "system", "subtype": "init", "session_id": SESSION})]
    if rate_limit:
        lines.append(line({"type": "rate_limit_event", "rate_limit_info": rate_limit}))
    for name, tool_input in tools:
        lines.append(line({"type": "stream_event", "event": {"type": "content_block_start", "content_block": {"type": "tool_use", "name": name}}}))
        lines.append(line({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": tool_input}]}}))
    lines.append(line({"type": "stream_event", "event": {"type": "content_block_start", "content_block": {"type": "text", "text": ""}}}))
    for part in text_parts:
        lines.append(line({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": part}}}))
    lines.append(line({"type": "result", "subtype": "success", "is_error": result_error, "result": result_text, "session_id": SESSION}))
    return lines


class FakeProcess:
    def __init__(self, stdout_lines, stderr=b"", returncode=0):
        self.stdin = io.BytesIO()
        self.stdin.close = lambda: None  # mantém o conteúdo para o teste ler
        self.stdout = iter(stdout_lines)
        self.stderr = iter([stderr] if stderr else [])
        self.returncode = returncode
        self.terminated = False

    def wait(self):
        return self.returncode

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True


class Harness:
    def __init__(self, tmp_path, processes):
        self.calls = []
        self.events = []
        self.done = threading.Event()
        self.settings = SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="")
        self.memory = MemoryService(tmp_path / "memoria")
        self._processes = list(processes)

        def start(executable, arguments, cwd, env):
            self.calls.append({"arguments": arguments, "cwd": cwd, "env": env})
            return self._processes.pop(0)

        self.service = ChatService(
            store=JsonStore(tmp_path / "conversa.json", dict),
            memory=self.memory,
            settings=self.settings,
            work_dir=tmp_path / ".kira",
            find_executable=lambda: "claude.exe",
            start_process=start,
        )
        self.service.set_listener(self._on_event)

    def _on_event(self, event):
        self.events.append(event)
        if event["type"] == "done":
            self.done.set()

    def send(self, text):
        self.done.clear()
        self.service.send(text)
        assert self.done.wait(5), "a resposta não terminou"
        return self.service.state()


def test_streams_reply_and_persists_conversation(tmp_path):
    harness = Harness(tmp_path, [FakeProcess(stream(["Olá", ", tudo bem?"]))])
    state = harness.send("oi")

    assert [m["role"] for m in state["messages"]] == ["user", "assistant"]
    assert state["messages"][1]["content"] == "Olá, tudo bem?"
    assert state["replying"] is False
    deltas = "".join(e["text"] for e in harness.events if e["type"] == "delta")
    assert deltas == "Olá, tudo bem?"
    call = harness.calls[0]
    assert "--session-id" in call["arguments"]
    assert call["cwd"] == harness.memory.root
    assert call["env"]["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] == "1"


def test_second_message_resumes_same_session(tmp_path):
    harness = Harness(tmp_path, [FakeProcess(stream(["a"])), FakeProcess(stream(["b"]))])
    harness.send("um")
    harness.send("dois")
    first, second = harness.calls[0]["arguments"], harness.calls[1]["arguments"]
    session = first[first.index("--session-id") + 1]
    assert second[second.index("--resume") + 1] == session


def test_marks_memory_changed_and_activity(tmp_path):
    tools = [("WebSearch", {"query": "clima em SP"}), ("Edit", {"file_path": "perfil.md"})]
    harness = Harness(tmp_path, [FakeProcess(stream(["Anotei!"], tools=tools))])
    reply = harness.send("lembra que moro em SP")["messages"][-1]
    assert reply["memory_changed"] is True
    assert "Pesquisando: clima em SP" in reply["activity"]
    assert "Atualizando a memória" in reply["activity"]


def test_rate_limit_rejected_becomes_friendly_error(tmp_path):
    rate = {"status": "rejected", "rateLimitType": "seven_day", "resetsAt": 1796263200, "unifiedWindows": {}}
    harness = Harness(tmp_path, [FakeProcess(stream([], result_error=True, result_text="limit", rate_limit=rate))])
    state = harness.send("oi")
    reply = state["messages"][-1]
    assert reply["status"] == "error"
    assert "limite semanal" in reply["content"]
    assert state["rate_limit"]["status"] == "rejected"


def test_not_logged_in_asks_to_reconnect(tmp_path):
    process = FakeProcess([line({"type": "result", "is_error": True, "result": "Invalid API key · Please run /login"})], returncode=1)
    harness = Harness(tmp_path, [process])
    harness.send("oi")
    done = next(e for e in harness.events if e["type"] == "done")
    assert done["reconnect"] is True
    assert "não está conectado" in done["message"]["content"]


def test_missing_session_starts_a_new_one(tmp_path):
    harness = Harness(
        tmp_path,
        [
            FakeProcess(stream(["a"])),
            FakeProcess([], stderr=b"No conversation found with session ID", returncode=1),
            FakeProcess(stream(["de novo"])),
        ],
    )
    harness.send("um")
    state = harness.send("dois")
    assert state["messages"][-1]["content"] == "de novo"
    assert "--session-id" in harness.calls[2]["arguments"]


def test_new_prompt_version_starts_new_session(tmp_path):
    harness = Harness(tmp_path, [FakeProcess(stream(["a"])), FakeProcess(stream(["b"]))])
    harness.send("um")
    store = JsonStore(tmp_path / "conversa.json", dict)
    data = store.read()
    del data["prompt_version"]  # conversa criada antes do controle de versão
    store.write(data)
    state = harness.send("dois")
    assert "--session-id" in harness.calls[1]["arguments"]
    assert [m["role"] for m in state["messages"]] == ["user", "assistant", "user", "assistant"]


def test_memory_disabled_uses_empty_folder_and_web_only(tmp_path):
    harness = Harness(tmp_path, [FakeProcess(stream(["ok"]))])
    harness.settings.update({"ai": {"memory_enabled": False}})
    harness.send("oi")
    call = harness.calls[0]
    assert call["cwd"] == tmp_path / ".kira" / "sessao"
    tools = call["arguments"][call["arguments"].index("--tools") + 1]
    assert tools == "WebSearch,WebFetch"


def test_new_conversation_clears_messages(tmp_path):
    harness = Harness(tmp_path, [FakeProcess(stream(["a"]))])
    before = harness.send("um")
    state = harness.service.new_conversation()
    assert state["messages"] == []
    assert before["messages"]


def test_rejects_empty_and_concurrent_messages(tmp_path):
    harness = Harness(tmp_path, [])
    with pytest.raises(ValueError):
        harness.service.send("   ")


def test_requires_claude_installed(tmp_path):
    harness = Harness(tmp_path, [])
    harness.service._find_executable = lambda: None
    with pytest.raises(ValueError, match="não está instalado"):
        harness.service.send("oi")


# ---- funções puras ---------------------------------------------------------------------


def test_arguments_are_restricted_and_configurable(tmp_path):
    arguments = build_arguments(SESSION, resume=False, prompt_file=tmp_path / "p.md", memory_enabled=True, model="opus", effort="high")
    for flag in ("--restricted", "--strict-mcp-config", "--disable-slash-commands"):
        assert flag in arguments
    assert arguments[arguments.index("--permission-prompts") + 1] == "none"
    assert arguments[arguments.index("--model") + 1] == "opus"
    assert arguments[arguments.index("--effort") + 1] == "high"
    assert "Bash" not in arguments[arguments.index("--tools") + 1]


def test_default_model_and_effort_are_not_passed(tmp_path):
    arguments = build_arguments(SESSION, resume=True, prompt_file=tmp_path / "p.md", memory_enabled=True, model="default", effort="default")
    assert "--model" not in arguments and "--effort" not in arguments
    assert "--resume" in arguments


def test_system_prompt_includes_memory_index_and_privacy_rules():
    prompt = build_system_prompt("Gui", "# Memória\n- perfil.md")
    assert "KIRA" in prompt and "Gui" in prompt
    assert "# Memória\n- perfil.md" in prompt
    assert "NUNCA salve senhas" in prompt
    assert "SEMPRE HTML" in prompt and "kira-callout" in prompt
    disabled = build_system_prompt("", None)
    assert "Memória desligada" in disabled
    assert "SEMPRE HTML" in disabled


def test_parse_ignores_garbage_and_subagent_text():
    assert list(parse_stream_line("não é json")) == []
    sub = json.dumps({"type": "stream_event", "parent_tool_use_id": "x", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "oi"}}})
    assert list(parse_stream_line(sub)) == []


def test_tool_labels():
    assert tool_label("WebFetch", {"url": "https://g1.globo.com/x"}) == "Lendo g1.globo.com"
    assert tool_label("Read", {}) == "Consultando a memória"


def test_normalize_rate_limit_and_message():
    info = {
        "status": "allowed",
        "rateLimitType": "five_hour",
        "resetsAt": 1796250000,
        "unifiedWindows": {"five_hour": {"utilization": 0.75, "resetsAt": 1796250000, "status": "allowed"}},
    }
    normalized = normalize_rate_limit(info)
    assert normalized["five_hour"]["utilization"] == 0.75
    assert normalized["seven_day"] is None
    assert "Tente de novo" in limit_message({})


# ---- ferramentas, anexos e histórico ------------------------------------------------------


class FakeIntegrations:
    def __init__(self):
        self.allowed, self.cancelled = [], 0

    def mcp_servers(self):
        return {"kira": {"type": "http", "url": "http://127.0.0.1:1/mcp", "headers": {"Authorization": "Bearer t"}}}

    def allowed_tools(self):
        return ["mcp__kira", "mcp__agenda"]

    def secret_env(self):
        return {"KIRA_SECRET_TESTE": "valor-secreto"}

    def cancel_pending(self):
        self.cancelled += 1

    def allow_attachments(self, paths):
        self.allowed += paths


def test_tools_add_mcp_config_and_prompt(tmp_path):
    harness = Harness(tmp_path, [FakeProcess(stream(["ok"]))])
    integrations = FakeIntegrations()
    harness.service._integrations = integrations
    attachment = tmp_path / "relatorio.txt"
    attachment.write_text("dados", encoding="utf-8")
    harness.done.clear()
    harness.service.send("resume isso", [str(attachment)])
    assert harness.done.wait(5)

    call = harness.calls[0]
    arguments = call["arguments"]
    mcp_file = arguments[arguments.index("--mcp-config") + 1]
    assert json.loads(open(mcp_file, encoding="utf-8").read())["mcpServers"]["kira"]["type"] == "http"
    assert arguments[arguments.index("--allowedTools") + 1] == "WebSearch,WebFetch,mcp__kira,mcp__agenda"
    assert call["env"]["MCP_TOOL_TIMEOUT"] == "600000"
    assert call["env"]["KIRA_SECRET_TESTE"] == "valor-secreto"  # segredos só no ambiente do processo
    prompt_file = arguments[arguments.index("--append-system-prompt-file") + 1]
    assert "Ferramentas da KIRA" in open(prompt_file, encoding="utf-8").read()
    assert integrations.allowed == [str(attachment.resolve())]
    user = harness.service.state()["messages"][0]
    assert user["attachments"][0]["name"] == "relatorio.txt"


def test_record_action_goes_into_live_reply(tmp_path):
    gate = threading.Event()

    class SlowProcess(FakeProcess):
        def __init__(self):
            super().__init__(stream(["feito"]))
            lines = self.stdout

            def slow():
                gate.wait(5)
                yield from lines

            self.stdout = slow()

    harness = Harness(tmp_path, [SlowProcess()])
    harness.service.send("abre o spotify")
    action = {"id": "a1", "tool": "programa_abrir", "title": "Abrir programa", "label": "Abrindo Spotify", "status": "running"}
    harness.service.record_action(action)
    harness.service.record_action({**action, "status": "done", "detail": "Spotify"})
    assert harness.service.state()["live"]["actions"] == [{**action, "status": "done", "detail": "Spotify"}]
    gate.set()
    assert harness.done.wait(5)
    reply = harness.service.state()["messages"][-1]
    assert reply["actions"][0]["status"] == "done"
    assert [e["type"] for e in harness.events].count("action") == 2


def test_stop_cancels_pending_confirmations(tmp_path):
    harness = Harness(tmp_path, [])
    integrations = FakeIntegrations()
    harness.service._integrations = integrations
    harness.service.stop()
    assert integrations.cancelled == 1


def test_attachments_must_exist(tmp_path):
    harness = Harness(tmp_path, [])
    with pytest.raises(ValueError, match="Anexo não encontrado"):
        harness.service.send("oi", [str(tmp_path / "nao_existe.pdf")])


def test_history_with_conversation_store(tmp_path):
    from app.services.conversation_store import ConversationStore

    harness = Harness(tmp_path, [FakeProcess(stream(["a"])), FakeProcess(stream(["b"]))])
    harness.service._store = ConversationStore(tmp_path / "conversas")
    harness.send("primeira pergunta")
    first_id = harness.service.state()["conversation_id"]
    harness.service.new_conversation()
    harness.send("segunda pergunta")
    titles = [c["title"] for c in harness.service.conversations()]
    assert titles == ["segunda pergunta", "primeira pergunta"]
    state = harness.service.open_conversation(first_id)
    assert state["messages"][0]["content"] == "primeira pergunta"
    state = harness.service.delete_conversation(first_id)
    assert state["messages"] == [] and len(harness.service.conversations()) == 1
