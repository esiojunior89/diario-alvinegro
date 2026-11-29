"""Baixa e interpreta os feeds RSS/Atom e os sitemaps de notícias dos próprios veículos.

O Google News não é usado: ele pode apresentar matéria antiga com data de hoje."""
import concurrent.futures as cf
import html
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import timezone
from email.utils import parsedate_to_datetime
from datetime import datetime

from .modelo import Noticia

AGENTE = "Mozilla/5.0 (compatible; LeitorDeNoticias/1.0)"
LIMITE_BYTES = 8_000_000


def baixar(url, tempo_limite=20):
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(pedido, timeout=tempo_limite) as resposta:
        return resposta.read(LIMITE_BYTES)


def decodificar(dados):
    # Alguns portais declaram uma codificação e entregam outra:
    # confiamos nos bytes, não no cabeçalho.
    texto = dados.decode("utf-8-sig", errors="replace")
    invalidos = texto.count("�")
    validos = sum(1 for c in texto if c > "\x7f") - invalidos
    if invalidos > validos:  # é Latin-1 de verdade, não UTF-8 com um byte ruim
        texto = dados.decode("cp1252", errors="replace")
    return re.sub(r"^\s*<\?xml[^>]*\?>", "", texto).lstrip()


def limpar_html(texto):
    if not texto:
        return ""
    texto = html.unescape(texto)
    texto = re.sub(r"(?is)<(script|style).*?</\1>", " ", texto)
    # rodapés automáticos de WordPress e Folha
    texto = re.sub(r"(?is)<p>\s*(O post|O conteúdo)\b.*", " ", texto)
    texto = re.sub(r"(?is)<a [^>]*>\s*Leia mais.*", " ", texto)
    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = html.unescape(texto)
    texto = re.sub(r"\+ Siga o canal.*", " ", texto)
    texto = texto.replace("[…]", "…").replace("[...]", "…")
    return re.sub(r"\s+", " ", texto).strip()


def limpar_titulo(titulo):
    titulo = re.sub(r"\s+-\s+\d{2}/\d{2}/\d{4}\s+-\s+.*$", "", titulo)
    return re.sub(r"\s+[-|]\s+(TNOnline|UOL Esporte|UOL|LANCE!|ge)\s*$", "", titulo).strip()


def ler_data(texto):
    if not texto:
        return None
    texto = texto.strip()
    texto = re.sub(r"^[^\d,]+,\s*", "", texto)  # "Dom, 29 Nov" (dia em português)
    try:
        data = parsedate_to_datetime(texto)
    except (TypeError, ValueError):
        try:
            data = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        except ValueError:
            return None
    if data.tzinfo is None:
        data = data.replace(tzinfo=timezone.utc)
    return data.timestamp()


def url_segura(url):
    url = (url or "").strip()
    return url if url.lower().startswith(("http://", "https://")) else ""


def _nome(elemento):
    return elemento.tag.rsplit("}", 1)[-1].lower()


def _primeira_imagem(blocos):
    for bloco in blocos:
        achado = re.search(r"""<img[^>]+?src=["']([^"']+)["']""", html.unescape(bloco or ""))
        if achado and url_segura(achado.group(1)) and "pixel" not in achado.group(1):
            return achado.group(1)
    return ""


def _campos(item):
    campos = {"categorias": [], "blocos": [], "imagem": ""}
    for filho in item:
        nome = _nome(filho)
        texto = "".join(filho.itertext()).strip()
        if nome == "title" and "titulo" not in campos:
            campos["titulo"] = texto
        elif nome == "link":
            campos.setdefault("link", texto or filho.get("href", ""))
        elif nome in ("pubdate", "published", "date", "updated"):
            campos.setdefault("data", texto)
        elif nome == "subtitle":
            campos["subtitulo"] = texto
        elif nome in ("description", "summary", "encoded"):
            campos["blocos"].append(texto)
        elif nome == "category" and texto:
            campos["categorias"].append(texto)
        elif nome in ("content", "thumbnail", "enclosure"):
            endereco = filho.get("url", "")
            tipo = (filho.get("type", "") + filho.get("medium", "")).lower()
            eh_imagem = "image" in tipo or re.search(r"\.(jpe?g|png|webp)(\?|$)", endereco, re.I)
            if endereco and eh_imagem and (not campos["imagem"] or nome == "content"):
                campos["imagem"] = endereco
        elif nome == "source":
            campos["fonte_url"] = filho.get("url", "")
            campos["fonte_nome"] = texto
    return campos


