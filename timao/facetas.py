"""Extrai o "DNA" de cada notícia: modalidade, tipo, adversário, placar, nomes, aspas e evento.

Essas facetas impedem junções erradas (ex.: masculino x feminino) e permitem
junções certas entre manchetes escritas de formas muito diferentes.
"""
import re

from .texto import PALAVRAS_DO_TEMA, PALAVRAS_VAZIAS, normalizar, sem_acentos

# ---------------------------------------------------------------- relevância

LIXO = r"corinthian[- ]casuals|\bcorintios\b|codigo promocional|cupom|bonus de aposta|aposta gratis"
PAGINA_DE_INDICE = (r"^(ultimas )?noticias (de|do|sobre o) corinthians\b|: ultimas noticias( -.*)?$"
                    r"|^corinthians:? (ultimas noticias|tudo sobre)\b|^tudo sobre o corinthians$")


def eh_relevante(n):
    titulo, resumo = normalizar(n.titulo), normalizar(n.resumo)
    if re.search(LIXO, titulo + " " + resumo) or re.search(PAGINA_DE_INDICE, titulo):
        return False
    if n.dedicado or n.via_google and re.search(r"corinthians|timao|corintian", titulo):
        return True
    if re.search(r"corinthians|\btimao\b", titulo):
        return True
    return len(re.findall(r"corinthians|\btimao\b", resumo)) >= 2


# ---------------------------------------------------------------- modalidade

def modalidade(n):
    texto = normalizar(n.titulo + " | " + " | ".join(n.categorias) + " | " + n.url)
    base = re.search(r"\bsub[ -]?(\d\d)\b|\bcopinha\b", texto)
    feminino = re.search(r"feminin|\bbrabas\b|copa paulista f\b|paulist(a|ao) f\b", texto)
    if re.search(r"basquete|\bnbb\b", texto):
        return "basquete"
    if "futsal" in texto:
        return "futsal"
    # "Remo" é também um clube: só é a modalidade quando o título fala do esporte
    if re.search(r"volei|handebol|natacao|\be-?sports\b|futebol americano|beach soccer|"
                 r"\b(no|do|de) remo\b(?! x\b)(?=.*\b(remador\w*|regata\w*|barco\w*|atleta\w*|modalidade)\b)|\bremador\w*|\bregata\b",
                 texto):
        return "outras"
    if base:
        idade = "sub" + (base.group(1) or "20")
        return idade + ("-fem" if feminino else "")
    if feminino:
        return "feminino"
    if re.search(r"categorias de base|\bda base\b", normalizar(n.titulo)):
        return "base"
    return "principal"


# ---------------------------------------------------------------- adversário

CLUBES = {
    "gremio": r"gremio", "palmeiras": r"palmeiras", "sao paulo": r"sao paulo fc|\bspfc\b|tricolor paulista",
    "santos": r"\bsantos\b(?! (anunci|marc|brilh))", "flamengo": r"flamengo", "fluminense": r"fluminense",
    "vasco": r"\bvasco\b", "botafogo": r"botafogo(?!-sp)", "internacional": r"\binter\b(?! (de milao|miami))|internacional(?! de)",
    "atletico-mg": r"atletico[- ]mg|atletico mineiro", "athletico-pr": r"athletico", "cruzeiro": r"cruzeiro",
    "bahia": r"\bbahia\b", "vitoria": r"\bec vitoria\b|x vitoria\b|vitoria x\b", "fortaleza": r"\bfortaleza\b",
    "ceara": r"\bceara\b", "sport": r"\bsport recife\b|x sport\b|sport x\b", "bragantino": r"bragantino",
    "mirassol": r"mirassol", "juventude": r"juventude", "coritiba": r"coritiba", "chapecoense": r"chapecoense",
    "remo": r"\bx remo\b|\bremo x\b", "goias": r"\bgoias\b", "ponte preta": r"ponte preta", "guarani": r"\bguarani\b",
    "sao bento": r"sao bento", "ferroviaria": r"ferroviaria", "novorizontino": r"novorizontino",
    "boca juniors": r"boca juniors", "river plate": r"river plate", "penarol": r"penarol", "racing": r"\bracing\b",
}

# "São Paulo" também é a cidade e o estado: só conta como clube num confronto.
SAO_PAULO_CONFRONTO = (r"(x|contra|diante do|enfrenta o|vence o|perde para o|empata com o) sao paulo\b"
                       r"|\bsao paulo x\b|\bo sao paulo\b")


def clubes_citados(texto):
    texto = normalizar(texto)
    achados = {nome for nome, padrao in CLUBES.items() if re.search(padrao, texto)}
    if re.search(SAO_PAULO_CONFRONTO, texto):
        achados.add("sao paulo")
    return frozenset(achados)


