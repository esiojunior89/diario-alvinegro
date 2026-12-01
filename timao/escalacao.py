"""Quando a matéria é sobre escalação, o leitor quer o time INTEIRO.

A escalação é copiada da reportagem (são nomes, na ordem do veículo), sem IA e sem limite de
caracteres, para não haver jogador omitido ou trocado.
"""
import concurrent.futures as cf
import re

from .facetas import CLUBES
from .texto import normalizar

PALAVRA = r"[A-ZÀ-Ý][A-Za-zÀ-ÿ'’\-]*"
NOME = rf"{PALAVRA}(?:\s+(?:(?:de|da|do|dos|das)\s+)?{PALAVRA})*"
PARENTESES = r"(?:\s*\([^()]{2,70}\))?"
JOGADOR = rf"{NOME}{PARENTESES}(?:\s+ou\s+{NOME}){{0,2}}{PARENTESES}"
SEQUENCIA = re.compile(rf"{JOGADOR}(?:\s*(?:;|,|\s+e\s+)\s*{JOGADOR}){{10,}}")
TITULO_DE_ESCALACAO = re.compile(r"escala|provavel (time|equipe)|time titular|onze inicial")


def pede_escalacao(titulo):
    return bool(TITULO_DE_ESCALACAO.search(normalizar(titulo)))


def _time_do_contexto(antes):
    """O último clube citado antes da lista diz de quem ela é."""
    # em "para enfrentar o X" ou "contra o X", o clube citado é o adversário, não o dono da lista
    texto = re.sub(r"\b(contra|enfrentar|enfrenta|encarar|encara|diante|receber|recebe|visitar|visita|duelo com)"
                   r"( d?[oa])? [a-z-]+( paulo)?", " ", normalizar(antes[-260:]))
    posicoes = {"corinthians": max((m.start() for m in re.finditer(r"corinthians|timao", texto)), default=-1)}
    for nome, padrao in CLUBES.items():
        posicoes[nome] = max((m.start() for m in re.finditer(padrao, texto)), default=-1)
    clube, onde = max(posicoes.items(), key=lambda item: item[1])
    return clube if onde >= 0 else ""


def achar_escalacao(texto, time="corinthians"):
    """Devolve (rótulo, escalação) do time pedido, ou None.

    Exige o formato de escalação: 11 posições, com ';' separando os setores.
    """
    achadas = []
    for achado in SEQUENCIA.finditer(texto or ""):
        lista = achado.group(0).strip()
        # os parênteses (alternativas) não contam como posição
        posicoes = [p for p in re.split(r";|,|\s+e\s+", re.sub(r"\([^()]*\)", "", lista)) if p.strip()]
        if ";" not in lista or not 11 <= len(posicoes) <= 12:
            continue
        antes = texto[max(achado.start() - 400, 0):achado.start()]
        provavel = re.search(r"prov[aá]vel|deve (ir|entrar|come[cç]ar|jogar|ser)|pode (ir|jogar)", antes[-260:], re.I)
        achadas.append((_time_do_contexto(antes), "Provável escalação" if provavel else "Escalação", lista))
    do_time = [a for a in achadas if a[0] == time]
    if not do_time and len(achadas) == 1 and achadas[0][0] == "":
        do_time = achadas
    return (do_time[0][1], do_time[0][2]) if do_time else None


def completar(materias, cache, ler, foco):
    """Preenche `m.escalacao` = (rótulo, lista, veículo). Tenta a matéria principal e, se ela
    não trouxer o time, as outras fontes (sempre com o crédito de quem publicou).

    Os veículos atualizam a matéria quando há corte ou mudança: a página é relida em toda
    atualização. O que está guardado só vale quando a página não abre."""
    alvos = [m for m in materias
             if any(pede_escalacao(n.titulo) for n in (m.principal, *m.adicionais))]

    def procurar(m):
        time = foco(m.principal.titulo)
        for n in (m.principal, *m.adicionais[:3]):
            texto = ler(n.url)
            if texto:
                cache[n.url] = achar_escalacao(texto, time)
            if cache.get(n.url):
                return (*cache[n.url], n.veiculo)
        return ()

    with cf.ThreadPoolExecutor(6) as pool:
        for m, achada in zip(alvos, pool.map(procurar, alvos)):
            m.escalacao = achada
