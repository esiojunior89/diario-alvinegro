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


def _trechos_do_jogador(jogador, texto, outros):
    """Frases que falam do jogador, mais a anterior quando ela não é sobre outro goleador."""
    partes = [s for s in re.split(r"(?<=[.!?])\s+|\n|(?=⚽)", texto) if s.strip()]
    nomes = [p for p in chave_titulo(jogador).split() if len(p) >= 3]
    cita = lambda trecho, lista: any(f" {x} " in f" {chave_titulo(trecho)} " for x in lista)
    de_outros = [p for o in outros for p in chave_titulo(o).split() if len(p) >= 3 and p not in nomes]
    achados = []
    for i, trecho in enumerate(partes):
        if cita(trecho, nomes):
            achados.append(trecho)
            if i and not trecho.lstrip().startswith("⚽") and not partes[i - 1].lstrip().startswith("⚽") \
                    and not cita(partes[i - 1], de_outros):
                achados.append(partes[i - 1])
    return " . ".join(achados)


def _minuto(bruto, texto, anterior, jogador="", outros=()):
    """Devolve o minuto só se o trecho sobre aquele jogador o sustentar (inclusive 'cinco minutos depois')."""
    bruto = " ".join(str(bruto or "").split()).lower().rstrip("'’ ")
    trecho = _trechos_do_jogador(jogador, texto, outros) if jogador else texto
    if "acr" in normalizar(bruto) and not re.match(r"\d", bruto):
        return "acréscimos" if "acrescimo" in normalizar(trecho) else ""
    achado = re.fullmatch(r"(\d{1,3})(?:\+(\d{1,2}))?\s*(?:['’]|min(?:utos?)?)?\s*(?:(?:do )?([12])\s*[ºo°]?\s*(?:t|tempo))?",
                          bruto)
    if not achado:
        return ""
    valor, tempo = int(achado.group(1)), achado.group(3)
    depois = {NUMEROS.get(x, int(x) if x.isdigit() else -999)
              for x in re.findall(r"([a-z]+|\d+) minutos? depois", normalizar(trecho))}
    if valor not in _valores_citados(trecho) and not (anterior is not None and valor - anterior in depois):
        return ""
    saida = f"{valor}'" + (f"+{achado.group(2)}" if achado.group(2) else "")
    if tempo and re.search(rf"\b{tempo}\s*[ºo°]?\s*(?:t\b|tempo)", normalizar(trecho.replace("º", "o"))):
        saida += f" {tempo}ºT"
    return saida


def resultado_informado(texto, titulo=""):
    """Placar escrito no título ou na abertura (ex.: 'venceu ... por 3 a 2'), ou None."""
    abertura = next((linha for linha in texto.split("\n") if linha.strip()), "")
    t = normalizar(titulo + " . " + abertura)
    achado = (re.search(r"\b(?:venc\w+|golei\w+|bat[eu]\w*|perd\w+|empat\w+)\b[^.]{0,130}?\b(?:por|em) "
                        r"(\d{1,2}) ?(?:a|x) ?(\d{1,2})\b", t)
              or re.search(r"\b(\d{1,2}) ?x ?(\d{1,2})\b", normalizar(titulo)))
    return tuple(sorted((int(achado.group(1)), int(achado.group(2))))) if achado else None


def _diminuiu_quem_perdia(gols, texto):
    """'Diminuir' e 'descontar' só fazem sentido para o time que estava atrás."""
    saldo = {"mandante": 0, "visitante": 0}
    for gol in gols:
        outro = "visitante" if gol["lado"] == "mandante" else "mandante"
        nome = chave_titulo(gol["jogador"]).split()[-1]
        frases_dele = [chave_titulo(s) for s in re.split(r"(?<=[.!?])\s+|\n", texto)]
        diz_que_diminuiu = re.search(r"\b(diminui|diminuiu|desconta|descontou)\b", normalizar(gol["lance"])) or any(
            re.search(rf"\b{nome} (diminui|diminuiu|desconta|descontou)\b", s) for s in frases_dele)
        if diz_que_diminuiu and saldo[gol["lado"]] >= saldo[outro]:
            return False
        saldo[gol["lado"]] += 1
    return True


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
        minuto = _minuto(item.get("minuto"), texto, anterior, jogador,
                         [str(x.get("jogador", "")) for x in itens])
        if minuto[:1].isdigit():
            anterior = int(re.match(r"\d+", minuto).group(0))
        lance = " ".join(str(item.get("lance", "")).split())
        gols.append({"minuto": minuto, "jogador": jogador, "lado": lado, "contra": bool(item.get("contra")),
                     "lance": lance if len(lance) <= MAX_LANCE else ""})
    if len({(g["jogador"], g["minuto"], g["lance"]) for g in gols}) != len(gols):
        return {}              # o mesmo gol contado duas vezes
    dados = {"mandante": mandante, "visitante": visitante, "gols": gols}
    informado = resultado_informado(texto, titulo)
    if informado and tuple(sorted(placar(dados))) != informado:
        return {}              # o placar calculado contradiz o resultado escrito na matéria
    if not _diminuiu_quem_perdia(gols, texto):
        return {}
    return dados


def placar(dados):
    return tuple(sum(g["lado"] == lado for g in dados["gols"]) for lado in ("mandante", "visitante"))
