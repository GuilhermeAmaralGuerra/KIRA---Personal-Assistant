"""Menu Rotinas: criar, editar e apagar rotinas pela tela e histórico do agendador."""

import json
from unittest.mock import MagicMock

import pytest

from app.services.memory_service import MemoryService, validate_routine

from tests.test_agendamentos import Env


@pytest.fixture
def memory(tmp_path):
    service = MemoryService(tmp_path / "memoria")
    service.ensure_initialized()
    return service


NEW = {"nome": "Fim do expediente", "gatilhos": ["fim do expediente", " encerrar o dia "], "passos": ["Listar os lembretes de amanhã", "Tocar lofi"],
       "agenda": {"hora": "18:00", "dias": [1, 2, 3, 4, 5], "ativa": True}}


def test_full_routines_include_triggers_and_steps(memory):
    good_morning = next(r for r in memory.routines_full() if r["nome"] == "Bom dia")

    assert good_morning["gatilhos"] == ["bom dia", "começar o dia"]
    assert len(good_morning["passos"]) == 4 and good_morning["agenda"] is None


def test_create_a_routine(memory):
    routines = memory.save_routine(None, NEW)

    created = next(r for r in routines if r["nome"] == "Fim do expediente")
    assert created["gatilhos"] == ["fim do expediente", "encerrar o dia"]
    assert created["agenda"] == {"hora": "18:00", "dias": [1, 2, 3, 4, 5], "ativa": True}


def test_edit_keeps_fields_the_screen_does_not_know(memory):
    data = json.loads(memory.read("dados/rotinas.json")["content"])
    data["rotinas"][0]["observacoes"] = "não esquecer o guarda-chuva"
    memory.write("dados/rotinas.json", json.dumps(data, ensure_ascii=False))

    memory.save_routine("Bom dia", {**NEW, "nome": "Bom dia!", "agenda": None})

    saved = json.loads(memory.read("dados/rotinas.json")["content"])["rotinas"][0]
    assert saved["nome"] == "Bom dia!" and saved["observacoes"] == "não esquecer o guarda-chuva"
    assert "agenda" not in saved


def test_names_must_be_unique(memory):
    with pytest.raises(ValueError, match="Já existe"):
        memory.save_routine(None, {**NEW, "nome": "bom dia"})
    memory.save_routine("Bom dia", {**NEW, "nome": "Bom dia"})  # salvar ela mesma pode


def test_editing_a_routine_that_disappeared(memory):
    with pytest.raises(ValueError, match="não encontrada"):
        memory.save_routine("Sumiu", NEW)


@pytest.mark.parametrize(
    "routine,message",
    [
        ({**NEW, "nome": "  "}, "nome"),
        ({**NEW, "passos": ["", " "]}, "pelo menos um passo"),
        ({**NEW, "passos": ["x" * 301]}, "300"),
        ({**NEW, "agenda": {"hora": "25:00"}}, "Horário inválido"),
        ({**NEW, "gatilhos": "bom dia"}, "Formato"),
        ("não é rotina", "inválida"),
    ],
)
def test_invalid_routines(routine, message):
    with pytest.raises(ValueError, match=message):
        validate_routine(routine)


def test_delete_a_routine(memory):
    routines = memory.delete_routine("Modo foco")

    assert "Modo foco" not in [r["nome"] for r in routines]
    with pytest.raises(ValueError):
        memory.delete_routine("Modo foco")


def test_broken_file_is_reported(memory):
    (memory.root / "dados" / "rotinas.json").write_text("{quebrado", encoding="utf-8")

    with pytest.raises(ValueError, match="erro"):
        memory.save_routine(None, NEW)
    assert memory.routines_full() == []


# ---- histórico do agendador ------------------------------------------------------------------


def test_history_records_runs_and_missed_ones(tmp_path):
    env = Env(tmp_path)
    env.schedule("Bom dia", "08:00")
    env.scheduler.tick()  # 07:00

    env.clock.go("2026-12-18 08:00:10")
    env.scheduler.tick()
    env.clock.go("2026-12-19 11:00")  # PC desligado às 8h; abriu 3h depois
    env.reopen()
    env.scheduler.tick()

    history = env.scheduler.status()["history"]
    good_morning = [h for h in history if h["nome"] == "Bom dia"]
    assert [h["status"] for h in good_morning] == ["perdida", "rodou"]  # mais recente primeiro
    assert good_morning[1]["horario"].startswith("2026-12-18T08:00")


def test_history_marks_late_and_no_claude(tmp_path):
    env = Env(tmp_path)
    env.schedule("Bom dia", "08:00")
    env.scheduler.tick()
    env.clock.go("2026-12-18 09:00")
    env.scheduler.tick()  # rodou 1 h atrasada (dentro da janela de 2 h)
    env.accept = False
    env.clock.go("2026-12-19 08:00:05")
    env.scheduler.tick()

    statuses = [h["status"] for h in env.scheduler.status()["history"] if h["nome"] == "Bom dia"]
    assert statuses == ["sem_claude", "atrasada"]


def test_history_is_limited(tmp_path):
    from app.services.scheduler_service import MAX_HISTORY, _record
    from datetime import datetime

    state = {"history": []}
    for index in range(MAX_HISTORY + 10):
        _record(state, f"r{index}", datetime(2026, 12, 18, 8), datetime(2026, 12, 18, 8), "rodou")

    assert len(state["history"]) == MAX_HISTORY and state["history"][0]["nome"] == f"r{MAX_HISTORY + 9}"


# ---- pela API ------------------------------------------------------------------------------


def test_api_routines_menu(tmp_path):
    from app.api import Api

    env = Env(tmp_path)
    assistant = MagicMock()
    assistant.scheduler = env.scheduler
    services = {name: MagicMock() for name in ("island", "notes", "music", "now_playing", "files", "storage", "system", "startup")}
    api = Api(settings=env.settings, assistant=assistant, **services)
    api._memory = env.memory

    created = api.routine_save(None, NEW)
    assert created["ok"]
    routine = next(r for r in created["data"]["routines"] if r["nome"] == "Fim do expediente")
    assert routine["proxima"].startswith("2026-12-18T18:00")
    assert created["data"]["history"] == [] and "heartbeat_at" in created["data"]

    assert not api.routine_save(None, {**NEW, "passos": []})["ok"]
    deleted = api.routine_delete("Fim do expediente")
    assert "Fim do expediente" not in [r["nome"] for r in deleted["data"]["routines"]]
