"""Identificação de notícia repetida, em camadas.

  0. Vetos         — o que NUNCA pode ser junto (modalidade, adversário, placar, tipo, janela de tempo)
  1. Mesmo link    — URL canônica idêntica
  2. Mesmo título  — título idêntico ou quase idêntico
  3. Mesmo evento  — assinatura do fato (guia/tempo real do mesmo jogo; mesmo anúncio sobre a mesma pessoa)
  4. Mesma fala    — a mesma declaração entre aspas
     Mesma pauta   — mesma foto, assunto e texto, com outra redação
  5. Semelhança    — TF-IDF das palavras + nomes próprios em comum
  6. Juiz de IA    — opcional, só para os casos duvidosos (ver juiz_ia.py)

Na dúvida, NÃO junta: repetir uma notícia é um erro menor que esconder outra.
"""
import math
import re
import urllib.parse
from collections import Counter
from dataclasses import dataclass, field

from . import facetas as fc
from .texto import chave_titulo, jaccard, normalizar, termos, trigramas

HORA = 3600

# Limiares da camada 5 (calibrados com manchetes reais; ver tests/).
LIMIAR_JUNTA = 0.50
LIMIAR_JUNTA_COM_NOMES = 0.40   # quando há 2+ nomes próprios em comum
LIMIAR_DUVIDA = 0.22            # abaixo disso nem a IA é consultada
MESMO_VEICULO = 0.62            # semelhança mínima de título entre textos do mesmo veículo
TEXTO_MESMA_PAUTA = 0.50
PISO_SEMENTE = 0.20             # anti-efeito-cascata: precisa parecer com a notícia principal

PARAMETROS_DE_RASTREIO = ("utm_", "fbclid", "gclid", "ref", "origin", "oc", "cmpid", "amp", "output")


def chave_foto(url):
    """A mesma foto mesmo com tamanhos diferentes ou reenvio (foto.png, foto-1-300x238.png)."""
    if not url:
        return ""
    caminho = urllib.parse.urlsplit(url).path.lower()
    base, _, extensao = caminho.rpartition(".")
    base = re.sub(r"-\d{2,4}x\d{2,4}$", "", base)
    base = re.sub(r"-[1-9]$", "", base)
    return base + "." + extensao


def url_canonica(url):
    p = urllib.parse.urlsplit(url)
    host = (p.hostname or "").lower()
    for prefixo in ("www.", "m.", "amp."):
        host = host.removeprefix(prefixo)
    caminho = p.path.rstrip("/").removesuffix("/amp") or "/"
    consulta = urllib.parse.urlencode(sorted(
        (k, v) for k, v in urllib.parse.parse_qsl(p.query)
        if not k.lower().startswith(PARAMETROS_DE_RASTREIO)))
    return host + caminho + ("?" + consulta if consulta else "")


@dataclass(eq=False)
class Analise:
    noticia: object
    url: str
    chave: str
    trigramas: set
    termos_titulo: Counter
    termos_texto: Counter
    modalidade: str
    tipo: str
    clubes: frozenset
    placar: tuple
    nomes_titulo: frozenset
    nomes: frozenset
    aspas: frozenset
    evento: str
    foco: str
    escalacao: bool
    foto: str
    resultado: bool = False    # noticia como terminou um jogo do Corinthians
    avaliacao: bool = False    # notas e atuações
    futuro: bool = False       # título de antes do jogo


def analisar(n):
    tipo = fc.tipo(n)
    lead = n.resumo[:300]
    clubes = fc.clubes_citados(n.titulo)
    if not clubes and tipo in ("guia", "aovivo"):
        clubes = fc.clubes_citados(lead)
    nomes_titulo = fc.nomes(n.titulo)
    return Analise(
        noticia=n, url=url_canonica(n.url), chave=chave_titulo(n.titulo),
        trigramas=trigramas(n.titulo),
        termos_titulo=Counter(termos(n.titulo)),
        termos_texto=Counter(termos(n.titulo) + termos(lead)),
        modalidade=fc.modalidade(n), tipo=tipo, clubes=clubes, placar=fc.placar(n.titulo),
        nomes_titulo=nomes_titulo, nomes=nomes_titulo | fc.nomes(lead),
        aspas=fc.aspas(n.titulo), evento=fc.evento(n.titulo, tipo), foco=fc.foco(n.titulo),
        foto=chave_foto(n.imagem),
        escalacao=bool(re.search(r"escalac|provavel time", normalizar(n.titulo))),
        resultado=bool(len(clubes) == 1 and fc.conta_o_resultado(n.titulo)
                       and re.search(r"corinthians|\btimao\b", normalizar(n.titulo + " " + lead))),
        avaliacao=fc.eh_avaliacao(n.titulo),
        futuro=fc.olha_para_a_frente(n.titulo),
    )


