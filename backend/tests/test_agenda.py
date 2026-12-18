"""Agenda local: eventos, repetição, "só este / próximos / todos", agendas, alertas, camadas e ferramentas."""

from datetime import date, datetime

import pytest

from app.services import agenda_layers
from app.services.agenda_service import AgendaService, alert_text, describe_recurrence, expand, normalize_recurrence
from app.services.tools import agenda_tools
from app.services.tools.base import ToolContext
from app.utils.json_store import JsonStore


class Clock:
    def __init__(self, value="2026-12-18T09:00"):
        self.now = datetime.fromisoformat(value)

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def agenda(tmp_path, clock):
    return AgendaService(JsonStore(tmp_path / "agenda.json", dict), clock=clock)


def titles(items):
    return [(i["start"], i["title"]) for i in items]


# ---- eventos simples ---------------------------------------------------------------------------


def test_defaults_and_simple_event(agenda):
    state = agenda.state()
    assert [c["name"] for c in state["calendars"]] == ["Pessoal", "Trabalho", "Saúde", "Aniversários"]
    assert state["prefs"]["week_start"] == 0 and state["prefs"]["layers"]["feriados"] is True

    event = agenda.create_event({"title": " Dentista ", "start": "2026-12-19T15:00", "end": "2026-12-19T16:00", "calendar": "Saúde", "location": "Centro"})
    assert event["title"] == "Dentista" and event["calendar"] == "saude" and event["alerts"] == [10]
    found = agenda.occurrences("2026-12-19", "2026-12-19")
    assert titles(found) == [("2026-12-19T15:00", "Dentista")]
    assert found[0]["color"] == "#22c55e" and found[0]["id"] == event["id"]


def test_validation_and_defaults(agenda):
    with pytest.raises(ValueError, match="título"):
        agenda.create_event({"title": "", "start": "2026-12-19T15:00"})
    with pytest.raises(ValueError, match="Data inválida"):
        agenda.create_event({"title": "x", "start": "amanhã"})
    with pytest.raises(ValueError, match="depois do início"):
        agenda.create_event({"title": "x", "start": "2026-12-19T15:00", "end": "2026-12-19T14:00"})
    only_date = agenda.create_event({"title": "Sem hora", "start": "2026-12-20"})
    assert (only_date["start"], only_date["end"]) == ("2026-12-20T09:00", "2026-12-20T10:00")  # 9h, duração padrão
    trip = agenda.create_event({"title": "Viagem", "start": "2026-12-22", "end": "2026-12-26", "all_day": True})
    assert trip["alerts"] == []  # dia inteiro: sem alerta padrão
    assert titles(agenda.occurrences("2026-12-24", "2026-12-24")) == [("2026-12-22", "Viagem")]  # vários dias
    with pytest.raises(ValueError, match="Período grande"):
        agenda.occurrences("2026-01-01", "2027-12-31")


# ---- repetição ---------------------------------------------------------------------------------


