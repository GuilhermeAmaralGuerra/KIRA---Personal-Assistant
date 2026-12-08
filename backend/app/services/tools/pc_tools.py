"""Ferramentas de sistema: status do PC, volume, brilho, Wi-Fi/Bluetooth, configurações e energia."""

from typing import Any

from app.services.tools.base import CONFIRM, DANGER, FREE, Tool, ToolContext, ToolResult, int_arg, schema, text_arg
from app.utils import system_control as sc
from app.utils.format_bytes import human_bytes


def _status(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    data = ctx.system.snapshot(include_processes=False)
    from app.services.system_service import top_processes

    processes = top_processes(8)
    lines = [
        f"CPU: {data['cpu']['percent']:.0f}% ({data['cpu']['cores']} núcleos)",
        f"Memória: {data['memory']['percent']:.0f}% ({human_bytes(data['memory']['used'])} de {human_bytes(data['memory']['total'])})",
        f"Disco do sistema: {data['disk']['percent']:.0f}% usado ({human_bytes(data['disk']['total'] - data['disk']['used'])} livres)",
    ]
    if data["battery"]:
        lines.append(f"Bateria: {data['battery']['percent']}% ({'na tomada' if data['battery']['plugged'] else 'na bateria'})")
    lines.append(f"Ligado há {data['uptime_seconds'] // 3600}h{(data['uptime_seconds'] % 3600) // 60:02d}")
    lines.append("Processos que mais usam memória: " + ", ".join(f"{p['name']} ({human_bytes(p['memory'])})" for p in processes))
    return ToolResult(text="\n".join(lines), summary=f"CPU {data['cpu']['percent']:.0f}% · RAM {data['memory']['percent']:.0f}%")


def _volume(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    action = text_arg(args, "acao")
    current = sc.get_volume()
    if action == "consultar":
        return ToolResult(text=f"Volume em {current['nivel']}%{' (mudo)' if current['mudo'] else ''}.", summary=f"{current['nivel']}%")
    if action == "mudo":
        sc.set_mute(True)
        return ToolResult(text="Som no mudo.", summary="Mudo")
    if action == "desmutar":
        sc.set_mute(False)
        return ToolResult(text="Som ligado de novo.", summary="Som ligado")
    if action == "definir":
        level = int_arg(args, "nivel", 50, 0, 100)
    elif action in ("aumentar", "diminuir"):
        step = int_arg(args, "nivel", 10, 1, 100)
        level = max(0, min(100, current["nivel"] + (step if action == "aumentar" else -step)))
    else:
        raise ValueError("Ação de volume desconhecida.")
    sc.set_volume(level)
    if current["mudo"] and level > 0:
        sc.set_mute(False)
    return ToolResult(text=f"Volume ajustado para {level}%.", summary=f"{level}%")


def _brightness(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    level = int_arg(args, "nivel", 70, 0, 100)
    sc.set_brightness(level)
    return ToolResult(text=f"Brilho em {level}%.", summary=f"{level}%")


def _radio(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    kind = text_arg(args, "tipo")
    if kind not in ("wifi", "bluetooth"):
        raise ValueError("Use tipo 'wifi' ou 'bluetooth'.")
    on = bool(args.get("ligar"))
    sc.set_radio(kind, on)
    name = "Wi-Fi" if kind == "wifi" else "Bluetooth"
    return ToolResult(text=f"{name} {'ligado' if on else 'desligado'}.", summary=f"{name} {'ligado' if on else 'desligado'}")


def _radio_risk(args: dict[str, Any]) -> str:
    # Desligar o Wi-Fi corta a internet (e a própria conversa com o Claude).
    return CONFIRM if args.get("tipo") == "wifi" and not args.get("ligar") else FREE


def _settings_page(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    page = text_arg(args, "pagina")
    sc.open_settings_page(page)
    return ToolResult(text=f"Abri as configurações do Windows: {page}.", summary=page)


def _power(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    action = text_arg(args, "acao")
    minutes = int_arg(args, "minutos", 1, 0, 600)
    if action == "bloquear":
        sc.lock_pc()
        return ToolResult(text="PC bloqueado.", summary="Bloqueado")
    if action == "suspender":
        sc.sleep_pc()
        return ToolResult(text="Suspendendo o PC.", summary="Suspenso")
    if action in ("desligar", "reiniciar"):
        sc.schedule_shutdown(restart=action == "reiniciar", minutes=max(1, minutes))
        return ToolResult(
            text=f"O PC vai {action} em {max(1, minutes)} min. Dá para cancelar com energia(acao='cancelar').",
            summary=f"{action.capitalize()} em {max(1, minutes)} min",
        )
    if action == "cancelar":
        cancelled = sc.cancel_shutdown()
        return ToolResult(text="Desligamento cancelado." if cancelled else "Não havia desligamento agendado.", summary="Cancelado")
    raise ValueError("Ação de energia desconhecida.")


def _power_risk(args: dict[str, Any]) -> str:
    return DANGER if args.get("acao") in ("desligar", "reiniciar", "suspender") else FREE


def _power_label(args: dict[str, Any]) -> str:
    return {
        "bloquear": "Bloqueando o PC", "suspender": "Suspender o PC", "desligar": "Desligar o PC",
        "reiniciar": "Reiniciar o PC", "cancelar": "Cancelando o desligamento",
    }.get(str(args.get("acao")), "Energia")


TOOLS = [
    Tool(
        "sistema_status", "Status do PC",
        "Mostra uso de CPU, memória, disco, bateria, tempo ligado e os processos que mais usam memória. "
        "Use para 'por que o PC está lento?' e perguntas sobre desempenho.",
        schema(), _status, label="Verificando o desempenho do PC",
    ),
    Tool(
        "volume", "Volume",
        "Consulta ou muda o volume do Windows. acao: consultar | definir (nivel 0-100) | aumentar | diminuir (nivel = passo) | mudo | desmutar.",
        schema({"acao": {"type": "string", "enum": ["consultar", "definir", "aumentar", "diminuir", "mudo", "desmutar"]},
                "nivel": {"type": "integer", "minimum": 0, "maximum": 100}}, ["acao"]),
        _volume, label=lambda a: "Ajustando o volume" if a.get("acao") != "consultar" else "Consultando o volume",
    ),
    Tool(
        "brilho", "Brilho da tela", "Muda o brilho da tela do notebook (0-100). Não funciona em monitores externos.",
        schema({"nivel": {"type": "integer", "minimum": 0, "maximum": 100}}, ["nivel"]), _brightness,
        label=lambda a: f"Brilho em {a.get('nivel')}%",
    ),
    Tool(
        "radio", "Wi-Fi / Bluetooth",
        "Liga ou desliga o Wi-Fi ou o Bluetooth. Atenção: desligar o Wi-Fi corta a internet, inclusive a sua.",
        schema({"tipo": {"type": "string", "enum": ["wifi", "bluetooth"]}, "ligar": {"type": "boolean"}}, ["tipo", "ligar"]),
        _radio, risk=_radio_risk,
        label=lambda a: f"{'Ligando' if a.get('ligar') else 'Desligando'} o {'Wi-Fi' if a.get('tipo') == 'wifi' else 'Bluetooth'}",
        confirm=lambda a: "Desligar o Wi-Fi? A internet (e a própria KIRA) vai parar de funcionar até ligar de novo.",
    ),
    Tool(
        "abrir_configuracao", "Configurações do Windows",
        "Abre uma página das Configurações do Windows (ex.: notificacoes para o 'não perturbe', som, tela, energia).",
        schema({"pagina": {"type": "string", "enum": sorted(sc.SETTINGS_PAGES)}}, ["pagina"]), _settings_page,
        label=lambda a: f"Abrindo configurações: {a.get('pagina')}",
    ),
    Tool(
        "energia", "Energia",
        "bloquear (tela de bloqueio), suspender, desligar ou reiniciar (agendado em 'minutos', mínimo 1, dá para "
        "cancelar) e cancelar (um desligamento agendado). Sempre confirme com o usuário antes de desligar.",
        schema({"acao": {"type": "string", "enum": ["bloquear", "suspender", "desligar", "reiniciar", "cancelar"]},
                "minutos": {"type": "integer", "minimum": 1, "maximum": 600}}, ["acao"]),
        _power, risk=_power_risk, label=_power_label,
        confirm=lambda a: f"{_power_label(a)}{' em ' + str(a.get('minutos') or 1) + ' min' if a.get('acao') in ('desligar', 'reiniciar') else ''}? "
        "Salve o que estiver aberto antes.",
    ),
]