class Pesos:
    """IDF: palavra rara (um sobrenome) pesa muito mais que palavra comum ("Brasileirão")."""

    def __init__(self, analises):
        self.total = len(analises) or 1
        self.frequencia = Counter()
        for a in analises:
            self.frequencia.update(a.termos_texto.keys())

    def idf(self, termo):
        return math.log((self.total + 1) / (self.frequencia[termo] + 1)) + 1

    def cosseno(self, a, b):
        comuns = a.keys() & b.keys()
        if not comuns:
            return 0.0
        peso = lambda v, t: min(v[t], 2) * self.idf(t)
        escalar = sum(peso(a, t) * peso(b, t) for t in comuns)
        normas = math.sqrt(sum(peso(a, t) ** 2 for t in a)) * math.sqrt(sum(peso(b, t) ** 2 for t in b))
        return escalar / normas


# ---------------------------------------------------------------- camada 0: vetos

TIPOS_ISOLADOS = {"guia", "aovivo", "palpite", "perfil", "contas", "opiniao", "agenda", "explicador"}


def mesmo_resultado(a, b):
    """Um time joga no máximo uma vez por dia: dois relatos do resultado contra o mesmo adversário."""
    return (a.resultado and b.resultado and a.clubes == b.clubes
            and abs(a.noticia.publicado - b.noticia.publicado) <= 14 * HORA)


def veto(a, b):
    """Retorna o motivo que proíbe a junção, ou None."""
    intervalo = abs(a.noticia.publicado - b.noticia.publicado)
    if intervalo > 48 * HORA:
        return "intervalo de tempo"
    if a.modalidade != b.modalidade:
        return "modalidade"
    if a.tipo != b.tipo and (a.tipo in TIPOS_ISOLADOS or b.tipo in TIPOS_ISOLADOS):
        return "tipo de matéria"
    if a.clubes and b.clubes and not a.clubes & b.clubes:
        return "adversário"
    if a.placar and b.placar and a.placar != b.placar:
        return "placar"
    if a.avaliacao != b.avaliacao:
        return "notas e atuações"
    if (a.resultado and b.futuro) or (b.resultado and a.futuro):
        return "antes x depois do jogo"
    if a.tipo in ("noticia", "escalacao") and b.tipo in ("noticia", "escalacao") and a.foco != b.foco \
            and not mesmo_resultado(a, b):   # "Grêmio perde para o Corinthians" conta o mesmo jogo
        return "time em foco"
    return None


# ---------------------------------------------------------------- camadas 1 a 5

