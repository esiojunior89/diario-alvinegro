"""Manchete dos jogos do futebol masculino profissional. Vale acima da pontuação normal.

1º) com o jogo em andamento: a cobertura ao vivo da partida;
2º) depois do jogo, por HORAS_DE_POS_JOGO: o pós-jogo (primeiro o que conta o resultado).
Sem jogo nessas situações, ou sem matéria sobre ele, a capa segue a pontuação de sempre.
"""
import re

from .agenda import AGENDA, LIGAS, OUTRO_TIME, _horario, _jogo, _ler_json
from .texto import chave_titulo

HORAS_DE_POS_JOGO = 12                 # contadas a partir do fim do jogo
DURACAO = 2 * 3600                     # do apito inicial ao final, com intervalo
FIM_MINIMO = 105 * 60                  # texto de pós-jogo não sai antes disso
ESPERA_DO_AO_VIVO = 48 * 3600          # antecedência para deixar pronta a capa do ao vivo

# os padrões comparam com chave_titulo (minúsculas, sem acento nem pontuação)
COBERTURA = re.compile(r"\b(tempo real|minuto a minuto|lance a lance|veja (os )?gols?|placar|siga)\b")
AO_VIVO = re.compile(r"\bao vivo\b")
ANTES = re.compile(r"\b(onde assistir|que horas|horario|escalac\w+|escala|provaveis?|relacionados?|palpites?|"
                   r"arbitr\w+|ingressos?|pre jogo|desfalques?|vai enfrentar|se prepara)\b")
# acompanham o resultado, mas não são a matéria que conta o jogo
COMPLEMENTO = re.compile(r"\b(ficha tecnica|atuacoes|notas|melhores momentos|veja os gols|tabela)\b")
RESULTADO = re.compile(r"\b(venc\w+|vitoria|perd[ei]\w*|derrot\w+|empat\w+|golei\w+|bate|vira|virada|supera\w*|"
                       r"triunf\w+|resultado|\d{1,2} (x|a) \d{1,2})\b")


def jogos_do_clube(ler=_ler_json):
    """Jogos recentes, em andamento e futuros, com a situação de cada um."""
    peso, jogos = {"pre": 0, "in": 1, "post": 2}, {}
    for liga in LIGAS:
        for sufixo in ("?fixture=true", ""):     # agenda futura e resultados vêm separados
            try:
                eventos = ler(AGENDA.format(liga).split("?")[0] + sufixo).get("events", [])
                for evento in eventos:
                    estado = ((evento["competitions"][0].get("status") or {}).get("type") or {}).get("state", "")
                    if estado not in peso:
                        continue
                    jogo = {**_jogo(evento, liga), "estado": estado}
                    anterior = jogos.get(jogo["id"])
                    if not anterior or peso[estado] > peso[anterior["estado"]]:
                        jogos[jogo["id"]] = jogo
            except Exception:
                continue
    return list(jogos.values())


def momento(jogos, agora):
    """("ao_vivo" | "pos_jogo" | "antes", jogo) ou ("", None)."""
    rolando = [j for j in jogos if j["estado"] == "in"]
    if rolando:
        return "ao_vivo", max(rolando, key=lambda j: _horario(j["data"]))
    encerrados = [j for j in jogos if j["estado"] == "post"
                  and 0 <= agora - _horario(j["data"]) <= DURACAO + HORAS_DE_POS_JOGO * 3600]
    if encerrados:
        return "pos_jogo", max(encerrados, key=lambda j: _horario(j["data"]))
    proximos = [j for j in jogos if j["estado"] == "pre"
                and -3 * 3600 <= _horario(j["data"]) - agora <= ESPERA_DO_AO_VIVO]
    if proximos:
        return "antes", min(proximos, key=lambda j: _horario(j["data"]))
    return "", None


def envelhecer(guardados, agora):
    """Sem resposta da ESPN: um jogo guardado como 'em andamento' não fica ao vivo para sempre."""
    return [{**j, "estado": "post"} if j["estado"] == "in" and agora - _horario(j["data"]) > 3 * 3600 else j
            for j in guardados]


def _textos_do_jogo(materia, jogo):
    """Textos da matéria que falam desta partida do time masculino (adversário no título)."""
    adversario = f" {chave_titulo(jogo['adversario'])} "
    achados = []
    for n in (materia.principal, *materia.adicionais):
        titulo = f" {chave_titulo(n.titulo)} "
        clube = " " + chave_titulo(n.titulo + " " + n.resumo) + " "
        if (adversario in titulo and (" corinthians " in clube or " timao " in clube)
                and not OUTRO_TIME.search(chave_titulo(n.titulo + " " + n.url))):
            achados.append(n)
    return achados


def _niveis(materia, jogo, situacao):
    """Nível de prioridade da matéria na situação (0 é o melhor) ou None."""
    inicio, melhor = _horario(jogo["data"]), None
    for n in _textos_do_jogo(materia, jogo):
        titulo, quando, nivel = chave_titulo(n.titulo), n.publicado - inicio, None
        cobertura = COBERTURA.search(titulo) or (AO_VIVO.search(titulo) and "onde assistir" not in titulo)
        if situacao == "ao_vivo":
            if cobertura and -8 * 3600 <= quando <= 3 * 3600:
                nivel = 0                       # a página de acompanhamento da partida
            elif 0 <= quando <= 3 * 3600:
                nivel = 1                       # outra notícia saída durante o jogo
        elif FIM_MINIMO <= quando <= DURACAO + HORAS_DE_POS_JOGO * 3600 and not ANTES.search(titulo) \
                and not AO_VIVO.search(titulo):
            nivel = 0 if RESULTADO.search(titulo) and not COMPLEMENTO.search(titulo) else 1
        if nivel is not None and (melhor is None or nivel < melhor):
            melhor = nivel
    return melhor


def escolher(materias, jogo, situacao):
    """A matéria que vira manchete: melhor nível e, dentro dele, maior pontuação. Exige foto."""
    candidatas = []
    for m in materias:
        if m.editoria in ("opiniao", "feminino", "base") or not m.imagem:
            continue
        nivel = _niveis(m, jogo, situacao)
        if nivel is not None:
            candidatas.append((nivel, -m.importancia, len(candidatas), m))
    return min(candidatas)[3] if candidatas else None


def definir(materias, jogos, agora):
    """(manchete obrigatória ou None, (matéria, id do jogo) para o ao vivo ou None, explicação)."""
    situacao, jogo = momento(jogos, agora)
    if not jogo:
        return None, None, "sem jogo em andamento ou recente: vale a pontuação"
    partida = f"{jogo['mandante']['nome']} x {jogo['visitante']['nome']}"
    ao_vivo = escolher(materias, jogo, "ao_vivo")
    reserva = (ao_vivo, jogo["id"]) if ao_vivo and situacao in ("antes", "ao_vivo") else None
    if situacao == "antes":
        return None, reserva, f"{partida} ainda não começou: capa do ao vivo {'pronta' if reserva else 'sem matéria'}"
    escolhida = ao_vivo if situacao == "ao_vivo" else escolher(materias, jogo, "pos_jogo")
    rotulo = "ao vivo" if situacao == "ao_vivo" else "pós-jogo"
    return escolhida, reserva, (f"{rotulo} de {partida}: " + (escolhida.principal.titulo if escolhida
                                                               else "sem matéria com foto; vale a pontuação"))
