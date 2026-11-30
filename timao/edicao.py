"""Transforma grupos em matérias ("mãe" + fontes adicionais) e define a hierarquia da capa."""
import math
from dataclasses import dataclass

from . import facetas as fc

PESO_DO_TIPO = {"noticia": 1.0, "escalacao": 0.9, "guia": 0.7, "aovivo": 0.75,
                "contas": 0.75, "perfil": 0.55, "opiniao": 0.45, "palpite": 0.3,
                "explicador": 0.6, "agenda": 0.4}


HORAS_AO_VIVO = 6
TIPOS_ANALITICOS = {"opiniao", "explicador", "perfil", "contas"}


@dataclass
class Materia:
    principal: object        # Noticia
    adicionais: list         # [Noticia], uma por veículo
    repetidas: int           # total de textos juntados
    editoria: str
    importancia: float
    atualizado: float
    imagem: str = ""
    credito_imagem: str = ""
    ao_vivo: bool = False    # cobertura em tempo real recente
    analitica: bool = False  # título em itálico negrito
    resumo_ia: tuple = ()    # (introdução, principal, encerramento), opcional
    escalacao: tuple = ()    # (rótulo, time completo, veículo)
    lista_ia: tuple = ()     # outras listas prometidas pelo título (rótulo, itens)
    fonte_resumo: str = ""   # veículo lido pela IA, se não for o principal
    aspas: tuple = ()        # ((fala, autor), ...) conferidas na reportagem
    jogo: dict = None        # placar e gols de matéria de jogo
    jogo_lido_em: float = 0
    notas: tuple = ()        # (veículo, ((nome, posição, nota), ...))
    trechos: tuple = ()      # frases-chave da matéria principal (sem custo)


def montar_materia(grupo, veiculos, agora):
    lider = grupo.principal
    n = lider.noticia
    adicionais, vistos = [], {n.veiculo}
    for analise, motivo in grupo.membros[1:]:
        outra = analise.noticia
        if outra.veiculo not in vistos or motivo.startswith("mesma pauta"):
            vistos.add(outra.veiculo)
            adicionais.append(outra)
    adicionais.sort(key=lambda o: -veiculos[o.veiculo]["reputacao"])

    primeira = min(a.noticia.publicado for a, _ in grupo.membros)
    ultima = max(a.noticia.publicado for a, _ in grupo.membros)
    # quantos veículos deram a história (ponderado pela reputação), com decaimento no tempo
    cobertura = sum(veiculos[v]["reputacao"] / 100 for v in vistos)
    frescor = math.exp(-max(agora - (primeira + ultima) / 2, 0) / (20 * 3600))
    importancia = ((cobertura ** 0.8) + veiculos[n.veiculo]["reputacao"] / 100) \
        * frescor * PESO_DO_TIPO[lider.tipo]

    imagem, credito = n.imagem, ""
    if not imagem:
        doadora = next((o for o in adicionais if o.imagem), None)
        if doadora:  # foto de outro veículo sempre sai com crédito
            imagem, credito = doadora.imagem, veiculos[doadora.veiculo]["nome"]
    return Materia(principal=n, adicionais=adicionais, repetidas=len(grupo.membros),
                   editoria=fc.editoria(n, lider.tipo, lider.modalidade),
                   importancia=importancia, atualizado=ultima,
                   imagem=imagem, credito_imagem=credito, analitica=lider.tipo in TIPOS_ANALITICOS,
                   # depois de algumas horas o jogo acabou: a etiqueta sai
                   ao_vivo=lider.tipo == "aovivo" and agora - ultima <= HORAS_AO_VIVO * 3600)


def montar_edicao(grupos, veiculos, agora, janela_horas):
    materias = [montar_materia(g, veiculos, agora) for g in grupos]
    materias = [m for m in materias if agora - m.atualizado <= janela_horas * 3600]
    return sorted(materias, key=lambda m: -m.importancia)
