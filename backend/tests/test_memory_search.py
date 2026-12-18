"""Busca na memória e aviso de memória alterada no meio da conversa. Só pastas temporárias do projeto."""

import os
import time

import pytest

from app.services.chat_service import memory_change_note
from app.services.memory_service import MemoryService, fold

from tests.test_chat_service import FakeProcess, Harness, stream


@pytest.fixture
def memory(tmp_path):
    service = MemoryService(tmp_path / "memoria")
    service.ensure_initialized()
    service.write("perfil.md", "# Perfil\n\nMora em São Paulo.\nTrabalha com suporte de TI.\n")
    service.write("projetos/viagem.md", "# Viagem\n\nViagem para PORTUGAL em março.\nLevar o passaporte.\n")
    service.write("preferencias.md", "# Preferências\n\nGosta de música lofi para focar.\n")
    return service


def _texts(snippet):
    return [snippet["text"][start:end] for start, end in snippet["highlights"]]


# ---- busca ---------------------------------------------------------------------------------


def test_fold_removes_accents_and_case():
    assert fold("Música em SÃO Paulo") == "musica em sao paulo"


def test_search_ignores_accents_and_case(memory):
    result = memory.search("sao paulo")

    assert [r["path"] for r in result["results"]] == ["perfil.md"]
    snippet = result["results"][0]["snippets"][0]
    assert snippet["line"] == 3
    assert _texts(snippet) == ["São", "Paulo"]  # o destaque aponta para o texto original, com acento


def test_search_with_accent_finds_text_without_it(memory):
    memory.write("pessoas.md", "# Pessoas\n\nJoao e o irmao do usuario.\n")

    result = memory.search("João")

    assert [r["path"] for r in result["results"]] == ["pessoas.md"]


def test_every_word_must_appear_in_the_file(memory):
    assert [r["path"] for r in memory.search("viagem passaporte")["results"]] == ["projetos/viagem.md"]
    assert memory.search("viagem lofi")["results"] == []


def test_highlights_each_word_and_counts_matches(memory):
    result = memory.search("viagem portugal")["results"][0]

    assert result["matches"] == 3  # "# Viagem" + "Viagem" e "PORTUGAL" na mesma linha
    snippets = {s["line"]: _texts(s) for s in result["snippets"]}
    assert snippets == {1: ["Viagem"], 3: ["Viagem", "PORTUGAL"]}


def test_file_name_also_matches(memory):
    result = memory.search("viagem")["results"][0]

    assert result["name_match"] is True


def test_short_or_empty_queries_return_nothing(memory):
    for query in ("", "  ", "a"):
        assert memory.search(query)["results"] == []


def test_long_lines_are_cut_around_the_match(memory):
    memory.write("diario/2026-12-18.md", "x" * 500 + " encontrei a palavra chave aqui " + "y" * 500 + "\n")

    snippet = memory.search("palavra chave")["results"][0]["snippets"][0]

    assert len(snippet["text"]) <= 142
    assert snippet["text"].startswith("…") and snippet["text"].endswith("…")
    assert _texts(snippet) == ["palavra", "chave"]


def test_overlapping_words_become_one_highlight(memory):
    snippet = memory.search("paulo aulo")["results"][0]["snippets"][0]

    assert _texts(snippet) == ["Paulo"]


def test_searches_json_files_too(memory):
    result = memory.search("modo foco")

    assert "dados/rotinas.json" in [r["path"] for r in result["results"]]


def test_snippets_are_limited_and_in_file_order(memory):
    memory.write("projetos/muitos.md", "\n".join(f"linha {i} com cafe" for i in range(20)))

    result = next(r for r in memory.search("cafe")["results"] if r["path"] == "projetos/muitos.md")

    assert len(result["snippets"]) == 3
    assert [s["line"] for s in result["snippets"]] == sorted(s["line"] for s in result["snippets"])
    assert result["matches"] == 20


# ---- o que mudou entre mensagens -------------------------------------------------------------


def test_snapshot_changes_when_a_file_changes(memory):
    before = memory.snapshot()
    time.sleep(0.01)
    memory.write("perfil.md", "# Perfil\n\nMora no Rio.\n")

    after = memory.snapshot()

    assert before["perfil.md"] != after["perfil.md"]
    assert before["preferencias.md"] == after["preferencias.md"]