def test_recurrence_rules():
    base = {"id": "e", "title": "x", "calendar": "pessoal", "all_day": False, "start": "2026-01-31T10:00", "end": "2026-01-31T11:00"}
    monthly = {**base, "recurrence": {"freq": "monthly", "interval": 1}}
    assert [o["occurrence"] for o in expand([monthly], date(2026, 1, 1), date(2026, 4, 30))] == [
        "2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30"]  # "todo dia 31": último dia nos meses curtos
    weekly = {**base, "start": "2026-12-14T08:00", "end": "2026-12-14T08:30", "recurrence": {"freq": "weekly", "interval": 2, "days": [1, 3], "count": 3}}
    assert [o["occurrence"] for o in expand([weekly], date(2026, 12, 1), date(2027, 2, 1))] == ["2026-12-14", "2026-12-16", "2026-12-28"]
    yearly = {**base, "all_day": True, "start": "2024-02-29", "end": "2024-02-29", "recurrence": {"freq": "yearly", "interval": 1}}
    assert [o["start"] for o in expand([yearly], date(2025, 1, 1), date(2026, 12, 31))] == ["2025-02-28", "2026-02-28"]
    daily = {**base, "start": "2026-12-01T07:00", "end": "2026-12-01T07:15", "recurrence": {"freq": "daily", "interval": 3, "until": "2026-12-10"}, "exceptions": ["2026-12-04"]}
    assert [o["occurrence"] for o in expand([daily], date(2026, 12, 1), date(2026, 12, 31))] == ["2026-12-01", "2026-12-07", "2026-12-10"]
    assert describe_recurrence({"freq": "weekly", "interval": 1, "days": [1, 2, 3, 4, 5]}) == "Toda semana (dias úteis)"
    assert describe_recurrence({"freq": "monthly", "interval": 2, "count": 6}) == "A cada 2 meses, 6 vezes"
    with pytest.raises(ValueError):
        normalize_recurrence({"freq": "weekly", "days": [9]}, datetime(2026, 12, 18))
    with pytest.raises(ValueError):
        normalize_recurrence({"freq": "daily", "until": "2020-01-01"}, datetime(2026, 12, 18))


def make_series(agenda):
    return agenda.create_event({
        "title": "Academia", "start": "2026-12-14T07:00", "end": "2026-12-14T08:00",
        "recurrence": {"freq": "weekly", "interval": 1, "days": [1, 3, 5]},
    })


def test_edit_only_this_occurrence(agenda):
    series = make_series(agenda)
    moved = agenda.update_event(series["id"], {"start": "2026-12-16T18:00", "end": "2026-12-16T19:00", "title": "Academia (tarde)"}, "this", "2026-12-16")
    assert moved["recurrence"] is None and moved["series"] == series["id"]
    week = titles(agenda.occurrences("2026-12-14", "2026-12-20"))
    assert week == [("2026-12-14T07:00", "Academia"), ("2026-12-16T18:00", "Academia (tarde)"), ("2026-12-18T07:00", "Academia")]


def test_edit_this_and_following_splits_the_series(agenda):
    series = make_series(agenda)
    agenda.update_event(series["id"], {"start": "2026-12-23T06:00", "end": "2026-12-23T07:00"}, "following", "2026-12-23")
    result = titles(agenda.occurrences("2026-12-21", "2026-12-27"))
    assert result == [("2026-12-21T07:00", "Academia"), ("2026-12-23T06:00", "Academia"), ("2026-12-25T06:00", "Academia")]
    assert agenda.get_event(series["id"])["recurrence"]["until"] == "2026-12-22"


def test_edit_all_from_an_occurrence_shifts_the_whole_series(agenda):
    series = make_series(agenda)
    # Arrastou a ocorrência de 18/12 para 1 hora depois e escolheu "todos".
    agenda.update_event(series["id"], {"start": "2026-12-18T08:00", "end": "2026-12-18T09:00"}, "all", "2026-12-18")
    event = agenda.get_event(series["id"])
    assert (event["start"], event["end"]) == ("2026-12-14T08:00", "2026-12-14T09:00")


def test_delete_scopes_and_empty_series_disappears(agenda):
    series = make_series(agenda)
    agenda.delete_event(series["id"], "this", "2026-12-14")
    assert titles(agenda.occurrences("2026-12-14", "2026-12-14")) == []
    agenda.delete_event(series["id"], "following", "2026-12-18")
    assert len(agenda.occurrences("2026-12-14", "2027-01-31")) == 1  # só a de 16/12 sobrou
    agenda.delete_event(series["id"], "this", "2026-12-16")
    with pytest.raises(ValueError, match="não encontrado"):
        agenda.get_event(series["id"])  # a série ficou vazia e saiu


