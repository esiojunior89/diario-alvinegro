"""Notas dos jogadores em matérias de atuações. Cópia direta da página, sem IA.

No ge, o nome e a nota de cada jogador ficam em quadros separados do texto. Só a nota dada pelo
veículo é usada: a do público muda a todo momento.
"""
import html
import re

from .coletor import baixar, limpar_html
from .facetas import eh_avaliacao

MINIMO_DE_AVALIADOS = 8       # menos que isso é leitura incompleta: melhor não mostrar


def cartoes(pagina):
    """[(nome, posição, nota, comentário)] na ordem da reportagem, ou [] se algo não conferir."""
    saida = []
    for bloco in re.split(r"""<li class=["']card-player["']""", pagina)[1:]:
        bloco = bloco.split("</li>", 1)[0]
        nome = re.search(r'data-name-player="([^"]+)"', bloco)
        posicao = re.search(r'data-pos-player="([^"]*)"', bloco)
        nota = re.search(r"""value-ge-score__value[^>]*>\s*(\d{1,2}(?:[.,]\d)?)\s*<""", bloco)
        comentario = re.search(r"""(?s)card-player__resume[^>]*>(.*?)</div>""", bloco)
        if not nome:
            return []
        if not nota:
            continue                       # quem não recebeu nota fica fora da lista
        valor = float(nota.group(1).replace(",", "."))
        if not 0 <= valor <= 10:
            return []
        saida.append((html.unescape(nome.group(1)).strip(), html.unescape(posicao.group(1)).strip() if posicao else "",
                      f"{valor:.1f}".replace(".", ","),
                      " ".join(limpar_html(html.unescape(comentario.group(1))).split()) if comentario else ""))
    return saida if len(saida) >= MINIMO_DE_AVALIADOS else []


def _pagina(url):
    try:
        return baixar(url, 15)[:2_000_000].decode("utf-8", "replace")
    except Exception:
        return ""


def completar(materias, cache, ler=_pagina):
    """Preenche m.notas = (veículo, ((nome, posição, nota), ...)) nas matérias de atuações."""
    for m in materias:
        if not eh_avaliacao(m.principal.titulo):
            continue
        for n in (m.principal, *m.adicionais):
            if n.veiculo != "ge" or not eh_avaliacao(n.titulo):
                continue
            if not cache.get(n.url):
                achadas = [list(c[:3]) for c in cartoes(ler(n.url))]
                if achadas:                # leitura vazia não é guardada: tenta de novo depois
                    cache[n.url] = achadas
            if cache.get(n.url):
                m.notas = (n.veiculo, tuple(tuple(c) for c in cache[n.url]))
                break
