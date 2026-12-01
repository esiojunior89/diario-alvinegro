"""Desenha a escalação num campinho, a partir do texto publicado pelo veículo (sem IA).

No formato usado pela imprensa, ';' separa os setores (goleiro, defesa, meio, ataque). O lugar de
cada jogador vem das escalações recentes do time; sem esse histórico, vale a ordem do texto
(primeiro citado à direita), que é só uma aproximação.
"""
import re
from html import escape

from . import posicoes as historico_de_posicoes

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


Y_DA_LINHA = (90.0, 70.0, 50.0, 31.0, 11.0)     # goleiro, defesa, volantes, meias, ataque
MINIMO_RECONHECIDOS = 9


def posicoes_habituais(setores, historico):
    """Como `posicoes`, mas cada um onde costuma jogar. None se o histórico não bastar."""
    elenco, usados, reconhecidos, tambem_meia = [], set(), 0, {}
    for setor, jogadores in enumerate(setores):
        for ordem, (nome, alternativa) in enumerate(jogadores):
            achado = historico_de_posicoes.reconhecer(nome, [c for c in historico if c not in usados])
            por_dentro = experiencia = 0        # quanto já jogou pelo centro e no total
            if achado:
                usados.add(achado)
                reconhecidos += 1
                linha, lado = historico_de_posicoes.funcao(historico[achado], setor)
                na_funcao = [r for r in historico[achado] if r[1] == linha]
                experiencia = sum(r[0] for r in na_funcao)
                por_dentro = sum(r[0] for r in na_funcao if r[2] == 0)
                como_meia = [r for r in historico[achado] if r[1] == historico_de_posicoes.MEIA]
                if como_meia:                   # (quanto já jogou de meia, de que lado)
                    peso = sum(r[0] for r in como_meia)
                    tambem_meia[nome] = (peso, sum(r[0] * r[2] for r in como_meia) / peso)
            else:                               # novato: fica na linha que a reportagem indica
                linha = (0 if setor == 0 else 1 if setor == 1 else 4 if setor == len(setores) - 1 else 2)
                lado = 0
            elenco.append((linha, lado, -ordem, nome, alternativa, por_dentro, experiencia))
    if reconhecidos < MINIMO_RECONHECIDOS:
        return None
    linhas = {}
    for jogador in elenco:
        linhas.setdefault(jogador[0], []).append(jogador)
    # dois atacantes e um buraco entre os meias: recua quem também joga de meia
    meia, ataque = historico_de_posicoes.MEIA, historico_de_posicoes.ATAQUE
    candidatos = [j for j in linhas.get(ataque, []) if j[3] in tambem_meia]
    if len(linhas.get(ataque, [])) == 2 and len(linhas.get(meia, [])) == 2 and candidatos:
        recuado = max(candidatos, key=lambda j: tambem_meia[j[3]][0])
        linhas[ataque].remove(recuado)
        linhas[meia].append((meia, tambem_meia[recuado[3]][1], *recuado[2:]))
    if len(linhas.get(0, [])) != 1 or not 3 <= len(linhas.get(1, [])) <= 5 or any(len(x) > 5 for x in linhas.values()):
        return None                             # formação sem sentido: melhor não inventar
    saida = []
    for linha in sorted(linhas):
        # da esquerda para a direita; no mesmo lado, fica mais aberto quem tem mais jogos ali
        grupo = sorted(linhas[linha], key=lambda j: (j[1], j[6] if j[1] > 0 else -j[6], j[2]))
        do_meio = max(grupo, key=lambda j: j[5])
        if len(grupo) == 3 and do_meio[5] > 0:  # pelo centro fica quem mais joga por dentro
            lados = [j for j in grupo if j is not do_meio]
            grupo = [lados[0], do_meio, lados[1]]
        colunas = X_POR_QUANTIDADE[len(grupo)]
        if len(grupo) == 2 and grupo[0][1] <= -1.5 and grupo[1][1] >= 1.5:
            colunas = (18, 82)                  # dois jogadores de lado ficam abertos
        for indice, (x, (_, _, _, nome, alternativa, _, _)) in enumerate(zip(colunas, grupo)):
            y = Y_DA_LINHA[linha]
            if len(grupo) >= 3 and indice in (0, len(grupo) - 1):
                y += 3 if linha == 4 else -3
            saida.append((nome, alternativa, x, round(y, 1)))
    return saida


# marcações em escala: campo oficial de 68 x 105 m (10 unidades = 1 m), com margem para os gols
GRAMADO = (
    '<svg class="gramado" viewBox="0 0 740 1130" aria-hidden="true">'
    '<rect x="30" y="40" width="680" height="1050"/>'                       # linhas laterais e de fundo
    '<path d="M30 565H710"/><circle cx="370" cy="565" r="91.5"/>'            # meio-campo e círculo central
    '<path d="M168.4 40V205H571.6V40M168.4 1090V925H571.6V1090"/>'           # grandes áreas
    '<path d="M278.4 40V95H461.6V40M278.4 1090V1035H461.6V1090"/>'           # pequenas áreas
    '<path d="M296.9 205A91.5 91.5 0 0 0 443.1 205M296.9 925A91.5 91.5 0 0 1 443.1 925"/>'   # meias-luas
    '<path d="M30 54A14 14 0 0 0 44 40M696 40A14 14 0 0 0 710 54'
    'M44 1090A14 14 0 0 0 30 1076M710 1076A14 14 0 0 0 696 1090"/>'          # escanteios
    '<path d="M333.4 40V16H406.6V40M333.4 1090V1114H406.6V1090"/>'           # gols
    '<g class="marcas"><circle cx="370" cy="565" r="6"/><circle cx="370" cy="150" r="5"/>'
    '<circle cx="370" cy="980" r="5"/></g></svg>')                          # centro e marcas do pênalti


def desenhar(time, historico=None):
    """(HTML do campinho ou '' se não der para posicionar os 11, True se usou o histórico)."""
    setores = montar(time)
    if not setores:
        return "", False
    habituais = posicoes_habituais(setores, historico or {}) if historico else None
    jogadores = "".join(
        f'<li style="left:{x}%;top:{y}%"><i></i><b>{escape(nome)}</b>'
        + (f"<small>{escape(alternativa)}</small>" if alternativa else "") + "</li>"
        for nome, alternativa, x, y in habituais or posicoes(setores))
    return (f'<div class="campinho">{GRAMADO}<ul aria-label="{escape("Escalação: " + time)}">{jogadores}</ul></div>',
            bool(habituais))
