"""Memória da KIRA: uma pasta com arquivos .md (conhecimento) e .json (dados estruturados).

A pasta é o diretório de trabalho do Claude durante as conversas: ele lê e atualiza os
arquivos com as próprias ferramentas de arquivo, confinadas a esta pasta. O índice
(MEMORIA.md) vai junto em toda conversa; os demais arquivos são lidos quando necessário.

O usuário também vê, edita e apaga tudo pelo menu "Memória".
"""

import json
import re
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

INDEX_FILE = "MEMORIA.md"

# Rotinas: o usuário pede "bom dia" / "modo foco" e a KIRA executa os passos com as ferramentas.
NIGHT_SUMMARY_ROUTINE = {
    "nome": "Resumo da noite",
    "gatilhos": ["resumo do dia", "resumo da noite"],
    "agenda": {"hora": "22:00", "dias": [1, 2, 3, 4, 5, 6, 7], "ativa": True},
    "passos": [
        "Resumir em poucas linhas o que aconteceu hoje (use o 'Contexto de hoje' que vem na mensagem e o que você sabe desta conversa)",
        "Listar os lembretes de amanhã (lembretes_listar)",
        "Escrever 1 a 3 linhas no diario/AAAA-MM-DD.md de hoje com o que foi relevante (crie o arquivo se não existir)",
    ],
}

# Faxina semanal da memória (domingo à noite): a memória não incha nem fica desatualizada.
ORGANIZE_ROUTINE = {
    "nome": "Organizar memória",
    "gatilhos": ["organizar memória", "organiza sua memória", "arrumar memória"],
    "agenda": {"hora": "20:00", "dias": [7], "ativa": True},
    "passos": [
        "Ler o MEMORIA.md e listar os arquivos da memória (Glob)",
        "Juntar informações duplicadas ou espalhadas no arquivo certo (ex.: a mesma pessoa em dois lugares)",
        "Corrigir ou apagar o que ficou desatualizado (datas que já passaram, planos cancelados), sem apagar o que ainda pode ser útil",
        "Resumir diários com mais de 60 dias num arquivo por mês (diario/resumo-AAAA-MM.md) e apagar os diários diários já resumidos",
        "Deixar o MEMORIA.md curto: uma linha por arquivo, fatos rápidos só os essenciais, todos os arquivos citados",
        "Responder com 2 a 4 linhas dizendo o que foi organizado",
    ],
}

ROUTINES_TEMPLATE = {
    "_formato": (
        "Lista de rotinas: {nome, gatilhos[] (frases que ativam), passos[] (em português, a KIRA executa com as ferramentas), "
        "agenda (opcional: {hora: 'HH:MM', dias: [1..7] (1=segunda, 7=domingo), ativa: true} para rodar sozinha no horário)}"
    ),
    "rotinas": [
        {
            "nome": "Bom dia",
            "gatilhos": ["bom dia", "começar o dia"],
            "passos": [
                "Dizer bom dia e a data de hoje",
                "Pesquisar a previsão do tempo da cidade do usuário (se souber; senão, perguntar e guardar no perfil)",
                "Listar os lembretes de hoje",
                "Perguntar se quer ouvir alguma música",
            ],
        },
        {
            "nome": "Modo foco",
            "gatilhos": ["modo foco", "hora de focar"],
            "passos": [
                "Abrir as configurações de notificações para o usuário ativar o 'não perturbe'",
                "Criar um timer de 50 minutos chamado 'Pausa para descansar'",
                "Tocar uma música calma para concentração no YouTube Music",
            ],
        },
        NIGHT_SUMMARY_ROUTINE,
        ORGANIZE_ROUTINE,
    ],
}

HEARTBEAT_FILE = "dados/heartbeat.md"
HEARTBEAT_TEMPLATE = """# Checklist do heartbeat

Quando a verificação periódica está ligada (Configurações → Rotinas e agendamentos), a KIRA lê esta
lista de tempos em tempos e só avisa se algo precisar da sua atenção agora. Edite à vontade.

- Algum lembrete importante nas próximas 2 horas?
- Algo que eu pedi para acompanhar hoje (veja o diário de hoje) e que ainda não foi feito?
"""
ALLOWED_SUFFIXES = (".md", ".json")
MAX_FILE_BYTES = 64 * 1024
MAX_FILES_LISTED = 500
INDEX_PROMPT_LIMIT = 6000
PREVIEW_LENGTH = 140
MAX_ROUTINES = 30
MAX_ROUTINE_NAME = 60
MAX_TRIGGERS = 10
MAX_STEPS = 30
MAX_STEP_LENGTH = 300
_CLOCK_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
# Busca na memória.
MIN_SEARCH_LENGTH = 2
MAX_SEARCH_TERMS = 8
MAX_SEARCH_RESULTS = 50
MAX_SNIPPETS = 3
SNIPPET_LENGTH = 140