def test_note_lists_changed_and_removed_files():
    note = memory_change_note(
        {"MEMORIA.md": "1", "perfil.md": "1", "velho.md": "1"},
        {"MEMORIA.md": "1", "perfil.md": "2", "novo.md": "1"},
        "# índice",
        index_changed=False,
    )

    assert note.startswith("[Aviso da KIRA")
    assert "Alterados: perfil.md, novo.md." in note
    assert "Apagados: velho.md." in note
    assert "Índice atual" not in note


def test_note_brings_the_new_index_when_it_changed():
    note = memory_change_note({"MEMORIA.md": "1"}, {"MEMORIA.md": "2"}, "# Índice novo\n- perfil.md", index_changed=True)

    assert "Índice atual (MEMORIA.md)" in note and "# Índice novo" in note
    assert "Alterados" not in note  # o índice não é listado como arquivo alterado: vai inteiro


def test_no_note_when_nothing_changed():
    assert memory_change_note({"a.md": "1"}, {"a.md": "1"}, "idx", index_changed=False) == ""


def test_only_a_touched_index_without_new_content_is_not_news():
    assert memory_change_note({"MEMORIA.md": "1"}, {"MEMORIA.md": "2"}, "idx", index_changed=False) == ""


def test_old_conversations_get_only_the_index_once():
    note = memory_change_note({}, {"perfil.md": "1"}, "# idx", index_changed=True)

    assert "Alterados" not in note and "# idx" in note


# ---- pelo chat -----------------------------------------------------------------------------


def _prompt(harness, call_index):
    process_stdin = harness.processes_used[call_index].stdin
    return process_stdin.getvalue().decode("utf-8")


def _harness(tmp_path, replies):
    processes = [FakeProcess(stream([text])) for text in replies]
    harness = Harness(tmp_path, processes)
    harness.processes_used = list(processes)
    return harness


def test_first_message_has_no_notice(tmp_path):
    harness = _harness(tmp_path, ["oi"])

    harness.send("olá")

    assert _prompt(harness, 0) == "olá"


def test_user_edit_in_the_memory_menu_is_announced_on_the_next_message(tmp_path):
    harness = _harness(tmp_path, ["a", "b", "c"])
    harness.send("primeira")
    time.sleep(0.01)
    harness.memory.write("perfil.md", "# Perfil\n\nAgora mora no Rio.\n")

    harness.send("segunda")
    harness.send("terceira")

    second = _prompt(harness, 1)
    assert second.startswith("[Aviso da KIRA") and "perfil.md" in second
    assert second.endswith("segunda")
    assert _prompt(harness, 2) == "terceira"  # avisa uma vez só


def test_index_change_sends_the_new_index(tmp_path):
    harness = _harness(tmp_path, ["a", "b"])
    harness.send("primeira")
    index = harness.memory.read("MEMORIA.md")["content"]
    harness.memory.write("MEMORIA.md", index + "\n- Fato novo: gosta de café\n")

    harness.send("segunda")

    second = _prompt(harness, 1)
    assert "Índice atual (MEMORIA.md)" in second and "gosta de café" in second


def test_the_user_message_on_screen_has_no_notice(tmp_path):
    harness = _harness(tmp_path, ["a", "b"])
    harness.send("primeira")
    harness.memory.write("perfil.md", "# Perfil\n\nmudou\n")

    state = harness.send("segunda")

    assert [m["content"] for m in state["messages"] if m["role"] == "user"] == ["primeira", "segunda"]


def test_memory_off_sends_no_notice(tmp_path):
    harness = _harness(tmp_path, ["a", "b"])
    harness.settings.update({"ai": {"memory_enabled": False}})
    harness.send("primeira")
    harness.memory.write("perfil.md", "# Perfil\n\nmudou\n")

    harness.send("segunda")

    assert _prompt(harness, 1) == "segunda"


def test_system_prompt_explains_the_notice(tmp_path):
    from app.services.chat_service import build_system_prompt

    assert "[Aviso da KIRA" in build_system_prompt("", "# idx")
