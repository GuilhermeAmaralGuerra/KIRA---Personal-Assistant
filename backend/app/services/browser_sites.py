"""Sites com a conta do usuário no navegador da KIRA.

O usuário entra nas contas dele numa janela NORMAL do navegador da KIRA (sem o controle dela).
Quando essa janela fecha, o histórico do perfil diz em quais sites ele navegou ali; nesses, a KIRA
pede permissão antes de usar a conta dele (só agora ou "sempre neste site").

Só contam as visitas feitas de verdade: o Edge importa sozinho o histórico de outros navegadores
na primeira abertura, e essas visitas importadas (ou sincronizadas) ficam de fora.
"""

import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

# Segundo nível comum nos domínios de país (mercadolivre.com.br, bbc.co.uk).
_SECOND_LEVEL = {"com", "net", "org", "gov", "edu", "co", "ac", "art", "blog", "app", "nom", "wiki", "inf", "eco", "tv", "ind"}
# Endereço com esquema que não é web (about:blank, edge://, mailto:), sem confundir com "site.com:8080".
_OTHER_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:(?!\d)", re.IGNORECASE)
_CHROME_EPOCH_OFFSET = 11_644_473_600  # segundos entre 01/01/1601 (relógio do Chrome) e 01/01/1970

_VISITS_QUERY = """
SELECT urls.url FROM visits JOIN urls ON urls.id = visits.url
LEFT JOIN visit_source ON visit_source.id = visits.id
WHERE visits.visit_time >= ? AND visit_source.id IS NULL
"""


def site_of(url: str) -> str:
    """O site de um endereço, como o usuário entende: music.youtube.com → youtube.com. "" se não for web."""
    text = (url or "").strip()
    if "://" not in text and _OTHER_SCHEME.match(text):
        return ""
    try:
        parts = urlsplit(text if "://" in text else "https://" + text)
        host = (parts.hostname or "").lower().rstrip(".")
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not host:
        return ""
    if host == "localhost" or ":" in host or host.replace(".", "").isdigit():  # localhost e IPs
        return host
    labels = host.split(".")
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in _SECOND_LEVEL:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def chrome_time(seconds: float | None = None) -> int:
    """Hora no formato do histórico do Chrome/Edge (microssegundos desde 1601)."""
    return int(((time.time() if seconds is None else seconds) + _CHROME_EPOCH_OFFSET) * 1_000_000)


def visited_sites(profile_dir: Path, since: int) -> set[str]:
    """Sites navegados no perfil desde `since` (hora do Chrome), sem contar visitas importadas ou sincronizadas."""
    history = profile_dir / "Default" / "History"
    if not history.exists():
        return set()
    uri = history.resolve().as_uri()
    for options in ("mode=ro", "mode=ro&immutable=1"):  # immutable: se o arquivo ainda estiver preso
        try:
            with closing(sqlite3.connect(f"{uri}?{options}", uri=True, timeout=2)) as db:
                tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
                if not {"urls", "visits"} <= tables:
                    return set()
                if "visit_source" in tables:
                    rows = db.execute(_VISITS_QUERY, (since,)).fetchall()
                else:
                    rows = db.execute(
                        "SELECT urls.url FROM visits JOIN urls ON urls.id = visits.url WHERE visits.visit_time >= ?", (since,)
                    ).fetchall()
            return {site for (url,) in rows if (site := site_of(url))}
        except sqlite3.Error:
            continue
    return set()