TEMPLATES: dict[str, str] = {
    INDEX_FILE: """# Memória da KIRA

Índice do que a KIRA sabe sobre você. Este arquivo vai junto em toda conversa: mantenha-o curto
(uma linha por arquivo ou fato importante). Os detalhes ficam nos outros arquivos.

## Arquivos
- [perfil.md](perfil.md) — quem é o usuário: nome, trabalho, como gosta de ser chamado
- [preferencias.md](preferencias.md) — gostos e jeito de trabalhar (músicas, apps, estilo de resposta)
- [pessoas.md](pessoas.md) — pessoas importantes e quem são
- [dados/rotinas.json](dados/rotinas.json) — rotinas ("bom dia", "modo foco"...) que a KIRA executa
- projetos/ — um arquivo por assunto recorrente
- diario/ — um resumo por dia de conversa (AAAA-MM-DD.md)

## Fatos rápidos
(nada ainda)
""",
    "perfil.md": "# Perfil\n\n(nada ainda)\n",
    "preferencias.md": "# Preferências\n\n(nada ainda)\n",
    "pessoas.md": "# Pessoas\n\n(nada ainda)\n",
    "dados/rotinas.json": json.dumps(ROUTINES_TEMPLATE, ensure_ascii=False, indent=2) + "\n",
    HEARTBEAT_FILE: HEARTBEAT_TEMPLATE,
}

# Arquivos-modelo antigos: se continuarem exatamente iguais ao modelo, são atualizados.
LEGACY_TEMPLATES = {
    "dados/rotinas.json": json.dumps(
        {"_formato": "Lista de rotinas: {nome, quando, passos[], observacoes}", "rotinas": []}, ensure_ascii=False, indent=2
    ) + "\n",
    "dados/lembretes.json": json.dumps(
        {
            "_formato": "Lista de lembretes: {texto, quando (AAAA-MM-DD ou AAAA-MM-DDTHH:MM, opcional), feito, criado_em}",
            "lembretes": [],
        },
        ensure_ascii=False,
        indent=2,
    ) + "\n",
}
LEGACY_INDEX_LINE = "- [dados/lembretes.json](dados/lembretes.json) — coisas que o usuário pediu para lembrar (estruturado)\n"
FOLDERS = ("projetos", "diario", "dados")


