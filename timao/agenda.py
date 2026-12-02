"""Próximo jogo do time masculino profissional e onde ele será transmitido. Sem IA.

O jogo (data, estádio, escudos) vem da agenda pública da ESPN, que não informa a transmissão no
Brasil. Os canais são lidos das matérias de "onde assistir" já coletadas pelo site.
"""
import html
import json
import re
from collections import Counter
from datetime import datetime

import concurrent.futures as cf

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


def atualizar(guardado, noticias, agora, ler_pagina, ler=_ler_json, ler_cbf=None):
    """Próximo jogo com a transmissão. Mantém o que já se sabia se a fonte falhar desta vez."""
    jogo, falhou = proximo_jogo(agora, ler)
    if falhou and ainda_vale(guardado, agora) and (not jogo or _horario(guardado["data"]) <= _horario(jogo["data"])):
        jogo = dict(guardado)
    if not jogo:
        return {}
    achada = transmissao(jogo, noticias, ler_pagina)
    oficial, cbf_id = transmissao_da_cbf(jogo, guardado, ler_cbf or texto_da_pagina_de_transmissao_cbf, ler)
    if oficial:                         # a CBF manda; as matérias só trazem a ressalva regional
        regionais = {c.split(" (")[0]: c for c in achada.get("canais", []) if " (" in c}
        achada = {"canais": [regionais.get(c, c) for c in oficial["canais"]], "veiculos": ["CBF"]}
        jogo["cbf_id"] = cbf_id
    elif not achada and (guardado or {}).get("id") == jogo["id"]:
        achada = guardado.get("transmissao", {})
        if guardado.get("cbf_id"):
            jogo["cbf_id"] = guardado["cbf_id"]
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


def texto_da_pagina_de_transmissao_cbf(url):
    try:
        return texto_de_transmissao(baixar(url, 20)[:600_000].decode("utf-8", "replace"))
    except Exception:
        return ""


# ---------------------------------------------------------------- fonte oficial: CBF (Brasileirão)

CBF = "https://www.cbf.com.br/futebol-brasileiro/jogos/campeonato-brasileiro/serie-a/2026/x/{}"
CBF_PRIMEIRO_ID = 831887        # o jogo n da temporada fica perto de 831887 + n (com pequenos saltos)
CBF_NOMES = {"globo": "TV Globo", "ge tv": "ge tv", "sportv": "SporTV", "premiere": "Premiere",
             "amazon prime": "Prime Video", "prime video": "Prime Video", "record": "Record",
             "cazetv": "CazéTV", "caze tv": "CazéTV", "tnt sports": "TNT Sports", "max": "HBO Max"}


def rodada_do_jogo(jogo, ler=_ler_json):
    """Rodada do Brasileirão: posição do jogo entre os do time na competição (sem adiamentos, é a rodada)."""
    datas = set()
    for sufixo in ("?fixture=true", ""):
        for evento in ler(AGENDA.format("bra.1").split("?")[0] + sufixo).get("events", []):
            datas.add(evento["date"])
    return sum(1 for d in datas if _horario(d) <= _horario(jogo["data"])) if jogo["data"] in datas else 0


def canais_da_cbf(texto, mandante):
    """Canais do campo 'Jogo: 380 Globo, Premiere Remo X ...' da página do jogo na CBF."""
    plano = " ".join(texto.split())
    achado = re.search(rf"Jogo:\s*\d+\s+(.*?)\s+{re.escape(mandante)}\b", plano)
    if not achado:
        return []
    saida = []
    for parte in re.split(r"\s*(?:,|/)\s*", achado.group(1)):
        chave = normalizar(parte).strip()
        if not chave or chave == "youtube":
            continue
        nome = CBF_NOMES.get(chave) or (parte.strip() if re.fullmatch(r"[A-Za-zÀ-ÿ0-9+ .\-]{2,30}", parte.strip()) else "")
        if nome and nome not in saida:
            saida.append(nome)
    return saida


def transmissao_da_cbf(jogo, guardado=None, ler=texto_da_pagina_de_transmissao_cbf, ler_agenda=_ler_json):
    """({"canais": [...]}, id da página) pela página oficial do jogo; ({}, 0) se não achar com certeza."""
    if jogo["campeonato"] != "Brasileirão":
        return {}, 0
    nomes = {normalizar(jogo["mandante"]["nome"]), normalizar(jogo["visitante"]["nome"])}

    def confere(i):
        texto = ler(CBF.format(i))
        plano = normalizar(" ".join(texto.split()))
        if all(n in plano for n in nomes) and re.search(r"jogo: \d+", plano):
            return i, texto
        return None

    tentativa = (guardado or {}).get("cbf_id", 0) if (guardado or {}).get("id") == jogo["id"] else 0
    achado = confere(tentativa) if tentativa else None
    if not achado:
        try:
            rodada = rodada_do_jogo(jogo, ler_agenda)
        except Exception:
            return {}, 0
        if not 1 <= rodada <= 38:
            return {}, 0
        ids = range(CBF_PRIMEIRO_ID + (rodada - 1) * 10 - 1, CBF_PRIMEIRO_ID + rodada * 10 + 6)
        with cf.ThreadPoolExecutor(6) as pool:
            achado = next((r for r in pool.map(confere, ids) if r), None)
    if not achado:
        return {}, 0
    canais = canais_da_cbf(achado[1], jogo["mandante"]["nome"])
    return ({"canais": canais} if canais else {}), achado[0]