def foco(titulo):
    """Time sobre o qual a matéria fala: "escalação do Grêmio" não é a do Corinthians."""
    t = normalizar(titulo)
    for nome, padrao in CLUBES.items():
        if re.search(rf"(escalacao|relacionados|desfalques?|provavel time|treino|tecnico) d[oa] (?:{padrao})", t) \
                or re.match(rf"(?:{padrao})\b(?! x\b)(?! e corinthians)", t):
            return nome
    return "corinthians"


# ---------------------------------------------------------------- resultado de jogo

_VERBO_DE_RESULTADO = (r"\b(vence|venceu|perde|perdeu|empata|empatou|goleia|goleou|bate|bateu|supera|superou|"
                       r"derrota|derrotou|atropela|atropelou|domina|dominou)\b|^ficha tecnica\b.*\d ?x ?\d|\d ?x ?\d .*\bveja (os )?gols\b")
# textos que citam o resultado, mas contam outra coisa: continuam separados
_OUTRO_ANGULO = (r"\b(apos|depois|antes|diz|afirma|fala\w*|analisa\w*|elogia\w*|exalta\w*|celebra|comemora\w*|lamenta\w*|"
                 r"explica\w*|revela\w*|coletiva|golaco|video|lesao|sente|substituid\w*|torcida|"
                 r"publico|renda|arbitr\w*|memes|repercu\w*|tabela|classificacao|chances|precisa|busca|tenta|quer|pode|"
                 r"caso|turno|retrospecto|historico|relembre|ultima vez|palpite\w*|onde assistir|eleicao)\b")


def olha_para_a_frente(titulo):
    """Título de antes do jogo: não pode ficar junto do relato do resultado."""
    return bool(re.search(r"\b(pode|busca|tenta|precisa|quer|mira|enfrentar?|encara|escalad[oa]|escalacao|escalacoes|"
                          r"relacionados|onde assistir|veja tabela|palpites?|se prepara)\b", normalizar(titulo))) \
        and not conta_o_resultado(titulo)


def eh_avaliacao(titulo):
    """Notas e atuações dos jogadores."""
    return bool(re.search(r"\b(atuacoes|notas?)\b", normalizar(titulo)))


def conta_o_resultado(titulo):
    """O título noticia como o jogo terminou."""
    t = normalizar(titulo)
    return (bool(re.search(_VERBO_DE_RESULTADO, t)) and not re.search(_OUTRO_ANGULO, t)
            and not eh_avaliacao(titulo))


# ---------------------------------------------------------------- placar

def placar(texto):
    texto = normalizar(texto)
    achado = (re.search(r"\b(\d{1,2}) ?x ?(\d{1,2})\b", texto)
              or re.search(r"\b(?:por|de) (\d{1,2}) a (\d{1,2})\b(?! anos)", texto))
    return tuple(sorted((int(achado.group(1)), int(achado.group(2))))) if achado else None


# ---------------------------------------------------------------- tipo de matéria

def eh_opiniao(titulo, url):
    t, u = normalizar(titulo), url.lower()
    return bool(re.search(r"^(opiniao|coluna|analise)\b|\bopina\b|\banalisa:|: .*\banalisa$|\bvitor birner analisa", t)
                or re.search(r"/(opiniao|colunas?|colunistas?|blogs?)/", u)
                or re.match(r"^(juca kfouri|pvc|mauro cezar|milly lacombe|casagrande|perrone)\b", t))


def tipo(n):
    t = normalizar(n.titulo)
    if eh_opiniao(n.titulo, n.url):
        return "opiniao"
    if re.search(r"jogos (da .{0,12}rodada|de hoje)|jogos de .{0,20}(hoje|rodada)", t):
        return "agenda"
    if re.search(r"(onde|como) (assistir|vai passar|ver)|que horas|horario e |: horario|horario da partida|vai assistir|transmissao", t):
        return "guia"
    if re.search(r"\bpalpites?\b|\bodds\b|prognostico|inteligencia artificial|\bia (crava|preve|aponta)|simulador|supercomputador", t):
        return "palpite"
    if re.search(r"\bao vivo\b|tempo real|minuto a minuto|lance a lance", t):
        return "aovivo"
    if re.search(r"^(quem e|conheca|saiba quem)|: ?(conheca|saiba quem)|quem e .{0,60}(novo|eleito)|conheca (a )?trajetoria|(veja|conheca) os planos|os planos de \w+|promessas e polemicas", t):
        return "perfil"
    if re.search(r"o que (o )?.{0,40}precisa|\bas contas\b|chances de (queda|rebaixamento|cair)|quem pode cair|combinacoes", t):
        return "contas"
    if re.search(r"como funciona|^por que\b|quais (sao )?os proximos passos|^entenda\b", t):
        return "explicador"
    if re.search(r"escalacao|escalacoes|relacionados|provavel time|time titular", t):
        return "escalacao"
    return "noticia"