class MemoryService:
    def __init__(self, root: Path) -> None:
        # Caminho completo: no Windows, nomes curtos (ex.: TEKNIS~1) quebram comparações e o
        # Claude Code bloqueia o acesso a pastas escritas nesse formato.
        self._root = root.resolve()

    @property
    def root(self) -> Path:
        return self._root

    def ensure_initialized(self) -> None:
        """Cria a pasta e os modelos que faltarem (nunca sobrescreve o que existe)."""
        self._root.mkdir(parents=True, exist_ok=True)
        for folder in FOLDERS:
            (self._root / folder).mkdir(exist_ok=True)
        self._upgrade_legacy_templates()
        for relative, content in TEMPLATES.items():
            path = self._root / relative
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")

    def routines(self) -> list[dict[str, Any]]:
        """Rotinas de dados/rotinas.json (atalhos da tela inicial e horários): nome, nº de passos e agenda."""
        items = (self._read_routines() or {}).get("rotinas")
        return [
            {"nome": str(r["nome"])[:60], "passos": len(r.get("passos") or []), "agenda": normalize_agenda(r.get("agenda"))}
            for r in (items if isinstance(items, list) else [])
            if isinstance(r, dict) and isinstance(r.get("nome"), str) and r["nome"].strip()
        ][:MAX_ROUTINES]

    def set_routine_schedule(self, name: str, agenda: dict[str, Any] | None) -> list[dict[str, Any]]:
        """Liga, muda ou tira o horário de uma rotina (o resto do arquivo fica como está)."""
        data = self._read_routines()
        if data is None:
            raise ValueError("O arquivo dados/rotinas.json está com erro. Corrija no menu Memória.")
        routine = next(
            (r for r in data.get("rotinas") or [] if isinstance(r, dict) and str(r.get("nome", "")).strip() == (name or "").strip()),
            None,
        )
        if routine is None:
            raise ValueError("Rotina não encontrada.")
        if agenda is None:
            routine.pop("agenda", None)
        else:
            clean = normalize_agenda(agenda)
            if clean is None:
                raise ValueError("Horário inválido: use HH:MM e pelo menos um dia da semana.")
            routine["agenda"] = clean
        self._write_routines(data)
        return self.routines()

    def routines_full(self) -> list[dict[str, Any]]:
        """Rotinas completas (nome, gatilhos, passos, agenda), para o menu Rotinas."""
        items = (self._read_routines() or {}).get("rotinas")
        result = []
        for routine in items if isinstance(items, list) else []:
            if not isinstance(routine, dict) or not isinstance(routine.get("nome"), str) or not routine["nome"].strip():
                continue
            result.append({
                "nome": routine["nome"].strip()[:MAX_ROUTINE_NAME],
                "gatilhos": [str(g) for g in routine.get("gatilhos") or [] if isinstance(g, str)][:MAX_TRIGGERS],
                "passos": [str(p) for p in routine.get("passos") or [] if isinstance(p, str)][:MAX_STEPS],
                "agenda": normalize_agenda(routine.get("agenda")),
            })
        return result[:MAX_ROUTINES]

    def save_routine(self, original: str | None, routine: dict[str, Any]) -> list[dict[str, Any]]:
        """Cria (original vazio) ou altera uma rotina. Campos que a tela não conhece (ex.: observações) ficam."""
        data = self._read_routines()
        if data is None:
            raise ValueError("O arquivo dados/rotinas.json está com erro. Corrija no menu Memória.")
        clean = validate_routine(routine)
        items = data.setdefault("rotinas", [])
        if not isinstance(items, list):
            raise ValueError("O arquivo dados/rotinas.json está com erro. Corrija no menu Memória.")
        original = (original or "").strip()
        current = next((r for r in items if isinstance(r, dict) and str(r.get("nome", "")).strip() == original), None) if original else None
        if original and current is None:
            raise ValueError("Rotina não encontrada (foi apagada ou renomeada?).")
        clash = next((r for r in items if isinstance(r, dict) and str(r.get("nome", "")).strip().lower() == clean["nome"].lower()), None)
        if clash is not None and clash is not current:
            raise ValueError(f"Já existe uma rotina chamada \"{clean['nome']}\".")
        if current is None:
            if len(items) >= MAX_ROUTINES:
                raise ValueError(f"No máximo {MAX_ROUTINES} rotinas.")
            items.append({})
            current = items[-1]
        current.update(nome=clean["nome"], gatilhos=clean["gatilhos"], passos=clean["passos"])
        if clean["agenda"] is None:
            current.pop("agenda", None)
        else:
            current["agenda"] = clean["agenda"]
        self._write_routines(data)
        return self.routines_full()

    def delete_routine(self, name: str) -> list[dict[str, Any]]:
        data = self._read_routines()
        if data is None or not isinstance(data.get("rotinas"), list):
            raise ValueError("O arquivo dados/rotinas.json está com erro. Corrija no menu Memória.")
        before = len(data["rotinas"])
        data["rotinas"] = [r for r in data["rotinas"] if not (isinstance(r, dict) and str(r.get("nome", "")).strip() == (name or "").strip())]
        if len(data["rotinas"]) == before:
            raise ValueError("Rotina não encontrada.")
        self._write_routines(data)
        return self.routines_full()

    def add_routine_if_missing(self, routine: dict[str, Any]) -> bool:
        """Acrescenta uma rotina padrão nova (ex.: Resumo da noite) para quem já tinha o arquivo."""
        data = self._read_routines()
        if data is None:
            return False
        items = data.setdefault("rotinas", [])
        if not isinstance(items, list) or any(isinstance(r, dict) and r.get("nome") == routine["nome"] for r in items):
            return False
        items.append(json.loads(json.dumps(routine)))
        self._write_routines(data)
        return True

    def _read_routines(self) -> dict[str, Any] | None:
        self.ensure_initialized()
        try:
            data = json.loads((self._root / "dados" / "rotinas.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def _write_routines(self, data: dict[str, Any]) -> None:
        path = self._root / "dados" / "rotinas.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def _upgrade_legacy_templates(self) -> None:
        """Atualiza modelos antigos que o usuário/KIRA nunca alteraram (sem tocar no que mudou)."""
        for relative, old in LEGACY_TEMPLATES.items():
            path = self._root / relative
            try:
                if path.is_file() and path.read_text(encoding="utf-8") == old:
                    path.unlink()  # rotinas.json volta pelo modelo novo; lembretes.json saiu (há o menu Lembretes)
            except OSError:
                continue
        index = self._root / INDEX_FILE
        try:
            text = index.read_text(encoding="utf-8") if index.is_file() else ""
            if LEGACY_INDEX_LINE in text:
                index.write_text(text.replace(LEGACY_INDEX_LINE, ""), encoding="utf-8")
        except OSError:
            pass

    # ---- leitura -----------------------------------------------------------------------

    def summary(self) -> dict[str, Any]:
        self.ensure_initialized()
        files = []
        for path in sorted(self._root.rglob("*")):
            if len(files) >= MAX_FILES_LISTED:
                break
            if not path.is_file() or path.suffix.lower() not in ALLOWED_SUFFIXES:
                continue
            files.append(self._describe(path))
        # Índice primeiro; depois por pasta/nome.
        files.sort(key=lambda f: (f["path"] != INDEX_FILE, f["path"].count("/"), f["path"].lower()))
        return {
            "root": str(self._root),
            "files": files,
            "total_size": sum(f["size"] for f in files),
            "updated_at": max((f["modified"] for f in files), default=None),
        }

    def search(self, query: str) -> dict[str, Any]:
        """Busca em todos os arquivos (sem diferenciar acentos nem maiúsculas), com trechos destacados.

        Cada palavra da busca precisa aparecer no arquivo (no texto ou no nome). Os destaques vão
        como posições [início, fim) dentro de cada trecho: a tela marca sem montar HTML.
        """
        terms = [fold(term) for term in (query or "").split() if fold(term)][:MAX_SEARCH_TERMS]
        if not terms or sum(len(term) for term in terms) < MIN_SEARCH_LENGTH:
            return {"query": query or "", "results": [], "truncated": False}
        self.ensure_initialized()
        results: list[dict[str, Any]] = []
        truncated = False
        for path in sorted(self._root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in ALLOWED_SUFFIXES:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            relative = path.relative_to(self._root).as_posix()
            folded_name = fold(relative)
            lines = text.splitlines()
            folded_lines = [_fold_with_map(line) for line in lines]
            if not all(term in folded_name or any(term in folded for folded, _ in folded_lines) for term in terms):
                continue
            hits = []
            for number, (line, (folded, index_map)) in enumerate(zip(lines, folded_lines), start=1):
                spans = _find_spans(folded, index_map, terms)
                if spans:
                    hits.append((len({fold(line[s:e]) for s, e in spans}), number, line, spans))
            # Linhas com mais palavras da busca primeiro; depois na ordem do arquivo.
            hits.sort(key=lambda hit: (-hit[0], hit[1]))
            snippets = [_snippet(line, number, spans) for _, number, line, spans in hits[:MAX_SNIPPETS]]
            snippets.sort(key=lambda snippet: snippet["line"])
            results.append({
                "path": relative,
                "name": path.name,
                "kind": "json" if path.suffix.lower() == ".json" else "md",
                "matches": sum(len(spans) for *_, spans in hits),
                "name_match": any(term in folded_name for term in terms),
                "snippets": snippets,
            })
            if len(results) >= MAX_SEARCH_RESULTS:
                truncated = True
                break
        results.sort(key=lambda r: (r["path"] != INDEX_FILE, -r["matches"], r["path"].lower()))
        return {"query": query, "results": results, "truncated": truncated}

    def snapshot(self) -> dict[str, str]:
        """Impressão digital de cada arquivo (data + tamanho), para saber o que mudou entre mensagens."""
        if not self._root.exists():
            return {}
        state: dict[str, str] = {}
        for path in sorted(self._root.rglob("*")):
            if len(state) >= MAX_FILES_LISTED:
                break
            if path.is_file() and path.suffix.lower() in ALLOWED_SUFFIXES:
                stat = path.stat()
                state[path.relative_to(self._root).as_posix()] = f"{stat.st_mtime_ns}:{stat.st_size}"
        return state

    def read(self, relative: str) -> dict[str, Any]:
        path = self._resolve(relative, must_exist=True)
        return {**self._describe(path), "content": path.read_text(encoding="utf-8", errors="replace")}

    def index_for_prompt(self) -> str:
        """O índice que vai junto em toda conversa (cortado para não gastar o limite do plano)."""
        self.ensure_initialized()
        text = (self._root / INDEX_FILE).read_text(encoding="utf-8", errors="replace").strip()
        if len(text) > INDEX_PROMPT_LIMIT:
            text = text[:INDEX_PROMPT_LIMIT] + "\n\n[... índice cortado: está grande demais, resuma-o ...]"
        return text

    # ---- escrita (pelo usuário, no menu Memória) -------------------------------------------

    def write(self, relative: str, content: str) -> dict[str, Any]:
        path = self._resolve(relative, must_exist=False)
        content = content if isinstance(content, str) else ""
        if len(content.encode("utf-8")) > MAX_FILE_BYTES:
            raise ValueError("O arquivo pode ter no máximo 64 KB.")
        if path.suffix.lower() == ".json":
            try:
                json.loads(content)
            except json.JSONDecodeError as error:
                raise ValueError(f"JSON inválido (linha {error.lineno}, coluna {error.colno}).") from None
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return self.read(relative)

    def create(self, relative: str) -> dict[str, Any]:
        path = self._resolve(relative, must_exist=False)
        if path.exists():
            raise ValueError("Já existe um arquivo com esse nome.")
        title = path.stem.replace("-", " ").replace("_", " ").strip().capitalize() or "Nota"
        initial = "{}\n" if path.suffix.lower() == ".json" else f"# {title}\n\n"
        return self.write(relative, initial)

    def delete(self, relative: str) -> None:
        path = self._resolve(relative, must_exist=True)
        path.unlink()
        if relative.replace("\\", "/") in TEMPLATES:
            self.ensure_initialized()  # arquivos-base voltam vazios

    def clear(self) -> None:
        """Apaga toda a memória e recomeça dos modelos."""
        if self._root.exists():
            shutil.rmtree(self._root)
        self.ensure_initialized()

    # ---- internos ----------------------------------------------------------------------

    def _resolve(self, relative: str, must_exist: bool) -> Path:
        """Caminho seguro dentro da pasta de memória (bloqueia '..', absolutos e outros tipos)."""
        self.ensure_initialized()
        if not isinstance(relative, str) or not relative.strip():
            raise ValueError("Informe o nome do arquivo.")
        cleaned = relative.strip().replace("\\", "/")
        candidate = Path(cleaned)
        if candidate.is_absolute() or candidate.drive or any(part in ("..", "") for part in cleaned.split("/")):
            raise ValueError("Caminho inválido.")
        path = (self._root / candidate).resolve()
        root = self._root.resolve()
        if root not in path.parents:
            raise ValueError("O arquivo precisa ficar dentro da pasta de memória.")
        if path.suffix.lower() not in ALLOWED_SUFFIXES:
            raise ValueError("Use arquivos .md ou .json.")
        if must_exist and not path.is_file():
            raise ValueError("Arquivo não encontrado.")
        return path

    def _describe(self, path: Path) -> dict[str, Any]:
        stat = path.stat()
        relative = path.relative_to(self._root).as_posix()
        kind = "json" if path.suffix.lower() == ".json" else "md"
        info: dict[str, Any] = {
            "path": relative,
            "name": path.name,
            "kind": kind,
            "size": stat.st_size,
            "modified": datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds"),
            "preview": "",
            "valid": True,
        }
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return info
        if kind == "json":
            try:
                json.loads(text)
            except json.JSONDecodeError:
                info["valid"] = False
        info["preview"] = _preview(text)
        return info


def validate_routine(routine: Any) -> dict[str, Any]:
    """Rotina vinda da tela: nome, frases que ativam, passos (ao menos um) e horário opcional."""
    if not isinstance(routine, dict):
        raise ValueError("Rotina inválida.")
    name = str(routine.get("nome") or "").strip()
    if not name:
        raise ValueError("Dê um nome para a rotina.")
    if len(name) > MAX_ROUTINE_NAME:
        raise ValueError(f"O nome pode ter no máximo {MAX_ROUTINE_NAME} caracteres.")

    def texts(key: str, limit: int, size: int) -> list[str]:
        raw = routine.get(key) or []
        if not isinstance(raw, list):
            raise ValueError("Formato inválido.")
        items = [str(item).strip() for item in raw if isinstance(item, str) and str(item).strip()]
        if len(items) > limit:
            raise ValueError(f"No máximo {limit} itens.")
        if any(len(item) > size for item in items):
            raise ValueError(f"Cada item pode ter no máximo {size} caracteres.")
        return list(dict.fromkeys(items))

    steps = texts("passos", MAX_STEPS, MAX_STEP_LENGTH)
    if not steps:
        raise ValueError("A rotina precisa de pelo menos um passo.")
    agenda = routine.get("agenda")
    clean_agenda = normalize_agenda(agenda) if agenda else None
    if agenda and clean_agenda is None:
        raise ValueError("Horário inválido: use HH:MM e pelo menos um dia da semana.")
    return {"nome": name, "gatilhos": texts("gatilhos", MAX_TRIGGERS, 80), "passos": steps, "agenda": clean_agenda}


def normalize_agenda(agenda: Any) -> dict[str, Any] | None:
    """{hora: 'HH:MM', dias: [1..7], ativa: bool} válido, ou None (sem horário / inválido)."""
    if not isinstance(agenda, dict):
        return None
    hour = str(agenda.get("hora") or "").strip()
    if not _CLOCK_TIME.match(hour):
        return None
    raw_days = agenda.get("dias", list(range(1, 8)))
    if not isinstance(raw_days, list):
        return None
    days = sorted({int(d) for d in raw_days if isinstance(d, (int, float)) and not isinstance(d, bool) and 1 <= int(d) <= 7})
    if not days:
        return None
    return {"hora": hour, "dias": days, "ativa": agenda.get("ativa", True) is not False}


def fold(text: str) -> str:
    """Sem acentos e em minúsculas ("Música" → "musica")."""
    return _fold_with_map(text)[0]


def _fold_with_map(text: str) -> tuple[str, list[int]]:
    """Texto "dobrado" + para cada caractere dele, a posição no texto original (para destacar o trecho certo)."""
    folded: list[str] = []
    index_map: list[int] = []
    for position, char in enumerate(text):
        plain = "".join(c for c in unicodedata.normalize("NFKD", char) if not unicodedata.combining(c)).casefold()
        for piece in plain:
            folded.append(piece)
            index_map.append(position)
    return "".join(folded), index_map


def _find_spans(folded: str, index_map: list[int], terms: list[str]) -> list[tuple[int, int]]:
    """Trechos [início, fim) no texto ORIGINAL onde aparece cada palavra (juntando os que se sobrepõem)."""
    spans: list[tuple[int, int]] = []
    for term in terms:
        start = folded.find(term)
        while start != -1:
            spans.append((index_map[start], index_map[start + len(term) - 1] + 1))
            start = folded.find(term, start + len(term))
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _snippet(line: str, number: int, spans: list[tuple[int, int]]) -> dict[str, Any]:
    """Um pedaço da linha em volta do 1º destaque (linhas longas são cortadas com "…")."""
    begin = 0
    if len(line) > SNIPPET_LENGTH:
        begin = max(0, min(spans[0][0] - SNIPPET_LENGTH // 3, len(line) - SNIPPET_LENGTH))
    end = min(len(line), begin + SNIPPET_LENGTH)
    prefix = "…" if begin > 0 else ""
    suffix = "…" if end < len(line) else ""
    offset = len(prefix) - begin
    highlights = [
        [max(start, begin) + offset, min(stop, end) + offset]
        for start, stop in spans
        if stop > begin and start < end
    ]
    return {"line": number, "text": prefix + line[begin:end] + suffix, "highlights": highlights}


def _preview(text: str) -> str:
    lines = [line.strip() for line in text.splitlines()]
    meaningful = [line for line in lines if line and not line.startswith("#") and line not in ("{", "}", "[", "]")]
    joined = " ".join(meaningful)
    return joined[:PREVIEW_LENGTH] + ("…" if len(joined) > PREVIEW_LENGTH else "")
