"""Memória de longo prazo: histórico com restaurar, mapa, saúde, organização semanal e revisão automática."""

import json
import threading
from datetime import date, datetime, timedelta

import pytest

from app.services import memory_insights
from app.services.chat_service import PROMPT_VERSION, REVIEW_LABEL, ChatService
from app.services.memory_history import MAX_ENTRIES, MemoryHistory, diff_lines
from app.services.memory_service import ORGANIZE_ROUTINE, MemoryService
from app.services.settings_service import SettingsService
from app.utils.json_store import JsonStore
from tests.test_chat_service import FakeProcess, stream


@pytest.fixture
def memory(tmp_path):
    service = MemoryService(tmp_path / "memoria")
    service.ensure_initialized()
    return service


@pytest.fixture
def history(memory, tmp_path):
    return MemoryHistory(memory, tmp_path / ".kira" / "memoria-historico")


# ---- histórico ---------------------------------------------------------------------------------


def test_records_created_changed_and_deleted_files(memory, history):
    before = history.capture()
    memory.write("perfil.md", "# Perfil\n\nGuilherme, desenvolvedor.\n")
    memory.create("projetos/viagem.md")
    memory.delete("pessoas.md")  # arquivo-base: volta vazio (conta como alterado)
    (memory.root / "projetos" / "velho.md").write_text("x", encoding="utf-8")
    snapshot = history.capture()
    (memory.root / "projetos" / "velho.md").unlink()

    entry = history.record(before, "conversa", "me chamo Guilherme")
    assert entry["source_label"] == "Conversa"
    assert entry["label"] == "me chamo Guilherme"
    changes = {c["path"]: c["change"] for c in entry["changes"]}
    assert changes == {"perfil.md": "alterado", "projetos/viagem.md": "criado"}  # pessoas.md voltou igual
    assert history.record(snapshot, "voce")["changes"] == [{"path": "projetos/velho.md", "change": "apagado", "added": 0, "removed": 1}]


def test_no_changes_no_entry(memory, history):
    assert history.record(history.capture(), "conversa") is None
    assert history.entries() == []
    assert history.record(None, "conversa") is None  # memória grande demais: sem versões


def test_diff_and_restore_previous_version(memory, history):
    memory.write("perfil.md", "# Perfil\n\nmora em Belo Horizonte\n")
    before = history.capture()
    memory.write("perfil.md", "# Perfil\n\nmora em São Paulo\n")
    entry = history.record(before, "conversa", "mudei")

    diff = history.diff(entry["id"], "perfil.md")
    kinds = [(line["kind"], line["text"]) for line in diff["lines"]]
    assert ("del", "mora em Belo Horizonte") in kinds and ("add", "mora em São Paulo") in kinds

    restored = history.restore(entry["id"], "perfil.md")
    assert memory.read("perfil.md")["content"] == "# Perfil\n\nmora em Belo Horizonte\n"
    assert restored["source"] == "restaurar"
    assert [e["source"] for e in history.entries()] == ["restaurar", "conversa"]


def test_restore_a_created_file_deletes_it_and_clear_all_is_undoable(memory, history):
    before = history.capture()
    memory.create("projetos/carro.md")
    created = history.record(before, "conversa")
    history.restore(created["id"], "projetos/carro.md")
    assert not (memory.root / "projetos" / "carro.md").exists()

    memory.write("pessoas.md", "# Pessoas\n\n## Ana\nirmã\n")
    before = history.capture()
    memory.clear()
    cleared = history.record(before, "voce", "Apagou toda a memória")
    history.restore(cleared["id"], "pessoas.md")
    assert "## Ana" in memory.read("pessoas.md")["content"]


def test_history_filter_limit_and_prune(memory, history, monkeypatch):
    monkeypatch.setattr("app.services.memory_history.MAX_ENTRIES", 3)
    for number in range(5):
        before = history.capture()
        memory.write("perfil.md", f"# Perfil\n\nversão {number}\n")
        history.record(before, "voce", f"v{number}")
    entries = history.entries()
    assert [e["label"] for e in entries] == ["v4", "v3", "v2"]
    assert history.entries(path="pessoas.md") == []
    blobs = list((history._blobs).glob("*.txt"))
    assert len(blobs) == 4  # versões 1..4 (a 0 só era usada pelas entradas que saíram)
    with pytest.raises(ValueError):
        history.diff("nao-existe", "perfil.md")
    history.clear()
    assert history.entries() == [] and not list(history._blobs.glob("*.txt"))
    assert MAX_ENTRIES >= 100


