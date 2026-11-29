"""Desenha a escalação num campinho, a partir do texto publicado pelo veículo (sem IA).

No formato usado pela imprensa, ';' separa os setores (goleiro, defesa, meio, ataque) e, dentro
de cada setor, os jogadores vêm da DIREITA para a ESQUERDA. As posições são, portanto, aproximadas.
"""
import re
from html import escape

Y_DO_GOLEIRO, Y_DO_ATAQUE = 90.0, 11.0      # % a partir do topo; o time ataca para cima
X_POR_QUANTIDADE = {1: (50,), 2: (33, 67), 3: (18, 50, 82), 4: (12.5, 37.5, 62.5, 87.5),
                    5: (10, 30, 50, 70, 90)}


def _jogadores(setor):
    """Separa por vírgula e " e ", sem mexer no que está entre parênteses."""
    partes, atual, nivel, i = [], "", 0, 0
    while i < len(setor):
        c = setor[i]
        nivel += (c == "(") - (c == ")")
        if nivel == 0 and c == ",":
            partes.append(atual)
            atual, i = "", i + 1
        elif nivel == 0 and setor.startswith(" e ", i):
            partes.append(atual)
            atual, i = "", i + 3
        else:
            atual, i = atual + c, i + 1
    return [p.strip(" .") for p in (*partes, atual) if p.strip(" .")]


def _nome_e_alternativa(texto):
    """'Yuri Alberto (Memphis Depay)' -> ('Yuri Alberto', '(Memphis Depay)'), como está na fonte."""
    achado = re.match(r"(.+?)\s*((?:\(.*\)|\bou\b.*))$", texto)
    return (achado.group(1), achado.group(2)) if achado else (texto, "")


def montar(time):
    """Lista de setores [[(nome, alternativa)]] ou None se não der para desenhar com segurança."""
    setores = [[_nome_e_alternativa(j) for j in _jogadores(s)] for s in (time or "").split(";")]
    if (not 3 <= len(setores) <= 6 or len(setores[0]) != 1 or sum(map(len, setores)) != 11
            or any(not 1 <= len(s) <= 5 for s in setores)):
        return None
    return setores


def posicoes(setores):
    """[(nome, alternativa, x%, y%)]"""
    passo = (Y_DO_GOLEIRO - Y_DO_ATAQUE) / (len(setores) - 1)
    saida = []
    for linha, setor in enumerate(setores):
        xs = X_POR_QUANTIDADE[len(setor)]
        for indice, (nome, alternativa) in enumerate(setor):
            x = xs[len(setor) - 1 - indice]          # o primeiro citado fica à direita
            y = Y_DO_GOLEIRO - passo * linha
            na_ponta = len(setor) >= 3 and indice in (0, len(setor) - 1)
            if na_ponta:                             # laterais avançam; pontas recuam um pouco
                y += 3 if linha == len(setores) - 1 else -3
            saida.append((nome, alternativa, x, round(y, 1)))
    return saida


GRAMADO = ('<svg class="gramado" viewBox="0 0 300 400" preserveAspectRatio="none" aria-hidden="true">'
           '<rect x="8" y="8" width="284" height="384"/><path d="M8 200H292"/>'
           '<circle cx="150" cy="200" r="42"/><circle cx="150" cy="200" r="2"/>'
           '<path d="M70 8v58h160V8M115 8v22h70V8M70 392v-58h160v58M115 392v-22h70v22"/>'
           '<path d="M122 66q28 22 56 0M122 334q28-22 56 0"/></svg>')


def desenhar(time):
    """HTML do campinho, ou '' quando o texto não permite posicionar os 11."""
    setores = montar(time)
    if not setores:
        return ""
    jogadores = "".join(
        f'<li style="left:{x}%;top:{y}%"><i></i><b>{escape(nome)}</b>'
        + (f"<small>{escape(alternativa)}</small>" if alternativa else "") + "</li>"
        for nome, alternativa, x, y in posicoes(setores))
    return (f'<div class="campinho">{GRAMADO}<ul aria-label="{escape("Escalação: " + time)}">{jogadores}</ul></div>')
