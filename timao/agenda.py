"""Próximo jogo do time masculino profissional e onde ele será transmitido. Sem IA.

O jogo (data, estádio, escudos) vem da agenda pública da ESPN, que não informa a transmissão no
Brasil. Os canais são lidos das matérias de "onde assistir" já coletadas pelo site.
"""
import html
import json
import re
from collections import Counter
from datetime import datetime

from .coletor import baixar
from .facetas import clubes_citados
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
# propaganda de assinatura não diz onde o jogo passa ("Clique para assistir no Premiere com Prime Video!")
PROPAGANDA = re.compile(r"\b(clique|clica|assine|assinatura|assinante|oferta|garanta|cadastr\w+|cupom|desconto|aproveite|"
                        r"compre|teste gratis|por apenas|por r\$)\b|r\$ ?\d")
# a Globo só chega a parte do país: o canal aparece com esta ressalva
REGIONAL = re.compile(r"\b(exceto|algumas regioes|alguns estados|parte do pais|grande parte|determinadas regioes|"
                      r"regioes)\b")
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


def texto_de_transmissao(pagina):
    """Texto da matéria sem descartar frases curtas ("A partida terá transmissão do Premiere.")."""
    pagina = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|aside|header|form)\b.*?</\1>", " ", pagina)
    inicio = re.search(r"(?i)<h1\b", pagina)
    pagina = pagina[inicio.start():] if inicio else pagina
    pagina = re.sub(r"(?i)</(p|li|h\d|div|tr|section|article)>|<br\s*/?>", "\n", pagina)
    linhas = (" ".join(html.unescape(re.sub(r"<[^>]+>", " ", linha)).split()) for linha in pagina.split("\n"))
    return "\n".join(linha for linha in linhas if linha)[:9000]


def texto_da_pagina_de_transmissao(url):
    try:
        return texto_de_transmissao(baixar(url, 15)[:2_000_000].decode("utf-8", "replace"))
    except Exception:
        return ""


def canais_do_texto(texto, adversario=""):
    """Canais citados em frases que falam de transmissão (ou na linha logo abaixo de um rótulo)."""
    partes = [p for p in re.split(r"(?<=[.!?])\s+|\n", texto) if p.strip()]
    permitidos = clubes_citados(f"Corinthians x {adversario}") if adversario else frozenset()
    achados, rotulo = {}, False
    for parte in partes:
        limpa = normalizar(parte)
        fala = bool(FALA_DE_TRANSMISSAO.search(limpa)) or bool(
            re.search(r"\b(assistir|acompanhar|transmitid[oa])\b", limpa) and any(p.search(parte) for _, p in CANAIS))
        if SEM_IMAGENS.search(limpa) or PROPAGANDA.search(limpa) or (adversario and clubes_citados(parte) - permitidos and re.search(r"\bx\b|\bcontra\b|\bvs?\b", limpa)):
            rotulo = False                      # propaganda, tempo real ou confronto com outro clube
            continue
        if fala or rotulo:
            for nome, padrao in CANAIS:
                if padrao.search(parte):
                    regional = nome == "TV Globo" and bool(REGIONAL.search(limpa))
                    achados[nome] = achados.get(nome, False) or regional
        rotulo = fala and len(limpa) < 60       # "Onde assistir" sozinho: os canais vêm em seguida
    return [f"{nome} (algumas regiões)" if regional else nome for nome, regional in achados.items()]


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
    por_veiculo, rotulos = {}, {}
    for n in materias_de_transmissao(jogo, noticias)[:12]:
        if n.veiculo in por_veiculo:
            continue
        canais = canais_do_texto(ler(n.url) or "", jogo["adversario"])
        if canais:
            bases = []
            for c in canais:
                base = c.split(" (")[0]
                bases.append(base)
                rotulos[base] = c if " (" in c else rotulos.get(base, c)
            por_veiculo[n.veiculo] = bases
    if not por_veiculo:
        return {}
    votos = Counter(c for canais in por_veiculo.values() for c in canais)
    minimo = 2 if len(por_veiculo) > 1 else 1
    ordem = [nome for nome, _ in CANAIS]
    # vale o que a maioria dos veículos informa; canal citado por poucos fica de fora
    escolhidos = sorted((c for c, v in votos.items() if v >= minimo and v * 2 > len(por_veiculo)), key=ordem.index)
    if not escolhidos:
        return {}
    return {"canais": [rotulos[c] for c in escolhidos],
            "veiculos": [v for v, lista in por_veiculo.items() if set(lista) & set(escolhidos)]}