def comparar(a, b, pesos):
    """Retorna (pontuação 0..1, camada que explica). Pontuação >= LIMIAR_JUNTA junta."""
    if a.url == b.url:
        return 1.0, "mesmo link"
    if veto(a, b):
        return 0.0, "veto"
    intervalo = abs(a.noticia.publicado - b.noticia.publicado)
    mesmo_veiculo = a.noticia.veiculo == b.noticia.veiculo

    if a.chave == b.chave:
        return 0.99, "mesmo título"
    parecidos = jaccard(a.trigramas, b.trigramas)
    if parecidos >= 0.72:
        return 0.95, "título quase idêntico"

    # Colunas de opinião são textos autorais: só o mesmo título as une.
    if a.tipo == "opiniao":
        return 0.0, "opinião"

    # "mesma pauta" mantém à vista os dois links quando são do mesmo veículo
    if a.tipo == b.tipo == "noticia" and mesmo_resultado(a, b):
        return 0.87, "mesma pauta: resultado do mesmo jogo"

    if a.tipo in ("guia", "aovivo") and a.tipo == b.tipo:
        if a.clubes & b.clubes and intervalo <= 40 * HORA:
            return 0.92, "mesmo evento: cobertura do mesmo jogo"
        # um time joga no máximo uma vez por dia: vale para "jogo do Corinthians hoje"
        sem_adversario = [x for x in (a, b) if not x.clubes]
        if sem_adversario and intervalo <= 14 * HORA and all(
                re.search(r"jogo do corinthians|corinthians (joga )?hoje", normalizar(x.noticia.titulo))
                for x in sem_adversario):
            return 0.85, "mesmo evento: cobertura do jogo do dia"

    if a.escalacao and b.escalacao and a.clubes & b.clubes and intervalo <= 30 * HORA \
            and a.tipo == b.tipo == "escalacao" and not mesmo_veiculo:
        return 0.82, "mesmo evento: provável escalação"

    if intervalo <= 30 * HORA and a.clubes & b.clubes and not mesmo_veiculo \
            and all("relacionados" in x.chave.split() for x in (a, b)):
        return 0.82, "mesmo evento: lista de relacionados"

    if a.evento and a.evento == b.evento and intervalo <= 36 * HORA:
        if a.nomes & b.nomes:
            return 0.90, f"mesmo evento: {a.evento}"

    for x in a.aspas:
        for y in b.aspas:
            if intervalo <= 36 * HORA and (x in y or y in x):
                return 0.88, "mesma declaração"

    titulo = pesos.cosseno(a.termos_titulo, b.termos_titulo)
    texto = pesos.cosseno(a.termos_texto, b.termos_texto)
    # mesma pauta com outra redação: foto, assunto E texto precisam coincidir ao mesmo tempo
    # (a foto sozinha não basta: veículos reaproveitam imagens de arquivo)
    if (a.foto and a.foto == b.foto and a.tipo == b.tipo and intervalo <= 36 * HORA
            and texto >= TEXTO_MESMA_PAUTA
            and len(a.termos_titulo.keys() & b.termos_titulo.keys()) >= 2):
        return 0.86, "mesma pauta: mesma foto, assunto e texto"
    # quando um dos lados não tem resumo (Google News), vale o título
    tem_resumos = a.noticia.resumo and b.noticia.resumo
    pontos = 0.6 * titulo + 0.4 * texto if tem_resumos else titulo
    comuns = a.nomes_titulo & b.nomes_titulo
    pontos += min(len(comuns), 2) * 0.05
    if a.tipo == b.tipo and a.tipo in ("palpite", "contas") and a.clubes & b.clubes:
        pontos += 0.15
    if a.tipo == b.tipo == "perfil" and comuns:
        pontos += 0.30
    if a.tipo == b.tipo == "explicador" and not mesmo_veiculo:
        pontos += 0.10
    if intervalo > 20 * HORA:
        pontos -= 0.06
    # sem nenhuma palavra rara em comum no título, não há prova suficiente
    if len(a.termos_titulo.keys() & b.termos_titulo.keys()) < 2:
        pontos = min(pontos, LIMIAR_JUNTA - 0.05)
    # nomes diferentes nos dois títulos = provavelmente personagens diferentes
    if a.nomes_titulo and b.nomes_titulo and not (a.nomes_titulo & b.nomes) \
            and not (b.nomes_titulo & a.nomes):
        pontos -= 0.12
    pontos = max(0.0, min(pontos, 0.89))
    # um fato anunciado não absorve os desdobramentos dele só por semelhança de texto
    if bool(a.evento) != bool(b.evento):
        return min(pontos, LIMIAR_JUNTA - 0.01), "anúncio x desdobramento"
    # o mesmo veículo publica desdobramentos, não repete a si mesmo com outras palavras
    if mesmo_veiculo and parecidos < MESMO_VEICULO:
        return min(pontos, LIMIAR_DUVIDA - 0.01), "mesmo veículo"
    if pontos >= LIMIAR_JUNTA_COM_NOMES and len(a.nomes & b.nomes) >= 2 and titulo >= 0.30:
        return max(pontos, LIMIAR_JUNTA), "semelhança + nomes em comum"
    return pontos, "semelhança de texto"


