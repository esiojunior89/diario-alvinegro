"""Ícones dos veículos e imagem de capa das matérias principais."""
import concurrent.futures as cf
import html
import re
from pathlib import Path

from .coletor import baixar, url_segura


def baixar_icones(veiculos, pasta):
    """Guarda o favicon de cada veículo (só o domínio do veículo é consultado)."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)

    def um(item):
        chave, dados = item
        destino = pasta / f"{chave}.png"
        if destino.exists():
            return chave
        try:
            conteudo = baixar(f"https://www.google.com/s2/favicons?domain={dados['dominios'][0]}&sz=64", 10)
            if conteudo[:4] in (b"\x89PNG", b"\x00\x00\x01\x00") or conteudo[:3] in (b"GIF", b"\xff\xd8\xff"):
                destino.write_bytes(conteudo)
                return chave
        except Exception:
            pass
        return None

    with cf.ThreadPoolExecutor(8) as pool:
        return {c for c in pool.map(um, veiculos.items()) if c}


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
