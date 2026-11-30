"""Imagem de capa das matérias principais."""
import concurrent.futures as cf
import html
import re

from .coletor import baixar, url_segura


def _og_imagem(url):
    try:
        pagina = baixar(url, 10)[:400_000].decode("utf-8", "replace")
    except Exception:
        return ""
    for tag in re.findall(r"<meta\b[^>]*>", pagina, re.I):
        if re.search(r"""(property|name)=["'](og:image|twitter:image)["']""", tag, re.I):
            achado = re.search(r"""content=["']([^"']+)["']""", tag, re.I)
            if achado:
                return url_segura(html.unescape(achado.group(1)))
    return ""


def completar_imagens(noticias, limite=24):
    """Busca a imagem de capa (og:image) de quem veio sem foto no feed."""
    alvos = [n for n in noticias if not n.imagem and not n.via_google][:limite]
    with cf.ThreadPoolExecutor(6) as pool:
        for n, imagem in zip(alvos, pool.map(lambda n: _og_imagem(n.url), alvos)):
            n.imagem = imagem