# ---------------------------------------------------------------- agrupamento

@dataclass(eq=False)
class Grupo:
    membros: list = field(default_factory=list)   # [(Analise, motivo)]

    @property
    def principal(self):
        return self.membros[0][0]


def prioridade(veiculos):
    """Ordem de quem vira a notícia principal."""
    def chave(a):
        n = a.noticia
        nota = veiculos[n.veiculo]["reputacao"]
        # tempo real, palpite e opinião não devem representar uma notícia
        return (-nota, n.via_google, not n.imagem, not n.resumo, n.publicado, a.url)
    return chave


def esconderia_desdobramento(a, grupo):
    """Cada veículo aparece uma vez por matéria. Se o grupo já tem um texto deste
    veículo e o novo é diferente, juntá-lo (via outro portal) o faria sumir do site."""
    do_mesmo = [m for m, _ in grupo.membros if m.noticia.veiculo == a.noticia.veiculo]
    return bool(do_mesmo) and all(jaccard(a.trigramas, m.trigramas) < MESMO_VEICULO for m in do_mesmo)


def agrupar(noticias, veiculos, vereditos=None):
    """Agrupa as notícias. Retorna (grupos, pares duvidosos para o juiz de IA).

    `vereditos` é {frozenset({url_a, url_b}): True/False} vindo da camada 6.
    """
    vereditos = vereditos or {}
    analises, vistas = [], {}
    for a in sorted((analisar(n) for n in noticias), key=prioridade(veiculos)):
        # o mesmo texto chega pelo feed e várias vezes pelo Google News: fica o melhor
        marca = (a.noticia.veiculo, a.chave)
        if marca not in vistas:
            vistas[marca] = a
            analises.append(a)
        else:  # vale a data de publicação mais antiga entre as cópias
            mantida = vistas[marca].noticia
            if 0 < mantida.publicado - a.noticia.publicado <= 24 * HORA:
                mantida.publicado = a.noticia.publicado
    pesos = Pesos(analises)
    grupos, duvidas = [], []

    for a in analises:
        melhor, melhor_pontos, melhor_motivo = None, 0.0, ""
        for g in grupos:
            semente = g.principal
            mesmo_link = any(a.url == m.url for m, _ in g.membros)
            if mesmo_link:
                melhor, melhor_pontos, melhor_motivo = g, 1.0, "mesmo link"
                break
            if veto(a, semente):
                continue
            pontos_semente, motivo = comparar(a, semente, pesos)
            pontos, razao = pontos_semente, motivo
            for membro, _ in g.membros[1:]:
                if veto(a, membro):
                    continue
                p, m = comparar(a, membro, pesos)
                forte = m.startswith(("mesmo", "mesma", "título"))
                if p > pontos and (forte or pontos_semente >= PISO_SEMENTE):
                    pontos, razao = p, m
            decidido = vereditos.get(frozenset((a.url, semente.url)))
            if decidido is True:
                pontos, razao = max(pontos, 0.80), "juiz de IA"
            elif decidido is False and pontos < 0.80:
                pontos = 0.0
            elif LIMIAR_DUVIDA <= pontos < LIMIAR_JUNTA:
                duvidas.append((pontos, a, semente))
            if razao.startswith(("semelhança", "juiz")) and esconderia_desdobramento(a, g):
                continue
            if pontos >= LIMIAR_JUNTA and pontos > melhor_pontos:
                melhor, melhor_pontos, melhor_motivo = g, pontos, razao
        if melhor:
            melhor.membros.append((a, f"{melhor_motivo} ({melhor_pontos:.2f})"))
        else:
            grupos.append(Grupo([(a, "principal")]))

    onde = {id(a): i for i, g in enumerate(grupos) for a, _ in g.membros}
    duvidas.sort(key=lambda d: -d[0])
    return grupos, [(a, b) for _, a, b in duvidas if onde[id(a)] != onde[id(b)]]
