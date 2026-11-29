"""Placar e gols de matérias de jogo.

A IA extrai os gols da reportagem; o código confere os nomes e os minutos e CALCULA o placar a
partir da lista, para o placar nunca contradizer os gols mostrados.
"""
import re

from .texto import chave_titulo, normalizar

# matérias que mudam durante o jogo: são relidas a cada atualização
MATERIA_VIVA = re.compile(r"veja (os )?gols?\b|todos os gols|\bplacar\b|ao vivo|tempo real|siga (os lances|o jogo)|"
                          r"minuto a minuto|lance a lance")
TEM_PLACAR = re.compile(MATERIA_VIVA.pattern + r"|golei[am]|\bvence(m)?\b|\bempata(m)?\b|\bvira sobre\b|\bbate\b")
MAX_GOLS = 15
MAX_LANCE = 170

NUMEROS = {palavra: valor for valor, palavra in enumerate(
    "zero um dois tres quatro cinco seis sete oito nove dez onze doze treze quatorze quinze dezesseis "
    "dezessete dezoito dezenove vinte".split())}
NUMEROS.update({"uma": 1, "duas": 2, "catorze": 14, "trinta": 30, "quarenta": 40})


def materia_viva(titulo):
    return bool(MATERIA_VIVA.search(normalizar(titulo)))


def pede_placar(titulo):
    return bool(TEM_PLACAR.search(normalizar(titulo)))


def _valores_citados(texto):
    t = normalizar(texto)
    return {int(d) for d in re.findall(r"\d+", t)} | {NUMEROS[p] for p in re.findall(r"[a-z]+", t) if p in NUMEROS}


def _minuto(bruto, texto, anterior):
    """Devolve o minuto só se a reportagem o sustentar (inclusive 'cinco minutos depois')."""
    bruto = " ".join(str(bruto or "").split()).lower().rstrip("'’ ")
    if "acr" in normalizar(bruto):
        return "acréscimos" if "acrescimo" in normalizar(texto) else ""
    achado = re.fullmatch(r"(\d{1,3})(?:\+(\d{1,2}))?(?:\s*(?:min|minutos?))?", bruto)
    if not achado:
        return ""
    valor = int(achado.group(1))
    citados = _valores_citados(texto)
    depois = {NUMEROS.get(x, int(x) if x.isdigit() else -999)
              for x in re.findall(r"([a-z]+|\d+) minutos? depois", normalizar(texto))}
    if valor in citados or (anterior is not None and valor - anterior in depois):
        return f"{valor}'" + (f"+{achado.group(2)}" if achado.group(2) else "")
    return ""


def _citado(nome, fonte):
    partes = [p for p in chave_titulo(nome).split() if len(p) >= 3]
    return bool(partes) and any(f" {p} " in fonte for p in partes)


def validar(resposta, texto, titulo=""):
    """Devolve {"mandante", "visitante", "gols": [...]} ou {} se algo não conferir."""
    mandante = " ".join(str(resposta.get("mandante", "")).split())[:40]
    visitante = " ".join(str(resposta.get("visitante", "")).split())[:40]
    itens = resposta.get("gols") or []
    fonte = " " + chave_titulo(titulo + " " + texto) + " "
    if not itens or len(itens) > MAX_GOLS or chave_titulo(mandante) == chave_titulo(visitante) \
            or not (_citado(mandante, fonte) and _citado(visitante, fonte)):
        return {}
    gols, anterior = [], None
    for item in itens:
        jogador = " ".join(str(item.get("jogador", "")).split())[:50]
        time = " ".join(str(item.get("time", "")).split())
        lado = ("mandante" if chave_titulo(time) == chave_titulo(mandante)
                else "visitante" if chave_titulo(time) == chave_titulo(visitante) else "")
        if not lado or not _citado(jogador, fonte):
            return {}          # um gol duvidoso invalida o placar inteiro: melhor não mostrar
        minuto = _minuto(item.get("minuto"), texto, anterior)
        if minuto[:1].isdigit():
            anterior = int(re.match(r"\d+", minuto).group(0))
        lance = " ".join(str(item.get("lance", "")).split())
        gols.append({"minuto": minuto, "jogador": jogador, "lado": lado, "contra": bool(item.get("contra")),
                     "lance": lance if len(lance) <= MAX_LANCE else ""})
    if len({(g["jogador"], g["minuto"], g["lance"]) for g in gols}) != len(gols):
        return {}              # o mesmo gol contado duas vezes
    return {"mandante": mandante, "visitante": visitante, "gols": gols}


def placar(dados):
    return tuple(sum(g["lado"] == lado for g in dados["gols"]) for lado in ("mandante", "visitante"))