def interpretar_feed(dados):
    raiz = ET.fromstring(decodificar(dados))
    return [_campos(e) for e in raiz.iter() if _nome(e) in ("item", "entry")]


def veiculo_por_url(url, veiculos):
    """Resolve o veículo pelo domínio; vence o domínio mais específico."""
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    melhor, tamanho = None, 0
    for chave, dados in veiculos.items():
        for dominio in dados["dominios"]:
            if (host == dominio or host.endswith("." + dominio)) and len(dominio) > tamanho:
                melhor, tamanho = chave, len(dominio)
    return melhor


def eh_pago(url, config):
    """True se o link é de um veículo bloqueado por cobrar assinatura.

    Compara os dois cadastros juntos: o domínio mais específico vence, então
    folha.uol.com.br nunca passa como UOL, nem band.uol.com.br é barrado por ele.
    """
    pagos = config.get("veiculos_pagos", {})
    return veiculo_por_url(url, {**config["veiculos"], **pagos}) in pagos


def noticias_de_feed(dados, feed):
    noticias = []
    for c in interpretar_feed(dados):
        link = c.get("link", "").strip()
        if "/*http" in link:  # redirecionador da Folha
            link = link.split("/*", 1)[1]
        link = url_segura(link)
        titulo = limpar_titulo(limpar_html(c.get("titulo", "")))
        data = c.get("data", "")
        if feed.get("fuso_real"):  # o feed rotula o horário com o fuso errado
            data = re.sub(r"\s+([A-Z]{2,4}|[+-]\d{4})$", " " + feed["fuso_real"], data.strip())
        publicado = ler_data(data)
        if not (link and titulo and publicado):
            continue
        resumo = limpar_html(c.get("subtitulo", ""))
        if not resumo:
            resumo = next((r for r in map(limpar_html, c["blocos"]) if r), "")
        if resumo.lower() in ("null", "undefined", "none"):
            resumo = ""
        noticias.append(Noticia(
            titulo=titulo, url=link, veiculo=feed["veiculo"], publicado=publicado,
            resumo=resumo[:600],
            imagem=url_segura(c["imagem"] or _primeira_imagem(c["blocos"])),
            categorias=c["categorias"][:12], dedicado=feed.get("dedicado", False),
        ))
    return noticias


NS_NOTICIA = "{http://www.google.com/schemas/sitemap-news/0.9}"
NS_IMAGEM = "{http://www.google.com/schemas/sitemap-image/1.1}"


def noticias_de_sitemap(dados, feed):
    """Sitemap de notícias: o próprio veículo informa link, título e data de publicação."""
    noticias = []
    for item in ET.fromstring(decodificar(dados)).iter():
        if _nome(item) != "url":
            continue
        ficha = item.find(f"{NS_NOTICIA}news")
        if ficha is None:
            continue
        local = next((f.text for f in item if _nome(f) == "loc"), "")
        link = url_segura(local)
        titulo = limpar_titulo(limpar_html(ficha.findtext(f"{NS_NOTICIA}title", "")))
        publicado = ler_data(ficha.findtext(f"{NS_NOTICIA}publication_date", ""))
        if not (link and titulo and publicado):
            continue
        palavras = ficha.findtext(f"{NS_NOTICIA}keywords", "")
        noticias.append(Noticia(
            titulo=titulo, url=link, veiculo=feed["veiculo"], publicado=publicado,
            imagem=url_segura(item.findtext(f"{NS_IMAGEM}image/{NS_IMAGEM}loc", "")),
            categorias=[p.strip() for p in palavras.split(",") if p.strip()][:12],
        ))
    return noticias


def coletar(config):
    """Retorna (notícias, saúde das fontes)."""
    saude, noticias = [], []

    def executar(feed):
        eh_sitemap = feed.get("tipo") == "sitemap"
        rotulo = feed["veiculo"] + (" (sitemap)" if eh_sitemap else " (feed)")
        inicio = time.time()
        try:
            ler = noticias_de_sitemap if eh_sitemap else noticias_de_feed
            # um feed gratuito pode apontar para matéria de um veículo pago
            achadas = [n for n in ler(baixar(feed["url"], 30), feed) if not eh_pago(n.url, config)]
            return achadas, (rotulo, len(achadas), "", time.time() - inicio)
        except Exception as erro:  # uma fonte fora do ar não derruba as outras
            return [], (rotulo, 0, f"{type(erro).__name__}: {erro}"[:160], time.time() - inicio)

    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        for achadas, estado in pool.map(executar, config["feeds"]):
            noticias.extend(achadas)
            saude.append(estado)
    return noticias, saude