def test_duplicate_and_search(agenda):
    event = agenda.create_event({"title": "Reunião com João", "start": "2026-12-21T10:00", "notes": "pauta do orçamento"})
    copy = agenda.duplicate_event(event["id"])
    assert copy["title"] == "Reunião com João (cópia)" and copy["id"] != event["id"]
    found = agenda.search("orcamento")
    assert {e["id"] for e in found} == {event["id"], copy["id"]} and found[0]["next"] == "2026-12-21T10:00"  # a cópia tem as mesmas notas
    assert agenda.search("") == []


# ---- agendas e preferências --------------------------------------------------------------------


def test_calendars_save_moves_events_of_deleted_calendar(agenda):
    event = agenda.create_event({"title": "Consulta", "start": "2026-12-21T10:00", "calendar": "saude"})
    state = agenda.save_calendars(
        [{"id": "pessoal", "name": "Pessoal", "color": "#111111"}, {"name": "Faculdade", "color": "#ff0000", "visible": False}], move_to="pessoal"
    )
    assert [(c["id"], c["visible"]) for c in state["calendars"]] == [("pessoal", True), ("faculdade", False)]
    assert agenda.get_event(event["id"])["calendar"] == "pessoal"
    with pytest.raises(ValueError):
        agenda.save_calendars([])
    with pytest.raises(ValueError, match="Já existe"):
        agenda.save_calendars([{"name": "A"}, {"name": "a"}])


def test_prefs_are_validated(agenda):
    prefs = agenda.save_prefs({"week_start": 1, "view": "week", "default_alert": 99999999, "work_start": "25:00", "layers": {"feriados": False, "x": True}})["prefs"]
    assert prefs["week_start"] == 1 and prefs["view"] == "week"
    assert prefs["default_alert"] == 4 * 7 * 24 * 60 and prefs["work_start"] == "08:00"
    assert prefs["layers"]["feriados"] is False and "x" not in prefs["layers"]


# ---- alertas -----------------------------------------------------------------------------------


def test_alerts_create_reminders_once(agenda, clock):
    created = []
    agenda.set_alert_handler(lambda text, when: created.append((text, when)))
    agenda.create_event({"title": "Dentista", "start": "2026-12-18T09:20", "alerts": [10, 0], "location": "Centro"})
    clock.now = datetime.fromisoformat("2026-12-18T09:09")
    assert agenda.check_alerts() == []
    clock.now = datetime.fromisoformat("2026-12-18T09:10")
    assert agenda.check_alerts() == ["Em 10 min: Dentista (às 09:20) · Centro"]
    assert agenda.check_alerts() == []  # não repete
    clock.now = datetime.fromisoformat("2026-12-18T09:45")  # PC dormiu: passou mais de 10 min do alerta "na hora"
    assert agenda.check_alerts() == []
    assert len(created) == 1


def test_alert_texts():
    occurrence = {"title": "Aniversário da Ana", "all_day": True, "start": "2026-12-20", "location": ""}
    assert alert_text(occurrence, 1440) == "Amanhã: Aniversário da Ana (o dia todo)"
    assert alert_text({**occurrence, "all_day": False, "start": "2026-12-20T10:00"}, 90) == "Em 1 h 30 min: Aniversário da Ana (às 10:00)"


def test_day_summary(agenda):
    agenda.create_event({"title": "Dentista", "start": "2026-12-18T15:00"})
    agenda.create_event({"title": "Folga", "start": "2026-12-18", "all_day": True})
    assert agenda.day_summary() == "- Agenda de hoje (2): dia inteiro Folga; 15:00 Dentista"


# ---- camadas -----------------------------------------------------------------------------------


def test_easter_and_holidays():
    assert agenda_layers.easter(2026) == date(2026, 4, 5)
    assert agenda_layers.easter(2027) == date(2027, 3, 28)
    names = {h["start"]: h["title"] for h in agenda_layers.holidays(2026)}
    assert names["2026-04-03"] == "Sexta-feira Santa"
    assert names["2026-02-16"] == "Carnaval" and names["2026-06-04"] == "Corpus Christi"
    assert names["2026-05-10"] == "Dia das Mães" and names["2026-08-09"] == "Dia dos Pais"
    assert names["2026-11-20"].startswith("Dia Nacional de Zumbi")


