"""Garante que a notícia é mesmo nova.

Feeds podem redatar matéria antiga (atualização, republicação). Por isso, além da data
informada no feed/sitemap, conferimos:
  1. a data escrita no próprio endereço da matéria;
  2. a data de publicação declarada na página do veículo (a mais antiga vale).
"""
import calendar
import concurrent.futures as cf
import html
import re
from datetime import datetime, timezone

from .coletor import baixar, ler_data, limpar_html, url_segura

HORA = 3600
FOLGA_DO_ENDERECO = 4 * 24 * HORA
TOLERANCIA = 12 * HORA          # diferenças menores costumam ser só fuso horário
VALIDADE_DO_CACHE = 10 * 24 * HORA


def data_no_endereco_e_antiga(url, agora):
    achado = re.search(r"/(20\d{2})[/-](0[1-9]|1[0-2])(?:[/-](0[1-9]|[12]\d|3[01]))?(?=[/-])", url or "")
    if not achado:
        return False
    ano, mes = int(achado.group(1)), int(achado.group(2))
    # sem o dia no endereço, vale o último dia do mês (benefício da dúvida)
    dia = int(achado.group(3)) if achado.group(3) else calendar.monthrange(ano, mes)[1]
    try:
        fim_do_dia = datetime(ano, mes, dia, 23, 59, tzinfo=timezone.utc).timestamp()
    except ValueError:
        return False
    return agora - fim_do_dia > FOLGA_DO_ENDERECO


def _meta(pagina, *nomes):
    for tag in re.findall(r"<meta\b[^>]*>", pagina, re.I):
        if re.search(r"""(?:property|name|itemprop)=["'](?:%s)["']""" % "|".join(nomes), tag, re.I):
            achado = re.search(r'content="([^"]*)"', tag, re.I) or re.search(r"content='([^']*)'", tag, re.I)
            if achado and achado.group(1).strip():
                return html.unescape(achado.group(1).strip())
    return ""


def ler_pagina(pagina):
    """Extrai data de publicação, imagem de capa e resumo da página da matéria."""
    texto = _meta(pagina, "article:published_time", "datePublished")
    if not texto:
        achado = re.search(r'"datePublished"\s*:\s*"([^"]+)"', pagina)
        texto = achado.group(1) if achado else ""
    resumo = limpar_html(_meta(pagina, "og:description", "description"))
    return {"publicado": ler_data(texto) if texto else None,
            "imagem": url_segura(_meta(pagina, "og:image", "twitter:image")),
            "resumo": "" if resumo.lower() in ("null", "undefined") else resumo[:600]}


def _consultar(url):
    try:
        return ler_pagina(baixar(url, 12)[:900_000].decode("utf-8", "replace"))
    except Exception:
        return None  # fica valendo a data do veículo no feed; tentamos de novo na próxima


def verificar(noticias, cache, agora, janela_horas, consultar=_consultar):
    """Devolve (notícias recentes, [(notícia, motivo)] descartadas). Atualiza `cache`."""
    limite = agora - janela_horas * HORA
    candidatas, descartadas = [], []
    for n in noticias:
        if n.publicado < limite:
            descartadas.append((n, "publicada fora da janela"))
        elif data_no_endereco_e_antiga(n.url, agora):
            descartadas.append((n, "data antiga no endereço"))
        else:
            candidatas.append(n)

    pendentes = sorted({n.url for n in candidatas} - cache.keys())
    with cf.ThreadPoolExecutor(8) as pool:
        for url, dados in zip(pendentes, pool.map(consultar, pendentes)):
            if dados is not None:
                cache[url] = {**dados, "visto": agora}

    recentes = []
    for n in candidatas:
        dados = cache.get(n.url)
        if dados:
            dados["visto"] = agora
            original = dados.get("publicado")
            if original and n.publicado - original > TOLERANCIA:
                n.publicado = original
            n.imagem = n.imagem or dados.get("imagem", "")
            n.resumo = n.resumo or dados.get("resumo", "")
        if n.publicado < limite:
            quando = datetime.fromtimestamp(n.publicado, timezone.utc).strftime("%d/%m/%Y")
            descartadas.append((n, f"a página informa publicação em {quando}"))
        else:
            recentes.append(n)

    for url in [u for u, d in cache.items() if agora - d.get("visto", 0) > VALIDADE_DO_CACHE]:
        del cache[url]
    return recentes, descartadas