ESTADOS = {"Acre": "AC", "Alagoas": "AL", "Amapá": "AP", "Amazonas": "AM", "Bahia": "BA", "Ceará": "CE",
           "Distrito Federal": "DF", "Espírito Santo": "ES", "Goiás": "GO", "Maranhão": "MA",
           "Mato Grosso do Sul": "MS", "Mato Grosso": "MT", "Minas Gerais": "MG", "Pará": "PA", "Paraíba": "PB",
           "Paraná": "PR", "Pernambuco": "PE", "Piauí": "PI", "Rio de Janeiro": "RJ", "Rio Grande do Norte": "RN",
           "Rio Grande do Sul": "RS", "Rondônia": "RO", "Roraima": "RR", "Santa Catarina": "SC", "São Paulo": "SP",
           "Sergipe": "SE", "Tocantins": "TO"}
NOME_DE_ESTADO = re.compile(r"\b(" + "|".join(sorted(map(re.escape, ESTADOS), key=len, reverse=True)) + r")\b")


def estados_da_frase(frase):
    """Siglas dos estados citados na frase, na ordem em que aparecem. Cidades e exceções entre
    parênteses ('exceto Santos, Sorocaba') ficam de fora."""
    sem_excecoes = re.sub(r"\([^()]*\)", " ", frase)
    sem_excecoes = re.sub(r"(?i)\bexceto\b[^,.;]*", " ", sem_excecoes)
    siglas = []
    for nome in NOME_DE_ESTADO.findall(sem_excecoes):
        if ESTADOS[nome] not in siglas:
            siglas.append(ESTADOS[nome])
    return siglas


def canais_do_texto(texto, adversario=""):
    """Canais citados em frases que falam de transmissão (ou na linha logo abaixo de um rótulo)."""
    partes = [p for p in re.split(r"(?<=[.!?])\s+|\n", texto) if p.strip()]
    permitidos = clubes_citados(f"Corinthians x {adversario}") if adversario else frozenset()
    achados, estados, rotulo = {}, {}, False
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
                    if regional and not estados.get(nome):
                        estados[nome] = estados_da_frase(parte)
        rotulo = fala and len(limpa) < 60       # "Onde assistir" sozinho: os canais vêm em seguida
    return [(f"{nome} ({', '.join(estados[nome])})" if estados.get(nome) else f"{nome} (algumas regiões)")
            if regional else nome for nome, regional in achados.items()]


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


REGISTRO = []       # o que cada matéria deu na última leitura (aparece no registro da publicação)


def transmissao(jogo, noticias, ler):
    """{"canais": [...], "veiculos": [...]}. Com mais de um veículo, só vale canal que dois confirmem."""
    por_veiculo, rotulos, regionais = {}, {}, {}
    for n in materias_de_transmissao(jogo, noticias)[:12]:
        if n.veiculo in por_veiculo:
            continue
        texto = ler(n.url) or ""
        canais = canais_do_texto(texto, jogo["adversario"])
        REGISTRO.append(f"{n.veiculo}: {len(texto)} caracteres, canais {canais or 'nenhum'}")
        if canais:
            bases = []
            for c in canais:
                base = c.split(" (")[0]
                bases.append(base)
                rotulos.setdefault(base, base)
                if " (" in c:
                    regionais.setdefault(base, Counter())[c] += 1
            por_veiculo[n.veiculo] = bases
    if not por_veiculo:
        return {}
    votos = Counter(c for canais in por_veiculo.values() for c in canais)
    minimo = 2 if len(por_veiculo) > 1 else 1
    ordem = [nome for nome, _ in CANAIS]
    escolhidos = sorted((c for c, v in votos.items() if v >= minimo), key=ordem.index)
    if not escolhidos:
        return {}
    for base, contagem in regionais.items():      # a ressalva com estados vale mais que a genérica
        com_estados = [(v, c) for c, v in contagem.items() if "algumas regiões" not in c]
        rotulos[base] = max(com_estados)[1] if com_estados else next(iter(contagem))
    return {"canais": [rotulos[c] for c in escolhidos],
            "veiculos": [v for v, lista in por_veiculo.items() if set(lista) & set(escolhidos)]}