def test_diff_lines_collapse_long_equal_runs():
    old = "\n".join(f"linha {n}" for n in range(30))
    new = old.replace("linha 15", "linha QUINZE")
    lines = diff_lines(old, new)
    assert {"kind": "del", "text": "linha 15"} in lines and {"kind": "add", "text": "linha QUINZE"} in lines
    gaps = [line for line in lines if line["kind"] == "gap"]
    assert len(gaps) == 2 and len(lines) < 12


# ---- mapa e saúde ------------------------------------------------------------------------------


def test_graph_links_topics_and_mentions(memory):
    memory.write("pessoas.md", "# Pessoas\n\n## Ana Souza\nirmã, mora em Curitiba\n\n## Fatos rápidos\n- nada\n")
    memory.write("projetos/viagem-japao.md", "# Viagem\n\nIr com Ana Souza em abril. Ver [perfil](../perfil.md).\n")
    memory.write("diario/2026-12-18.md", "Falamos da viagem japao e da ana souza.\n")

    data = memory_insights.graph(memory)
    nodes = {n["id"]: n for n in data["nodes"]}
    assert nodes["pessoas.md#ana souza"]["kind"] == "topic"
    assert "pessoas.md#fatos rapidos" not in nodes  # título genérico não vira assunto
    assert nodes["dados/rotinas.json#organizar memoria"]["label"] == "Organizar memória"  # rotinas viram assuntos
    edges = {(e["source"], e["target"], e["kind"]) for e in data["edges"]}
    assert ("pessoas.md", "pessoas.md#ana souza", "contem") in edges
    assert ("projetos/viagem-japao.md", "perfil.md", "link") in edges
    assert ("diario/2026-12-18.md", "pessoas.md#ana souza", "mencao") in edges  # sem acento/maiúscula
    assert ("diario/2026-12-18.md", "projetos/viagem-japao.md", "mencao") in edges  # nome do arquivo citado
    assert ("MEMORIA.md", "perfil.md", "link") in edges
    assert nodes["pessoas.md#ana souza"]["degree"] >= 3


def test_health_finds_issues_and_fixes_the_index(memory):
    memory.write("projetos/carro.md", "# Carro\n\nRevisão em março. Veja [manual](manual.md).\n")
    (memory.root / "dados" / "extra.json").write_text("{quebrado", encoding="utf-8")
    memory.write("diario/2026-01-02.md", "antigo\n")
    memory.write("diario/2026-12-17.md", "recente\n")

    report = memory_insights.health(memory, today=date(2026, 12, 18))
    kinds = {i["kind"]: i for i in report["issues"]}
    assert kinds["not_indexed"]["paths"] == ["projetos/carro.md"]
    assert kinds["broken_links"]["paths"] == ["projetos/carro.md → manual.md"]
    assert kinds["invalid_json"]["paths"] == ["dados/extra.json"]
    assert kinds["old_diary"]["paths"] == ["diario/2026-01-02.md"]
    assert "perfil.md" in kinds["empty"]["paths"]
    assert report["stats"]["diary_days"] == 2 and report["stats"]["first_diary"] == "2026-01-02"
    assert 0 <= report["score"] < 100

    assert memory_insights.index_missing(memory) == 1
    index = memory.read("MEMORIA.md")["content"]
    assert "- [projetos/carro.md](projetos/carro.md) — Carro" in index
    assert index.index("projetos/carro.md") < index.index("## Fatos rápidos")
    assert memory_insights.index_missing(memory) == 0


def test_health_warns_when_index_is_too_big(memory):
    memory.write("MEMORIA.md", "# Memória\n\n" + "- fato muito importante\n" * 400)
    report = memory_insights.health(memory)
    assert any(i["kind"] == "index_size" and i["severity"] == "danger" for i in report["issues"])


# ---- organização semanal -----------------------------------------------------------------------


def test_organize_routine_is_in_the_template_on_sunday_night(memory):
    routine = next(r for r in memory.routines_full() if r["nome"] == ORGANIZE_ROUTINE["nome"])
    assert routine["agenda"] == {"hora": "20:00", "dias": [7], "ativa": True}
    assert "organizar memória" in routine["gatilhos"]


# ---- revisão automática e histórico na conversa ------------------------------------------------


class Clock:
    def __init__(self):
        self.now = datetime.now().astimezone()

    def __call__(self):
        return self.now


class ReviewHarness:
    def __init__(self, tmp_path, processes):
        self.calls, self.events = [], []
        self.done = threading.Event()
        self.settings = SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="")
        self.memory = MemoryService(tmp_path / "memoria")
        self.memory.ensure_initialized()
        self.history = MemoryHistory(self.memory, tmp_path / ".kira" / "memoria-historico")
        self.clock = Clock()
        self._processes = list(processes)

        def start(executable, arguments, cwd, env):
            self.calls.append({"arguments": arguments})
            return self._processes.pop(0)

        self.service = ChatService(
            store=JsonStore(tmp_path / "conversa.json", dict),
            memory=self.memory,
            settings=self.settings,
            work_dir=tmp_path / ".kira",
            find_executable=lambda: "claude.exe",
            start_process=start,
            history=self.history,
            clock=self.clock,
        )
        self.service.set_listener(self._on_event)

    def _on_event(self, event):
        self.events.append(event)
        if event["type"] == "done":
            self.done.set()

    def send(self, text):
        self.done.clear()
        self.service.send(text)
        assert self.done.wait(5)

    def wait_done(self):
        assert self.done.wait(5)
        self.done.clear()


