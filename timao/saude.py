"""Antes de publicar, confere se a coleta veio boa o bastante para substituir o que está no ar."""

MINIMO_DE_NOTICIAS = 25
FRACAO_MAXIMA_DE_FONTES_RUINS = 0.4


def fontes_ruins(saude):
    """Fonte com erro ou que respondeu sem nenhum item (comum quando há bloqueio)."""
    return [s for s in saude if s[2] or s[1] == 0]


def motivo_para_nao_publicar(saude, total_de_noticias, config):
    regras = config.get("publicacao", {})
    minimo = regras.get("minimo_noticias", MINIMO_DE_NOTICIAS)
    maximo = regras.get("maximo_fontes_com_falha", FRACAO_MAXIMA_DE_FONTES_RUINS)
    ruins = fontes_ruins(saude)
    if saude and len(ruins) / len(saude) > maximo:
        return f"{len(ruins)} de {len(saude)} fontes falharam ou vieram vazias"
    if total_de_noticias < minimo:
        return f"só {total_de_noticias} notícias (mínimo para publicar: {minimo})"
    return ""


def relatorio(saude, total_de_noticias, motivo):
    linhas = ["## Edição " + ("NÃO publicada: " + motivo if motivo else "aprovada"),
              f"Notícias: {total_de_noticias}", "", "| Fonte | Itens | Situação |", "|---|---|---|"]
    linhas += [f"| {rotulo} | {itens} | {erro.replace('|', '/') or ('vazia' if not itens else 'ok')} |"
               for rotulo, itens, erro, _ in saude]
    return "\n".join(linhas) + "\n"
