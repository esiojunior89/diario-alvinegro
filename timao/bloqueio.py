"""Deixa de fora o dia a dia do rival, sem perder o clássico nem notícias do Corinthians.

Um texto que cita um termo de config/fontes.json -> assuntos_bloqueados só passa se:
  - for sobre o CONFRONTO entre os dois (Corinthians x rival, dérbi, "vence o rival"...); ou
  - o assunto for o CORINTHIANS e o rival só for citado de passagem.
Citar o Corinthians não basta: festa, provocação e falas da diretoria do rival continuam fora.
"""
import re
import urllib.parse

from .texto import normalizar

NOS = r"(?:corinthians|timao)"
JOGO = (r"(?:enfrenta|encara|recebe|visita|vence|venceu|bate|bateu|goleia|goleou|perde para|perdeu para|"
        r"empata com|empatou com|elimina|eliminou|supera|superou|duela com|decide (?:\w+ ){0,3}contra|"
        r"joga contra|pega)")
# manchete sobre comemoração ou provocação não vira "notícia do Corinthians"
ZOEIRA = r"provoc|zoa|ironiz|\bfesta\b|comemor|celebr|titulo d[oe]|\btetra|\btri\b|\bpenta"


def _sem_aspas(titulo):
    """Um canto ou provocação entre aspas não faz do Corinthians o assunto."""
    return re.sub(r"""["“‘][^"”’]{6,}["”’]|(?<!\w)'[^']{6,}'(?!\w)""", " ", titulo)


def _texto_do_link(url):
    # em links as palavras vêm coladas por hífens: "corinthians-x-rival"
    return re.sub(r"[-_/+.]+", " ", urllib.parse.unquote(url or ""))


class Bloqueio:
    def __init__(self, termos):
        partes = [re.escape(normalizar(t)) for t in termos if t.strip()]
        self.padrao = self.confronto = self.passagem = None
        if not partes:
            return
        rival = r"(?<![a-z0-9])(?:" + "|".join(partes) + r")(?![a-z0-9])"
        artigo = r" (?:o |a )?(?:rival )?"
        self.padrao = re.compile(rival)
        self.confronto = re.compile("|".join((
            rf"{NOS}(?: feminino| sub[- ]?\d\d)? (?:x|vs?\.?) (?:o )?{rival}",
            rf"{rival}(?: feminino| sub[- ]?\d\d)? (?:x|vs?\.?) (?:o )?{NOS}",
            rf"{NOS} {JOGO}{artigo}{rival}",
            rf"{rival} {JOGO}{artigo}{NOS}",
            rf"{NOS} e {rival} (?:se enfrentam|duelam|decidem|fazem|empatam|jogam)",
            rf"{rival} e {NOS} (?:se enfrentam|duelam|decidem|fazem|empatam|jogam)",
            r"\b(?:derbi|derby)\b(?! campineiro)",
        )))
        # citações que não mudam o assunto da manchete
        self.passagem = re.compile(
            rf"\bex[- ](?:(?:jogador|tecnico|treinador|atacante|meia|volante|zagueiro|lateral|goleiro) )?"
            rf"(?:d[oa] )?{rival}"
            rf"|{NOS}, {rival}(?= e |, )")      # lista de clubes: "Corinthians, X e Santos"

    def cita(self, texto):
        return bool(self.padrao and self.padrao.search(normalizar(texto or "")))

    def _eh_confronto(self, texto):
        return bool(self.confronto and self.confronto.search(normalizar(texto or "")))

    def _somos_o_assunto(self, titulo):
        return bool(re.search(NOS, normalizar(_sem_aspas(titulo))))

    def titulo_do_rival(self, titulo):
        """A manchete é sobre o rival (e não sobre o clássico nem sobre nós)?"""
        if not self.cita(titulo) or self._eh_confronto(titulo):
            return False
        t = normalizar(_sem_aspas(titulo))
        resto = self.passagem.sub(" ", t)
        if not self.padrao.search(resto):            # só "ex-rival" ou lista de clubes
            return not re.search(NOS, t)
        comeca_conosco = re.match(rf"(?:o |a )?{NOS}\b", resto)
        return not (comeca_conosco and not re.search(ZOEIRA, resto))

    def barra(self, n):
        if self.titulo_do_rival(n.titulo):
            return True
        link = _texto_do_link(n.url)
        if not (self.cita(n.titulo) or self.cita(n.resumo) or self.cita(link)):
            return False
        if self._eh_confronto(n.titulo):
            return False
        if self._somos_o_assunto(n.titulo):
            return False
        # manchete neutra: só passa se o resumo ou o link mostrarem que é o confronto
        return not (self._eh_confronto(n.resumo) or self._eh_confronto(link))

    def foto_proibida(self, url):
        """Foto identificada pelo endereço como sendo só do rival."""
        link = _texto_do_link(url)
        return self.cita(link) and not (re.search(NOS, normalizar(link)) or self._eh_confronto(link))

    def limpar(self, grupos):
        """Devolve (grupos liberados, títulos removidos).

        Se a manchete de um veículo mostra que a história é do rival, caem todas as
        versões (inclusive as disfarçadas), a menos que a história seja o clássico.
        """
        liberados, removidos = [], []
        for g in grupos:
            titulos = [a.noticia.titulo for a, _ in g.membros]
            if any(map(self.titulo_do_rival, titulos)) and not any(map(self._eh_confronto, titulos)):
                removidos += titulos
                continue
            removidos += [a.noticia.titulo for a, _ in g.membros if self.barra(a.noticia)]
            g.membros = [(a, motivo) for a, motivo in g.membros if not self.barra(a.noticia)]
            if g.membros:
                for a, _ in g.membros:
                    if self.foto_proibida(a.noticia.imagem):
                        a.noticia.imagem = ""
                liberados.append(g)
        return liberados, removidos
