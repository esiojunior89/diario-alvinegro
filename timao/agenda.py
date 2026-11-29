"""Próximo jogo do time masculino profissional e onde ele será transmitido. Sem IA.

O jogo (data, estádio, escudos) vem da agenda pública da ESPN, que não informa a transmissão no
Brasil. Os canais são lidos das matérias de "onde assistir" já coletadas pelo site.
"""
import json
import re
from collections import Counter
from datetime import datetime

from .coletor import baixar
from .texto import chave_titulo, normalizar

CORINTHIANS = "874"
LIGAS = {  # só competições do time masculino profissional
    "bra.1": "Brasileirão", "bra.copa_do_brazil": "Copa do Brasil", "conmebol.libertadores": "Libertadores",
    "conmebol.sudamericana": "Sul-Americana", "bra.camp.paulista": "Paulistão",
    "bra.supercopa_do_brazil": "Supercopa do Brasil",
}
AGENDA = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/teams/874/schedule?fixture=true"
TOLERANCIA = 3 * 3600          # jogo atrasado ainda é o "próximo" por este tempo

CANAIS = [(nome, re.compile(padrao)) for nome, padrao in (
    ("TV Globo", r"\bGlobo\b(?! ?(?:Esporte\b|\.com))"), ("ge tv", r"\b(?:ge ?tv|GE ?TV|Ge ?TV)\b"),
    ("SporTV", r"(?i)\bsportv\b"), ("Premiere", r"\bPremiere\b"), ("Globoplay", r"\bGloboplay\b"),
    ("CazéTV", r"(?i)\bcaz[eé] ?tv\b"), ("Record", r"\bRecord\b"), ("Prime Video", r"\bPrime Video\b"),
    ("Paramount+", r"\bParamount ?\+"), ("TNT Sports", r"\bTNT\b"), ("HBO Max", r"\bHBO Max\b"),
    ("ESPN", r"\bESPN\b"), ("Disney+", r"\bDisney ?(?:\+|Plus\b)"), ("SBT", r"\bSBT\b"),
    ("Band", r"\bBand\b(?!\.com)"), ("TV Brasil", r"\bTV Brasil\b"), ("Canal GOAT", r"\b(?:Canal )?GOAT\b"),
    ("Xsports", r"(?i)\bxsports\b"), ("Nosso Futebol", r"\bNosso Futebol\b"),
)]
FALA_DE_TRANSMISSAO = re.compile(r"transmi|onde assistir|exib|vai passar|televis|na tv\b|pay per view")
# só interessa a partida COM IMAGENS: placar em tempo real, narração sem imagens e rádio ficam de fora
SEM_IMAGENS = re.compile(r"sem (as )?imagens|tempo real|minuto a minuto|lance a lance|\bradio\b|meu timao|placar ao vivo")
OUTRO_TIME = re.compile(r"\b(feminin\w*|brabas|sub ?\d\d|copinha|futsal|basquete|volei|futebol americano)\b|"
                        r"\b(copa|paulist\w+|brasileir\w+|libertadores) f\b")


def _ler_json(url):
    return json.loads(baixar(url, tempo_limite=20))


def _horario(texto):
    return datetime.fromisoformat(texto.replace("Z", "+00:00")).timestamp()


def _time(competidor):
    time = competidor.get("team") or {}
    escudos = time.get("logos") or [{}]
    return {"nome": time.get("shortDisplayName") or time.get("displayName", ""),
            "escudo": escudos[0].get("href") or time.get("logo") or ""}


def _jogo(evento, liga):
    disputa = evento["competitions"][0]
    lados = {c["homeAway"]: c for c in disputa["competitors"]}
    estadio = disputa.get("venue") or {}
    return {"id": str(evento["id"]), "data": evento["date"], "hora_certa": evento.get("timeValid") is not False,
            "campeonato": LIGAS[liga], "mandante": _time(lados["home"]), "visitante": _time(lados["away"]),
            "adversario": _time(lados["away" if str(lados["home"]["team"]["id"]) == CORINTHIANS else "home"])["nome"],
            "estadio": estadio.get("fullName", ""), "cidade": (estadio.get("address") or {}).get("city", "")}