def editing_process(memory, path, content, reply="ok"):
    """O "Claude" falso escreve na memória no meio da resposta."""
    lines = stream([reply])

    def generate():
        for number, item in enumerate(lines):
            if number == 1:
                memory.write(path, content)
            yield item

    process = FakeProcess([])
    process.stdout = generate()
    return process


def test_reply_records_memory_changes_in_history_and_message(tmp_path):
    harness = ReviewHarness(tmp_path, [])
    harness._processes.append(editing_process(harness.memory, "perfil.md", "# Perfil\n\nGui\n", reply="Anotei!"))
    harness.send("me chamo Gui")

    message = harness.service.state()["messages"][-1]
    assert message["memory_changed"] is True and message["memory_files"] == ["perfil.md"]
    entry = harness.history.entries()[0]
    assert entry["source"] == "conversa" and entry["label"] == "me chamo Gui"


def test_review_runs_silently_after_idle_and_only_once(tmp_path):
    harness = ReviewHarness(tmp_path, [FakeProcess(stream(["a"])), FakeProcess(stream(["b"]))])
    harness.send("gosto de café sem açúcar")
    assert harness.service.maybe_review(20) is False  # só 1 mensagem nova
    harness.send("e minha irmã é a Ana")
    assert harness.service.maybe_review(20) is False  # ainda não ficou parada

    harness.clock.now += timedelta(minutes=21)
    review = editing_process(harness.memory, "pessoas.md", "# Pessoas\n\n## Ana\nirmã\n", reply="NADA")
    harness._processes.append(review)
    harness.done.clear()
    assert harness.service.maybe_review(20) is True
    harness.wait_done()

    done = harness.events[-1]
    assert done["discarded"] is True and done["message"]["memory_changed"] is True
    assert "Revisão da memória pela KIRA" in review.stdin.getvalue().decode("utf-8")
    assert "--resume" in harness.calls[-1]["arguments"]  # mesma sessão: o Claude ainda tem a conversa
    assert len(harness.service.state()["messages"]) == 4  # nada novo na conversa
    assert harness.history.entries()[0]["source"] == "revisao"
    assert harness.history.entries()[0]["label"] == REVIEW_LABEL
    assert harness.service.maybe_review(20) is False  # já revisada


def test_review_skips_when_session_is_from_old_instructions(tmp_path):
    harness = ReviewHarness(tmp_path, [FakeProcess(stream(["a"])), FakeProcess(stream(["b"]))])
    harness.send("um")
    harness.send("dois")
    data = json.loads((tmp_path / "conversa.json").read_text(encoding="utf-8"))
    data["prompt_version"] = PROMPT_VERSION - 1
    (tmp_path / "conversa.json").write_text(json.dumps(data), encoding="utf-8")
    harness.clock.now += timedelta(hours=1)
    assert harness.service.maybe_review(20) is False
    assert harness.service.maybe_review(20) is False  # marcada: não tenta de novo


def test_scheduler_calls_review_when_enabled(tmp_path, memory):
    from app.services.scheduler_service import SchedulerService

    settings = SettingsService(JsonStore(tmp_path / "s.json", dict), default_music_folder="")
    calls = []
    scheduler = SchedulerService(
        memory, settings, JsonStore(tmp_path / "ag.json", dict), run=lambda turn, wait: True,
        review=lambda minutes: calls.append(minutes) or True,
    )
    settings.update({"schedule": {"enabled": False}})
    assert scheduler.tick() == ["revisao"] and calls == [20]
    settings.update({"memory": {"auto_review": False}})
    assert scheduler.tick() == []
    settings.update({"memory": {"auto_review": True}, "ai": {"memory_enabled": False}})
    assert scheduler.tick() == []


def test_memory_settings_are_clamped(tmp_path):
    settings = SettingsService(JsonStore(tmp_path / "s.json", dict), default_music_folder="")
    assert settings.get()["memory"] == {"auto_review": True, "review_idle_minutes": 20}
    assert settings.update({"memory": {"review_idle_minutes": 1}})["memory"]["review_idle_minutes"] == 5
    assert settings.update({"memory": {"review_idle_minutes": 9999}})["memory"]["review_idle_minutes"] == 240
