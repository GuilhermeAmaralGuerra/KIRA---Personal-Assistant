"""Ferramentas de música: o que está tocando, controlar, tocar no YouTube Music/YouTube/Spotify e arquivos locais."""

import os
import re
import urllib.parse
import urllib.request
import webbrowser
from typing import Any

from app.services.tools.base import Tool, ToolContext, ToolResult, schema, text_arg
from app.utils import system_control as sc
from app.utils.windows_apps import normalize

_VIDEO_ID = re.compile(r'"videoId":"([\w-]{11})"')
SEARCH_TIMEOUT = 10
COMMANDS = {"tocar_pausar": "play_pause", "proxima": "next", "anterior": "previous"}


def find_youtube_video(query: str, fetch=None) -> str | None:  # noqa: ANN001 - fetch substituível nos testes
    """Primeiro vídeo da busca do YouTube (a página de resultados traz os ids no HTML)."""
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)
    if fetch is None:
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "pt-BR,pt;q=0.9"})
        with urllib.request.urlopen(request, timeout=SEARCH_TIMEOUT) as response:  # noqa: S310 - https fixo
            html = response.read(2_000_000).decode("utf-8", errors="replace")
    else:
        html = fetch(url)
    match = _VIDEO_ID.search(html)
    return match.group(1) if match else None


def _status(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    media = ctx.now_playing.current()
    if not media:
        return ToolResult(text="Nada tocando no PC agora.", summary="Nada tocando")
    state = {"playing": "tocando", "paused": "pausado"}.get(media["status"], media["status"])
    return ToolResult(
        text=f"{media['title']} — {media['artist']} ({media['source']}, {state}).",
        summary=f"{media['title']} · {media['source']}",
    )


def _control(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    action = text_arg(args, "acao")
    command = COMMANDS.get(action)
    if not command:
        raise ValueError("Use tocar_pausar, proxima ou anterior.")
    media = ctx.now_playing.current() if ctx.now_playing.available else None
    if media:
        ctx.now_playing.control(command)
    else:
        sc.press_media_key(command)  # sem sessão conhecida: tecla de mídia do teclado
    return ToolResult(text=f"Pronto ({action.replace('_', '/')}).", summary=action.replace("_", "/"))


def _play(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    query = text_arg(args, "busca", limit=150)
    service = text_arg(args, "servico", required=False) or "youtube_music"
    if service == "spotify":
        try:
            os.startfile("spotify:search:" + urllib.parse.quote(query))  # type: ignore[attr-defined]
            opened = "app do Spotify"
        except OSError:
            webbrowser.open("https://open.spotify.com/search/" + urllib.parse.quote(query))
            opened = "Spotify no navegador"
        return ToolResult(
            text=f"Abri a busca '{query}' no {opened}. O Spotify não deixa iniciar a música sozinho: peça para o usuário dar play "
            "(depois você pode controlar com musica_controlar).",
            summary=f"Spotify: {query}",
        )
    video = find_youtube_video(query)
    base = "https://music.youtube.com" if service == "youtube_music" else "https://www.youtube.com"
    if not video:
        url = f"{base}/search?q={urllib.parse.quote_plus(query)}" if service == "youtube_music" else (
            "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query))
        webbrowser.open(url)
        return ToolResult(text=f"Não achei o vídeo exato; abri a busca por '{query}'.", summary="Busca aberta", items=[{"label": query, "url": url}])
    url = f"{base}/watch?v={video}"
    webbrowser.open(url)
    name = "YouTube Music" if service == "youtube_music" else "YouTube"
    return ToolResult(
        text=f"Abri '{query}' no {name} ({url}). Normalmente começa a tocar sozinho; se o navegador bloquear, o usuário só precisa dar play.",
        summary=f"{name}: {query}",
        items=[{"label": query, "url": url}],
    )


def _local(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    query = normalize(text_arg(args, "busca", limit=150))
    library = ctx.music.list_tracks(ctx.settings.get()["music"]["folder"])
    if not library["exists"]:
        raise ValueError("A pasta de músicas não existe. Escolha outra em Configurações.")
    words = query.split()
    matches = [t for t in library["tracks"] if all(w in normalize(f"{t['title']} {t['artist']} {t['album']}") for w in words)]
    if not matches:
        return ToolResult(text=f"Nenhuma música local parecida com '{query}'.", summary="Nada encontrado")
    track = matches[0]
    ctx.emit_ui("music", {"action": "play", "track_id": track["id"]})
    return ToolResult(text=f"Tocando {track['title']} — {track['artist']} (arquivos locais).", summary=track["title"])


TOOLS = [
    Tool("musica_status", "O que está tocando", "Diz o que está tocando no PC (Spotify, YouTube Music, etc.).",
         schema(), _status, label="Vendo o que está tocando"),
    Tool("musica_controlar", "Controlar música", "Tocar/pausar, próxima ou anterior no player que estiver tocando.",
         schema({"acao": {"type": "string", "enum": list(COMMANDS)}}, ["acao"]), _control,
         label=lambda a: {"tocar_pausar": "Tocar/pausar", "proxima": "Próxima música", "anterior": "Música anterior"}.get(str(a.get("acao")), "Música")),
    Tool("musica_tocar", "Tocar música",
         "Toca uma música/artista/playlist no YouTube Music (padrão), YouTube ou Spotify, abrindo no navegador/app PADRÃO do "
         "usuário (você não vê nem clica nessa página). Para playlists e curtidas da conta dele, use o navegador da KIRA "
         "(navegador_abrir) e clique em tocar.",
         schema({"busca": {"type": "string", "description": "Ex.: 'Ciclo de Karma Anirap'"},
                 "servico": {"type": "string", "enum": ["youtube_music", "youtube", "spotify"]}}, ["busca"]),
         _play, label=lambda a: f"Tocando {a.get('busca')}"),
    Tool("musica_local", "Tocar arquivo local", "Toca uma música da pasta de músicas do usuário (player da própria KIRA).",
         schema({"busca": {"type": "string"}}, ["busca"]), _local, label=lambda a: f"Tocando {a.get('busca')} (local)"),
]