def proximo_jogo(agora, ler=_ler_json):
    """O jogo ainda não iniciado mais próximo entre todas as competições, ou None."""
    jogos, falhou = [], False
    for liga in LIGAS:
        try:
            for evento in ler(AGENDA.format(liga)).get("events", []):
                estado = ((evento["competitions"][0].get("status") or {}).get("type") or {}).get("state", "pre")
                if estado == "pre" and _horario(evento["date"]) > agora - TOLERANCIA:
                    jogos.append(_jogo(evento, liga))
        except Exception:
            falhou = True           # uma competição fora do ar não esconde as outras
    return min(jogos, key=lambda j: _horario(j["data"]), default=None), falhou


def ainda_vale(jogo, agora):
    return bool(jogo) and _horario(jogo["data"]) > agora


def atualizar(guardado, noticias, agora, ler_pagina, ler=_ler_json):
    """Próximo jogo com a transmissão. Mantém o que já se sabia se a fonte falhar desta vez."""
    jogo, falhou = proximo_jogo(agora, ler)
    if falhou and ainda_vale(guardado, agora) and (not jogo or _horario(guardado["data"]) <= _horario(jogo["data"])):
        jogo = dict(guardado)
    if not jogo:
        return {}
    achada = transmissao(jogo, noticias, ler_pagina)
    if not achada and (guardado or {}).get("id") == jogo["id"]:
        achada = guardado.get("transmissao", {})
    jogo["transmissao"] = achada
    return jogo


def canais_do_texto(texto):
    """Canais citados em frases que falam de transmissão (ou na linha logo abaixo de um rótulo)."""
    partes = [p for p in re.split(r"(?<=[.!?])\s+|\n", texto) if p.strip()]
    achados, rotulo = [], False
    for parte in partes:
        limpa = normalizar(parte)
        fala = bool(FALA_DE_TRANSMISSAO.search(limpa))
        if SEM_IMAGENS.search(limpa):
            rotulo = False
            continue
        if fala or rotulo:
            achados += [nome for nome, padrao in CANAIS if padrao.search(parte) and nome not in achados]
        rotulo = fala and len(limpa) < 60       # "Onde assistir" sozinho: os canais vêm em seguida
    return achados


def materias_de_transmissao(jogo, noticias):
    adversario = chave_titulo(jogo["adversario"])
    partida = _horario(jogo["data"])
    saida = []
    for n in noticias:
        titulo = " " + chave_titulo(n.titulo) + " "
        if (partida - 6 * 86400 <= n.publicado <= partida and " corinthians " in titulo
                and f" {adversario} " in titulo and re.search(r"onde assistir|transmiss", titulo)
                and not OUTRO_TIME.search(chave_titulo(n.titulo + " " + n.url))):
            saida.append(n)
    return sorted(saida, key=lambda n: -n.publicado)


def transmissao(jogo, noticias, ler):
    """{"canais": [...], "veiculos": [...]}. Com mais de um veículo, só vale canal que dois confirmem."""
    por_veiculo = {}
    for n in materias_de_transmissao(jogo, noticias)[:8]:
        if n.veiculo in por_veiculo:
            continue
        canais = canais_do_texto(ler(n.url) or "")
        if canais:
            por_veiculo[n.veiculo] = canais
    if not por_veiculo:
        return {}
    votos = Counter(c for canais in por_veiculo.values() for c in canais)
    minimo = 2 if len(por_veiculo) > 1 else 1
    ordem = [nome for nome, _ in CANAIS]
    canais = sorted((c for c, v in votos.items() if v >= minimo), key=ordem.index)
    if not canais:
        return {}
    return {"canais": canais, "veiculos": [v for v, lista in por_veiculo.items() if set(lista) & set(canais)]}
