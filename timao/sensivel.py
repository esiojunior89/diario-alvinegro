"""Notícias de polícia, violência e acusações envolvem pessoas reais: um resumo ou uma frase
fora de contexto pode prejudicar alguém. Nelas o site mostra só o título e as fontes."""
import re

from .texto import normalizar

# no título já basta
NO_TITULO = re.compile(
    r"\b(pres[oa]s?|detid[oa]s?|prisao|agress\w+|agredi\w*|policia\w*|delegacia|acusad[oa]s?|acusacao|"
    r"racismo|racista|injuria|enforc\w+|morre\w*|morreu|morte|assassin\w+|machucad[oa]|ameaca de morte|"
    r"boletim de ocorrencia|violencia|estupro|assedio|abuso|importunacao|homicidio|feminicidio)\b")
# em qualquer parte do texto: termos que quase só aparecem em casos graves
EM_QUALQUER_PARTE = re.compile(
    r"boletim de ocorrencia|violencia domestica|\bestupro|abuso sexual|assedio sexual|importunacao sexual|"
    r"\bhomicidio|feminicidio|(preso|detido) em flagrante|tentativa de enforcamento|lesao corporal")


def no_titulo(titulo):
    t = normalizar(titulo or "")
    return bool(NO_TITULO.search(t) or EM_QUALQUER_PARTE.search(t))


def no_texto(texto):
    return bool(EM_QUALQUER_PARTE.search(normalizar(texto or "")))


def materia_sensivel(m):
    noticias = (m.principal, *m.adicionais)
    return any(no_titulo(n.titulo) or no_texto(n.resumo) for n in noticias)
