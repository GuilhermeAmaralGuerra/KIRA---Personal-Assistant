import pytest

from app.services.quick_commands import parse


@pytest.mark.parametrize(
    ("text", "tool", "arguments"),
    [
        ("pausar", "musica_controlar", {"acao": "tocar_pausar"}),
        ("Próxima", "musica_controlar", {"acao": "proxima"}),
        ("volume 30", "volume", {"acao": "definir", "nivel": 30}),
        ("volume em 150%", "volume", {"acao": "definir", "nivel": 100}),
        ("mudo", "volume", {"acao": "mudo"}),
        ("abrir spotify", "programa_abrir", {"nome": "spotify"}),
        ("abre o Google Chrome", "programa_abrir", {"nome": "Google Chrome"}),
        ("abrir pichau.com.br", "abrir_site", {"url": "https://pichau.com.br"}),
        ("tocar Ciclo de Karma Anirap", "musica_tocar", {"busca": "Ciclo de Karma Anirap"}),
        ("timer 10 min café", "lembrete_criar", {"texto": "café", "em_minutos": 10, "timer": True}),
        ("timer 5", "lembrete_criar", {"texto": "Timer", "em_minutos": 5, "timer": True}),
        ("nota: comprar pão", "nota_criar", {"texto": "comprar pão"}),
        ("bloquear o pc", "energia", {"acao": "bloquear"}),
        ("status", "sistema_status", {}),
    ],
)
def test_parses_common_commands(text, tool, arguments):
    command = parse(text)
    assert command is not None
    assert (command.tool, command.arguments) == (tool, arguments)


def test_search_shortcuts_build_urls():
    assert parse("youtube lofi hip hop").arguments["url"] == "https://www.youtube.com/results?search_query=lofi+hip+hop"
    assert parse("google preço rtx 5070").arguments["url"].startswith("https://www.google.com/search?q=pre%C3%A7o")


@pytest.mark.parametrize("text", ["", "qual a capital da França?", "desligar o pc", "apagar meus arquivos", "x" * 300])
def test_everything_else_goes_to_the_chat(text):
    assert parse(text) is None
