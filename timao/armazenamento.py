"""Arquivo local em JSON: os feeds só guardam os itens mais recentes."""
import json
import os
from pathlib import Path

from .dedup import url_canonica
from .modelo import Noticia

DIAS_GUARDADOS = 4


def ler_json(caminho, padrao):
    try:
        return json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def gravar_texto(caminho, texto):
    """Escrita atômica: quem estiver lendo nunca vê arquivo pela metade."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_name(caminho.name + ".tmp")
    temporario.write_text(texto, encoding="utf-8")
    os.replace(temporario, caminho)


def gravar_json(caminho, dados):
    gravar_texto(caminho, json.dumps(dados, ensure_ascii=False, indent=1))


def atualizar_arquivo(caminho, novas, agora):
    arquivo = {}
    for item in ler_json(caminho, []):
        n = Noticia(**item)
        arquivo[(n.veiculo, url_canonica(n.url))] = n
    for n in novas:
        n.publicado = min(n.publicado, agora)  # alguns feeds datam no futuro
        chave = (n.veiculo, url_canonica(n.url))
        antiga = arquivo.get(chave)
        if antiga:
            # mantém a primeira data vista e o que já tinha sido descoberto
            n.publicado = min(n.publicado, antiga.publicado)
            n.imagem = n.imagem or antiga.imagem
            n.resumo = n.resumo or antiga.resumo
            n.dedicado = n.dedicado or antiga.dedicado
        arquivo[chave] = n
    limite = agora - DIAS_GUARDADOS * 86400
    noticias = [n for n in arquivo.values() if n.publicado >= limite]
    gravar_json(caminho, [n.para_dict() for n in noticias])
    return noticias
