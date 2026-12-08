"""Ferramentas do navegador da KIRA (Edge/Chrome com perfil próprio)."""

import re
from typing import Any

from app.services.browser_service import format_snapshot
from app.services.tools.base import DANGER, FREE, Tool, ToolContext, ToolResult, int_arg, schema, short, text_arg

# Cliques que podem gastar dinheiro, enviar ou apagar algo pedem confirmação sempre.
_SENSITIVE_CLICK = re.compile(
    r"compr|finaliz|pagar|pagamento|checkout|fechar pedido|confirmar pedido|assinar|contratar|doar|"
    r"excluir|apagar|deletar|remover conta|enviar|publicar|postar|transferir|\bpix\b|buy|purchase|pay\b|place order|"
    r"delete|submit|send|subscribe",
    re.IGNORECASE,
)


def _result(data: dict[str, Any], summary: str) -> ToolResult:
    return ToolResult(text=format_snapshot(data), summary=summary, items=[{"label": short(data.get("title") or data.get("url", ""), 50), "url": data.get("url", "")}])


def _open(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    url = text_arg(args, "url", limit=2000)
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    data = ctx.browser.open(url)
    return _result(data, short(data.get("title") or url, 60))


def _read(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    data = ctx.browser.snapshot()
    return _result(data, short(data.get("title") or "", 60))


def _click(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    data = ctx.browser.click(int_arg(args, "ref", 0, 1, 100000))
    return _result(data, short(data.get("title") or "", 60))


def _type(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    data = ctx.browser.type_text(int_arg(args, "ref", 0, 1, 100000), text_arg(args, "texto", limit=2000), bool(args.get("enviar")))
    return _result(data, "Texto digitado")


def _key(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    data = ctx.browser.press(text_arg(args, "tecla", limit=20))
    return _result(data, f"Tecla {args.get('tecla')}")


def _scroll(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    data = ctx.browser.scroll(text_arg(args, "direcao", required=False) != "cima")
    return _result(data, "Rolou a página")


def _back(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    data = ctx.browser.back()
    return _result(data, "Voltou")


def _screenshot(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    return ToolResult(text="Print da página do navegador da KIRA anexado.", summary="Print da página", images=[("image/png", ctx.browser.screenshot())])


def _close(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    ctx.browser.close()
    return ToolResult(text="Navegador da KIRA fechado.", summary="Fechado")


def build(ctx_getter) -> list[Tool]:  # noqa: ANN001 - ctx_getter: () -> ToolContext
    def element(args: dict[str, Any]) -> dict[str, Any] | None:
        try:
            return ctx_getter().browser.element(int(args.get("ref") or 0))
        except Exception:  # noqa: BLE001 - se não achar, a própria ação avisa
            return None

    def click_risk(args: dict[str, Any]) -> str:
        info = element(args)
        return DANGER if info and _SENSITIVE_CLICK.search(info.get("label", "")) else FREE

    def type_risk(args: dict[str, Any]) -> str:
        info = element(args)
        return DANGER if info and info.get("type") == "password" else FREE

    def click_label(args: dict[str, Any]) -> str:
        info = element(args)
        return f"Clicando em \"{short(info['label'], 40)}\"" if info and info.get("label") else "Clicando na página"

    ref = {"ref": {"type": "integer", "minimum": 1, "description": "Número do elemento, da última leitura da página."}}
    return [
        Tool("navegador_abrir", "Abrir no navegador da KIRA",
             "Abre uma página no navegador PRÓPRIO da KIRA (Edge com perfil separado, que você controla) e devolve o texto "
             "e os elementos numerados. Use quando precisar ler sites que bloqueiam leitura automática, clicar, preencher "
             "buscas, ver disponibilidade/estoque etc.",
             schema({"url": {"type": "string"}}, ["url"]), _open, label=lambda a: f"Navegando: {short(str(a.get('url', '')), 50)}"),
        Tool("navegador_ler", "Ler a página", "Lê de novo a página atual (texto + elementos numerados).", schema(), _read,
             label="Lendo a página"),
        Tool("navegador_clicar", "Clicar", "Clica num elemento pelo número da última leitura.", schema(ref, ["ref"]), _click,
             risk=click_risk, label=click_label,
             confirm=lambda a: f"{click_label(a)}? Isso pode comprar, enviar ou apagar algo."),
        Tool("navegador_digitar", "Digitar", "Digita num campo (pelo número). enviar=true aperta Enter no fim.",
             schema({**ref, "texto": {"type": "string"}, "enviar": {"type": "boolean"}}, ["ref", "texto"]), _type,
             risk=type_risk, label="Digitando na página",
             confirm="Digitar num campo de SENHA no navegador da KIRA? Só permita se foi você quem pediu."),
        Tool("navegador_tecla", "Apertar tecla", "Aperta uma tecla: enter, tab, escape, backspace, pagedown, pageup, arrowdown, arrowup, home, end.",
             schema({"tecla": {"type": "string"}}, ["tecla"]), _key, label=lambda a: f"Tecla {a.get('tecla')}"),
        Tool("navegador_rolar", "Rolar a página", "Rola a página para baixo (padrão) ou para cima e lê de novo.",
             schema({"direcao": {"type": "string", "enum": ["baixo", "cima"]}}), _scroll, label="Rolando a página"),
        Tool("navegador_voltar", "Voltar", "Volta para a página anterior.", schema(), _back, label="Voltando"),
        Tool("navegador_print", "Print da página", "Tira um print da página atual para você ver (use quando o texto não bastar).",
             schema(), _screenshot, label="Olhando a página"),
        Tool("navegador_fechar", "Fechar navegador", "Fecha o navegador da KIRA quando terminar.", schema(), _close,
             label="Fechando o navegador"),
    ]