def test_layers_combine_everything():
    routines = [{"nome": "Bom dia", "passos": 3, "agenda": {"hora": "08:00", "dias": [1, 2, 3, 4, 5], "ativa": True}}]
    reminders = [
        {"id": "r1", "text": "Beber água", "kind": "lembrete", "due": "2026-12-18T10:00:00-03:00", "status": "pending",
         "repeat": {"every": "day"}, "repeat_label": "todo dia"},
        {"id": "r2", "text": "Antigo", "kind": "lembrete", "due": "2026-12-18T10:00:00-03:00", "status": "done"},
    ]
    tasks = [{"id": "t1", "title": "Entregar relatório", "due": "2026-12-19", "column": "andamento", "priority": "alta"},
             {"id": "t2", "title": "Feita", "due": "2026-12-19", "column": "concluidas", "priority": "media"}]
    on = {"rotinas": True, "lembretes": True, "tarefas": True, "feriados": True, "diario": True}
    items = agenda_layers.build_layers(date(2026, 12, 18), date(2026, 12, 25), on, routines, True, reminders, tasks, {"concluidas"}, ["2026-12-18", "2026-11-01"])
    kinds = {}
    for item in items:
        kinds.setdefault(item["kind"], []).append(item)
    assert len(kinds["rotina"]) == 6 and kinds["rotina"][0]["start"] == "2026-12-18T08:00"
    assert len(kinds["lembrete"]) == 8 and kinds["lembrete"][1]["start"] == "2026-12-19T10:00"
    assert [(t["title"], t["status"]) for t in kinds["tarefa"]] == [("Entregar relatório", "pendente"), ("Feita", "feita")]
    assert [h["title"] for h in kinds["feriado"]] == ["Véspera de Natal", "Natal"]
    assert [d["start"] for d in kinds["diario"]] == ["2026-12-18"]
    off = agenda_layers.build_layers(date(2026, 12, 18), date(2026, 12, 25), {}, routines, True, reminders, tasks, set(), [])
    assert off == []
    paused = agenda_layers.build_layers(date(2026, 12, 18), date(2026, 12, 18), {"rotinas": True}, routines, False, [], [], set(), [])
    assert paused[0]["status"] == "desligada"


# ---- ferramentas -------------------------------------------------------------------------------


def test_tools_create_list_update_delete(agenda):
    emitted = []
    ctx = ToolContext(services={"agenda": agenda, "agenda_layers": lambda s, e: []}, emit_ui=lambda channel, payload: emitted.append(channel))
    tools = {tool.name: tool for tool in agenda_tools.TOOLS}
    result = tools["agenda_criar"].handler(
        {"titulo": "Inglês", "inicio": "2026-12-21T19:00", "fim": "2026-12-21T20:00", "repetir": "semanal", "dias_semana": [1, 3], "agenda": "Pessoal"}, ctx
    )
    assert "Toda semana (seg, qua)" in result.text and emitted == ["agenda"]
    listing = tools["agenda_listar"].handler({"de": "2026-12-21", "ate": "2026-12-24"}, ctx).text
    assert "2026-12-21 19:00–20:00 Inglês" in listing and "2026-12-23 19:00–20:00 Inglês" in listing
    event_id = agenda.search("ingles")[0]["id"]
    tools["agenda_atualizar"].handler({"id": f"{event_id}@2026-12-23", "titulo": "Inglês (aula)"}, ctx)
    assert agenda.get_event(event_id)["title"] == "Inglês (aula)"
    assert tools["agenda_apagar"].risk == "confirm"
    tools["agenda_apagar"].handler({"id": event_id}, ctx)
    assert agenda.search("ingles") == []
    assert "Nenhum evento" in tools["agenda_listar"].handler({"buscar": "nada"}, ctx).text
