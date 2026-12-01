"""Onde cada jogador atua, pelas escalações recentes do time (dados públicos da ESPN). Sem IA.

A ordem dos nomes na reportagem não diz o lado de ninguém: cada veículo lista de um jeito.
"""
from .agenda import LIGAS, _ler_json
from .texto import chave_titulo

RESUMO = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/summary?event={}"
JOGOS_CONSIDERADOS = 10
PESO_DO_ANTERIOR = 0.8        # cada jogo mais antigo vale menos
GOL, DEFESA, VOLANTE, MEIA, ATAQUE = range(5)


def lugar(sigla):
    """Sigla da ESPN -> (linha, lado). Lado negativo é esquerda; 2 é aberto, 1 é por dentro."""
    base, _, sufixo = (sigla or "").upper().partition("-")
    if base == "G":
        return GOL, 0
    if base in ("LB", "RB", "LWB", "RWB"):
        return DEFESA, -2 if base[0] == "L" else 2
    lado = {"L": -1, "R": 1}.get(sufixo, 0)
    if base in ("CD", "CB", "D"):
        return DEFESA, lado
    if base in ("DM", "CDM", "CM", "SW", "M"):
        return VOLANTE, lado
    if base in ("LM", "RM"):                   # no 4-2-3-1 da ESPN é a dupla de volantes
        return VOLANTE, -1 if base == "LM" else 1
    if base in ("AM", "CAM"):
        return MEIA, lado * 2
    if base in ("LW", "RW"):
        return MEIA, -2 if base == "LW" else 2
    if base in ("F", "CF", "ST", "LF", "RF", "S"):
        return ATAQUE, lado if base not in ("LF", "RF") else (-1 if base == "LF" else 1)
    return None


def atualizar(guardado, jogos, ler=_ler_json):
    """Completa {id: {"data", "titulares": {nome: sigla}}} com os jogos encerrados que faltam."""
    liga = {nome: chave for chave, nome in LIGAS.items()}
    recentes = sorted((j for j in jogos if j["estado"] == "post"), key=lambda j: j["data"], reverse=True)
    for jogo in recentes[:JOGOS_CONSIDERADOS]:
        if jogo["id"] in guardado:
            continue
        try:
            dados = ler(RESUMO.format(liga[jogo["campeonato"]], jogo["id"]))
            for time in dados.get("rosters", []):
                if str(time.get("team", {}).get("id")) != "874":
                    continue
                titulares = {p["athlete"]["displayName"]: p.get("position", {}).get("abbreviation", "")
                             for p in time.get("roster", []) if p.get("starter")}
                if len(titulares) == 11:
                    guardado[jogo["id"]] = {"data": jogo["data"], "titulares": titulares}
        except Exception:
            continue                    # tenta de novo na próxima atualização
    mantidos = sorted(guardado, key=lambda i: guardado[i]["data"], reverse=True)[:JOGOS_CONSIDERADOS]
    return {i: guardado[i] for i in mantidos}


def historico(guardado):
    """{nome: [(peso, linha, lado)]}"""
    saida = {}
    ordem = sorted(guardado.values(), key=lambda j: j["data"], reverse=True)
    for idade, jogo in enumerate(ordem):
        for nome, sigla in jogo["titulares"].items():
            onde = lugar(sigla)
            if onde:
                saida.setdefault(nome, []).append((PESO_DO_ANTERIOR ** idade, *onde))
    return saida


def _partes(nome):
    return chave_titulo(nome).replace("th", "t").split()      # "Matheuzinho" x "Mateuzinho"


def reconhecer(nome, conhecidos):
    """Nome da reportagem -> nome na ESPN, só quando não há dúvida."""
    procurado = _partes(nome)
    if not procurado:
        return None
    exatos = [c for c in conhecidos if _partes(c) == procurado]
    if exatos:
        return exatos[0]
    parecidos = [c for c in conhecidos if set(_partes(c)) <= set(procurado) or set(procurado) <= set(_partes(c))]
    if not parecidos:
        return None
    maior = max(len(set(_partes(c)) & set(procurado)) for c in parecidos)
    melhores = [c for c in parecidos if len(set(_partes(c)) & set(procurado)) == maior]
    return melhores[0] if len(melhores) == 1 else None


def funcao(registros, setor):
    """(linha, lado) habitual. `setor` é a posição na reportagem: 1 é a linha de defesa."""
    if setor == 1:
        registros = [r for r in registros if r[1] == DEFESA] or registros
    elif setor > 1:
        registros = [r for r in registros if r[1] != DEFESA] or registros
    pesos = {}
    for peso, linha, _ in registros:
        pesos[linha] = pesos.get(linha, 0) + peso
    linha = max(pesos, key=pesos.get)
    na_linha = [(peso, lado) for peso, l, lado in registros if l == linha]
    return linha, sum(p * lado for p, lado in na_linha) / sum(p for p, _ in na_linha)