# ---------------------------------------------------------------- nomes próprios e aspas

_IGNORAR_NOMES = (PALAVRAS_VAZIAS | PALAVRAS_DO_TEMA | set(
    """brasileirao brasileiro campeonato copa paulista libertadores sul americana serie rodada
    neo quimica arena brasil presidente tecnico jogo futebol feminino masculino justica
    janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro
    conselho deliberativo trienio parque jorge ao vivo onde assistir escalacao escalacoes horario apos veja saiba entenda opiniao video""".split()))
_PALAVRAS_DE_CLUBE = {p for nome in CLUBES for p in re.findall(r"[a-z]+", nome)} | {"atletico", "athletico", "inter"}


def nomes(texto):
    """Nomes próprios (pessoas, principalmente), sem clubes nem termos genéricos."""
    achados = set()
    for frase in re.split(r"[.!?:;|]\s+|\s[-–—]\s", texto):
        palavras = re.findall(r"[A-Za-zÀ-ÿ]+", frase)
        for i, palavra in enumerate(palavras):
            if len(palavra) < 3 or not palavra[0].isupper():
                continue
            # a primeira palavra de uma frase é maiúscula por gramática;
            # só vale se a seguinte também for (ex.: "Memphis Depay")
            if i == 0 and not (len(palavras) > 1 and palavras[1][0].isupper()):
                continue
            base = sem_acentos(palavra).lower()
            if base not in _IGNORAR_NOMES and base not in _PALAVRAS_DE_CLUBE:
                achados.add(base)
    return frozenset(achados)


def aspas(texto):
    """Declarações entre aspas com 3+ palavras."""
    achados = set()
    for trecho in re.findall(r"""["“‘](.{12,200}?)["”’]|(?<!\w)'(.{12,200}?)'(?!\w)""", texto):
        frase = " ".join(re.findall(r"[a-z0-9]+", normalizar(trecho[0] or trecho[1])))
        if len(frase.split()) >= 3:
            achados.add(frase)
    return frozenset(achados)


# ---------------------------------------------------------------- evento

EVENTOS = {
    # só o anúncio do fato; repercussões ("presidente eleito diz...") não entram
    "eleicao": r"\be (o )?(novo )?presidente\b.*|\b(e )?eleito (o )?(novo )?(presidente)\b|\bvence (a )?eleicao\b|\belege .{0,50}presidente\b|\be eleito\b|\beleito .{0,30}ate 20\d\d",
    "demissao": r"\b(e )?demitido\b|\banuncia (a )?(demissao|saida)\b|\bdemite\b",
    "contratacao": r"\b(anuncia|oficializa|confirma) (a )?(contratacao|chegada|reforco)\b|\bassina (contrato )?com o corinthians\b",
    "renovacao": r"\b(anuncia|oficializa|confirma|assina) (a )?renovacao\b|\brenova (o )?(contrato )?(com o corinthians|ate)\b",
    "lesao": r"\b(sofre|tem constatada|confirma) .{0,25}lesao\b",
}


def evento(titulo, tipo_materia):
    if tipo_materia != "noticia" or aspas(titulo):
        return None
    t = normalizar(titulo)
    if re.search(r"presidente eleito|\b(diz|afirma|descarta|admite|garante|revela)\b.*\beleito\b", t) \
            and not re.search(r"\be eleito\b|\bvence\b|\belege\b", t):
        return None
    return next((nome for nome, padrao in EVENTOS.items() if re.search(padrao, t)), None)


# ---------------------------------------------------------------- editoria

def editoria(n, tipo_materia, modal):
    if tipo_materia == "opiniao":
        return "opiniao"
    if modal == "feminino":
        return "feminino"
    if modal != "principal":
        return "base"
    t = normalizar(n.titulo)
    if tipo_materia in ("guia", "aovivo", "escalacao", "contas", "palpite", "agenda"):
        return "futebol"
    if re.search(r"presiden|eleic|eleit|conselh|diretoria|divida|financ|justica|impeachment|chapa|socio|balanco|patrocin|janikian", t):
        return "clube"
    if re.search(r"mercado|contrata|reforco|renova|proposta|negocia|sondag|emprest|transferencia|interesse|assina", t):
        return "mercado"
    return "futebol"
