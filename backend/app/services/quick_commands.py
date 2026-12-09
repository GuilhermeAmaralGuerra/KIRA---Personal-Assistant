"""Comandos rápidos: frases simples executadas direto, sem passar pelo Claude.

Mais rápido e não gasta o limite do plano. Ex.: "pausar", "próxima", "volume 30", "abrir spotify",
"tocar ciclo de karma", "timer 10 min café", "nota: comprar pão", "youtube lofi".
Ações perigosas (desligar, apagar...) nunca entram aqui: essas só pelo chat, com confirmação.
"""

import re
import urllib.parse
from dataclasses import dataclass
from typing import Any

from app.utils.windows_apps import normalize


@dataclass(frozen=True)
class QuickCommand:
    tool: str
    arguments: dict[str, Any]
    description: str


_DOMAIN = re.compile(r"^(https?://)?[\w-]+(\.[\w-]+)+(/\S*)?$")


def parse(text: str) -> QuickCommand | None:
    raw = (text or "").strip()
    if not raw or len(raw) > 200:
        return None
    cleaned = normalize(raw).rstrip(".!?")
    original_tail = lambda pattern: re.sub(pattern, "", raw, count=1, flags=re.IGNORECASE).strip(" :.-")  # noqa: E731

    if cleaned in ("pausar", "pausa", "pause", "play", "continuar", "tocar", "retomar", "despausar"):
        return QuickCommand("musica_controlar", {"acao": "tocar_pausar"}, "Tocar/pausar a música")
    if cleaned in ("proxima", "proxima musica", "pular", "pula", "next", "avancar"):
        return QuickCommand("musica_controlar", {"acao": "proxima"}, "Próxima música")
    if cleaned in ("anterior", "musica anterior", "voltar musica", "previous"):
        return QuickCommand("musica_controlar", {"acao": "anterior"}, "Música anterior")
    if cleaned in ("mudo", "mutar", "silencio", "sem som"):
        return QuickCommand("volume", {"acao": "mudo"}, "Colocar no mudo")
    if cleaned in ("desmutar", "tirar do mudo", "som"):
        return QuickCommand("volume", {"acao": "desmutar"}, "Tirar do mudo")
    if match := re.fullmatch(r"volume (?:em |para |no )?(\d{1,3})%?", cleaned):
        level = min(100, int(match.group(1)))
        return QuickCommand("volume", {"acao": "definir", "nivel": level}, f"Volume em {level}%")
    if cleaned in ("aumentar volume", "aumenta o volume", "aumentar o volume", "volume +", "mais alto"):
        return QuickCommand("volume", {"acao": "aumentar", "nivel": 10}, "Aumentar o volume")
    if cleaned in ("abaixar volume", "abaixa o volume", "diminuir volume", "diminuir o volume", "volume -", "mais baixo"):
        return QuickCommand("volume", {"acao": "diminuir", "nivel": 10}, "Diminuir o volume")
    if cleaned in ("bloquear", "bloquear pc", "bloquear o pc", "bloquear tela", "bloquear a tela"):
        return QuickCommand("energia", {"acao": "bloquear"}, "Bloquear o PC")
    if re.fullmatch(r"(?:kira,? )?(?:(?:vai|pode|hora de|modo) )?(?:dormir|durma|mimir)|(?:kira,? )?a mimir", cleaned):
        return QuickCommand("kira_dormir", {}, "Colocar a KIRA para dormir")
    if cleaned in ("status", "desempenho", "status do pc", "como esta o pc"):
        return QuickCommand("sistema_status", {}, "Ver o desempenho do PC")
    if cleaned in ("lembretes", "meus lembretes"):
        return QuickCommand("lembretes_listar", {}, "Ver os lembretes")
    if cleaned in ("janelas", "janelas abertas"):
        return QuickCommand("janelas_listar", {}, "Ver as janelas abertas")

    if match := re.fullmatch(r"(?:timer|temporizador|alarme)(?: de| em)? (\d{1,4}) ?(?:min|mins|minuto|minutos)?(?: (.+))?", cleaned):
        minutes = int(match.group(1))
        label = original_tail(r"^.*?\d+\s*(min(uto)?s?)?") or "Timer"
        return QuickCommand("lembrete_criar", {"texto": label, "em_minutos": minutes, "timer": True}, f"Timer de {minutes} min: {label}")
    if match := re.fullmatch(r"(?:lembrete|lembra|me lembra)(?: de| em| daqui a)? (\d{1,4}) ?(?:min|mins|minuto|minutos)(?: de| para| pra)? (.+)", cleaned):
        minutes = int(match.group(1))
        label = original_tail(r"^.*?\d+\s*min(uto)?s?\s*(de|para|pra)?")
        return QuickCommand("lembrete_criar", {"texto": label, "em_minutos": minutes}, f"Lembrete em {minutes} min: {label}")
    if re.match(r"^(nota|anotar|anota)\s*:?\s+\S", cleaned):
        body = original_tail(r"^(nota|anotar|anota)\s*:?")
        return QuickCommand("nota_criar", {"texto": body}, f"Criar nota: {body[:40]}")

    if match := re.fullmatch(r"(?:youtube|yt) (.+)", cleaned):
        query = original_tail(r"^(youtube|yt)")
        url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)
        return QuickCommand("abrir_site", {"url": url}, f"Buscar no YouTube: {query}")
    if match := re.fullmatch(r"(?:google|pesquisar|pesquisa|buscar) (.+)", cleaned):
        query = original_tail(r"^(google|pesquisar|pesquisa|buscar)")
        url = "https://www.google.com/search?q=" + urllib.parse.quote_plus(query)
        return QuickCommand("abrir_site", {"url": url}, f"Pesquisar no Google: {query}")
    if match := re.fullmatch(r"(?:tocar|toca|ouvir|play) (.+)", cleaned):
        query = original_tail(r"^(tocar|toca|ouvir|play)")
        return QuickCommand("musica_tocar", {"busca": query}, f"Tocar no YouTube Music: {query}")
    if match := re.fullmatch(r"(?:abrir|abre|abra|iniciar|executar) (?:o |a )?(.+)", cleaned):
        target = original_tail(r"^(abrir|abre|abra|iniciar|executar)\s+((o|a)\s+)?")
        if _DOMAIN.match(target.lower()):
            url = target if target.lower().startswith("http") else f"https://{target}"
            return QuickCommand("abrir_site", {"url": url}, f"Abrir {target}")
        return QuickCommand("programa_abrir", {"nome": target}, f"Abrir {target}")
    return None
