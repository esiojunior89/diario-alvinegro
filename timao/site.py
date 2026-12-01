"""Gera a página no estilo de jornal."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from html import escape

from .campo import desenhar as desenhar_campo
from .gols import placar as calcular_placar
from .sinopse import juntar_pontos

BRASILIA = timezone(timedelta(hours=-3))
DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]
EDITORIAS = [("futebol", "Futebol"), ("clube", "Clube & Política"), ("mercado", "Mercado"),
             ("feminino", "Feminino"), ("base", "Base & Modalidades"), ("opiniao", "Opinião")]
NOMES_EDITORIAS = dict(EDITORIAS)
LIMITE_DA_ABERTURA = 320   # a reportagem completa pertence ao veículo de origem


def identificador(m):
    return hashlib.sha1(m.principal.url.encode()).hexdigest()[:12]


def encurtar(texto, limite):
    if len(texto) <= limite:
        return texto
    return texto[:limite].rsplit(" ", 1)[0].rstrip(" ,;:.–-") + "…"


def quando(instante, agora):
    minutos = int(max(agora - instante, 0) // 60)
    if minutos < 60:
        return f"há {max(minutos, 1)} min"
    if minutos < 24 * 60:
        return f"há {minutos // 60} h"
    return datetime.fromtimestamp(instante, BRASILIA).strftime("%d/%m, %Hh%M")


def logotipo(site):
    """Arte do título; sem `logo` na configuração, o nome sai em texto."""
    nome = escape(site["nome"])
    if not site.get("logo"):      # uma palavra por linha, como na arte do título
        return "".join(f"<span>{escape(palavra)}</span> " for palavra in site["nome"].split()).strip()
    return f'<img src="{escape(site["logo"])}" alt="{nome}" width="1882" height="604">'


class Pagina:
    def __init__(self, config, materias, agora, pode_mostrar=lambda texto: True, proximo=None,
                 destaque=None, capa_ao_vivo=None, historico=None):
        self.historico = historico          # onde cada jogador atuou nos jogos recentes
        self.destaque = destaque           # manchete obrigatória (jogo ao vivo ou pós-jogo)
        self.capa_ao_vivo = capa_ao_vivo   # (matéria, id do jogo): capa que o placar.js liga na hora do jogo
        self.proximo = proximo
        self.pode_mostrar = pode_mostrar   # filtro de assuntos bloqueados
        self.config, self.materias, self.agora = config, materias, agora
        self.veiculos = config["veiculos"]

    def link(self, url, dentro, extra=""):
        return f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer"{extra}>{dentro}</a>'

    def icone(self, chave):
        """Bolinha nas cores do veículo (o logotipo não é usado). O nome sempre aparece ao lado."""
        cores = self.veiculos[chave].get("cores") or ["#2B2B2B"]
        if len(cores) == 1:
            fundo = cores[0]
        elif len(cores) == 2:
            fundo = f"linear-gradient(135deg, {cores[0]} 0 58%, {cores[1]} 58% 100%)"
        else:
            fatia = 100 / len(cores)
            fundo = "conic-gradient(" + ", ".join(
                f"{cor} {i * fatia:.0f}% {(i + 1) * fatia:.0f}%" for i, cor in enumerate(cores)) + ")"
        return f'<span class="icone" style="background:{escape(fundo)}" aria-hidden="true"></span>'

    def materia(self, m, estilo="media"):
        """estilo: manchete | media | texto"""
        n = m.principal
        nivel = "h2" if estilo == "manchete" else "h3"
        ler = f' data-ler="{identificador(m)}"'
        titulo = self.link(n.url, f"<{nivel}>{escape(n.titulo)}</{nivel}>", ler)
        figura = ""
        if estilo != "texto" and m.imagem:
            autor = m.credito_imagem or self.veiculos[n.veiculo]["nome"]
            figura = (f'<figure>{self.link(n.url, f"""<img src="{escape(m.imagem)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.closest('figure').remove()">""", " tabindex=-1" + ler)}'
                      f'<figcaption class="credito">Foto: <span>{escape(autor)}</span></figcaption></figure>')
        resumo = ""
        if n.resumo and n.resumo.strip().lower() != n.titulo.strip().lower():
            resumo = f'<p class="resumo">{escape(encurtar(n.resumo, 240 if estilo == "manchete" else 160))}</p>'
        assinatura = (f'<p class="assinatura">{self.icone(n.veiculo)}<strong>{escape(self.veiculos[n.veiculo]["nome"])}</strong>'
                      f"<span>{quando(n.publicado, self.agora)}</span></p>")
        corpo = (titulo + resumo + assinatura + figura if estilo == "manchete"
                 else figura + titulo + resumo + assinatura)
        urgente = '<span class="urgente">Ao vivo</span>' if m.ao_vivo else ""
        classes = f"materia {estilo}" + (" analitica" if m.analitica else "")
        return (f'<article class="{classes}"><p class="rotulo">{urgente}{NOMES_EDITORIAS[m.editoria]}</p>'
                f"{corpo}</article>")

    def leitura(self, m):
        """Página de leitura de uma matéria, com a nossa estética e o crédito à origem."""
        n = m.principal
        veiculo = escape(self.veiculos[n.veiculo]["nome"])
        quando_saiu = datetime.fromtimestamp(n.publicado, BRASILIA).strftime("%d/%m, %Hh%M")
        classes = "leitor-materia" + (" analitica" if m.analitica else "")
        figura = ""
        if m.imagem:
            autor = escape(m.credito_imagem or self.veiculos[n.veiculo]["nome"])
            figura = (f'<figure><img src="{escape(m.imagem)}" alt="" referrerpolicy="no-referrer" '
                      f"""onerror="this.closest('figure').remove()">"""
                      f'<figcaption class="credito">Foto: <span>{autor}</span></figcaption></figure>')
        abertura = ""
        if n.resumo and n.resumo.strip().lower() != n.titulo.strip().lower():
            abertura = encurtar(n.resumo, LIMITE_DA_ABERTURA)
        # com resumo da IA, a introdução dele faz o papel da linha fina
        linha_fina = f'<p class="resumo">{escape(abertura)}</p>' if abertura and not m.resumo_ia else ""
        return (f'<template id="texto-{identificador(m)}"><article class="{classes}">'
                f'<p class="rotulo">{NOMES_EDITORIAS[m.editoria]}</p>'
                f'<h2 class="leitor-titulo" id="leitor-titulo">{escape(n.titulo)}</h2>'
                f"{linha_fina}"
                f'<p class="assinatura">{self.icone(n.veiculo)}<strong>{veiculo}</strong>'
                f"<span>publicado em {quando_saiu}</span></p>"
                f"{figura}{self.listas(m)}{self.sinopse(m, abertura)}{self.lista_de_fontes(m)}"
                f'<p class="continuar">{self.link(n.url, f"Ler a reportagem completa em {veiculo} ↗")}</p>'
                f"</article></template>")

    def listas(self, m):
        """O que o leitor quer inteiro: a escalação e as listas prometidas pelo título."""
        blocos = self.placar(m) + self.notas(m)
        if m.escalacao:
            rotulo, time, veiculo = m.escalacao
            campo, pelo_historico = desenhar_campo(time.rstrip("."), self.historico)
            # sem formato seguro para posicionar, fica a lista em texto
            corpo = campo or "".join(f"<p class=setor>{escape(s.strip())}</p>" for s in time.rstrip(".").split(";"))
            posicoes = (" Posição de cada jogador conforme as escalações recentes do time na ESPN." if pelo_historico
                        else " Posições aproximadas, pela ordem do texto." if campo else "")
            blocos += (f'<section class="escalacao"><p class="fontes-rotulo">{escape(rotulo)}</p>{corpo}'
                       f'<p class="aviso">Escalação publicada por {escape(self.veiculos[veiculo]["nome"])}.{posicoes}</p></section>')
        # a escalação já copiada da matéria vale mais que uma lista de escalados feita pela IA,
        # e o placar substitui a lista de gols
        if m.lista_ia and not (m.escalacao and "escala" in m.lista_ia[0].lower()) \
                and not (m.notas and "nota" in m.lista_ia[0].lower()) \
                and "gol" not in m.lista_ia[0].lower():
            rotulo, itens = m.lista_ia
            blocos += (f'<section class="sinopse"><p class="fontes-rotulo">{escape(rotulo)}</p><ul>'
                       + "".join(f"<li>{escape(i)}</li>" for i in itens)
                       + '</ul><p class="aviso">Lista montada por inteligência artificial. Confira no original.</p></section>')
        return blocos

    def notas(self, m):
        """Notas dos jogadores, copiadas da matéria de atuações."""
        if not m.notas:
            return ""
        veiculo, avaliados = m.notas
        nome_do_veiculo = escape(self.veiculos[veiculo]["nome"])
        linhas = "".join(
            f'<li><div><b>{escape(nome)}</b> <span class="origem">{escape(posicao)}</span></div>'
            f"<strong>{escape(nota)}</strong></li>" for nome, posicao, nota in avaliados)
        return (f'<section class="notas"><p class="fontes-rotulo">Notas do {nome_do_veiculo}</p><ul>{linhas}</ul>'
                f'<p class="aviso">Notas dadas pelo {nome_do_veiculo}, na ordem da reportagem. A avaliação do público '
                f"não aparece aqui.</p></section>")

    def falas(self, m):
        """Aspas da reportagem, no estilo de "olho" entre fios finos."""
        if not m.aspas:
            return ""
        olhos = "".join(f"<figure class=olho><blockquote>“{escape(fala)}”</blockquote>"
                        f"<figcaption>{escape(autor)}</figcaption></figure>" for fala, autor in m.aspas)
        return f'<div class="falas"><p class="fontes-rotulo">O que disseram</p>{olhos}</div>'

    def placar(self, m):
        """Placar calculado pelos gols citados, com o horário em que a reportagem foi lida."""
        if not m.jogo:
            return ""
        casa, fora = calcular_placar(m.jogo)
        times = {"mandante": m.jogo["mandante"], "visitante": m.jogo["visitante"]}
        linhas = "".join(
            f'<li><span class="minuto">{escape(g["minuto"] or "—")}</span><div>'
            f'<b>{escape(g["jogador"])}</b> <span class="origem">{"gol contra · " if g["contra"] else ""}'
            f'gol do {escape(times[g["lado"]])}</span>'
            + (f'<p>{escape(g["lance"])}</p>' if g["lance"] else "") + "</div></li>"
            for g in m.jogo["gols"])
        lido = datetime.fromtimestamp(m.jogo_lido_em or self.agora, BRASILIA).strftime("%Hh%M")
        lida = m.fonte_resumo if m.fonte_resumo in self.veiculos else m.principal.veiculo
        return (f'<section class="placar"><p class="resultado"><span>{escape(times["mandante"])}</span>'
                f'<strong>{casa} x {fora}</strong><span>{escape(times["visitante"])}</span></p>'
                f"<ol>{linhas}</ol>"
                f'<p class="aviso">Placar pelos gols citados por {escape(self.veiculos[lida]["nome"])} na leitura '
                f"das {lido}. Não é tempo real. Montado por inteligência artificial: confira no original.</p></section>")

    def sinopse(self, m, abertura):
        if m.resumo_ia:
            classes = ("resumo-intro", "resumo-principal", "resumo-final")
            paragrafos = "".join(f'<p class="{c}">{escape(t)}</p>' for c, t in zip(classes, m.resumo_ia) if t)
            lido = m.fonte_resumo if m.fonte_resumo in self.veiculos else m.principal.veiculo
            veiculo = escape(self.veiculos[lido]["nome"])
            return (f'<section class="sinopse resumo-ia"><p class="fontes-rotulo">Resumo</p>{paragrafos}{self.falas(m)}'
                    f'<p class="aviso">Resumo feito por inteligência artificial a partir da reportagem de '
                    f"{veiculo}. Pode conter erros: confira no original.</p></section>")
        pontos = juntar_pontos(m, abertura, self.pode_mostrar)
        if not pontos:
            aviso = "Os veículos não divulgaram outros detalhes no resumo. Veja a reportagem original."
            return f'<p class="aviso">{aviso}</p>'
        itens = "".join(f'<li>{escape(frase)} <span class="origem">{escape(self.veiculos[v]["nome"])}</span></li>'
                        for frase, v in pontos)
        aviso = ("Frases dos veículos indicados, selecionadas automaticamente. "
                 "Para ter o contexto completo, leia o original.")
        return (f'<section class="sinopse"><p class="fontes-rotulo">Pontos principais</p><ul>{itens}</ul>'
                f'<p class="aviso">{aviso}</p></section>')

    def lista_de_fontes(self, m):
        """Todas as fontes da notícia: a principal primeiro."""
        itens = "".join(
            f"<li>{self.link(o.url, self.icone(o.veiculo) + f'<span class=t><b>{escape(self.veiculos[o.veiculo]["nome"])}</b> {escape(o.titulo)}</span>')}</li>"
            for o in (m.principal, *m.adicionais))
        rotulo = f"Fontes ({len(m.adicionais) + 1})" if m.adicionais else "Fonte"
        return f'<div class="fontes"><p class="fontes-rotulo">{rotulo}</p><ul>{itens}</ul></div>'

    def dados_do_proximo(self):
        """Cópia do próximo jogo na página: placar.js usa a transmissão e, sem a ESPN, o jogo."""
        if not self.proximo:
            return ""
        dados = json.dumps(self.proximo, ensure_ascii=False).replace("<", "\\u003c")
        return f'<script type="application/json" id="proximo-jogo">{dados}</script>'

    def edicao(self, forcada=None):
        """(capa e editorias, menu). A manchete obrigatória passa na frente da pontuação."""
        # capa: manchete + destaques com foto; editorias recebem o restante (nada se repete)
        candidatas = [m for m in self.materias if m.editoria != "opiniao"]
        manchete = forcada or next((m for m in candidatas if m.imagem), candidatas[0] if candidatas else None)
        resto = [m for m in candidatas if m is not manchete]
        centro, esquerda = resto[:2], resto[2:6]
        na_capa = {id(m) for m in [manchete, *centro, *esquerda] if m}
        sobra = [m for m in self.materias if id(m) not in na_capa]

        secoes, menu = [], []
        for chave, nome in EDITORIAS:
            lista = [m for m in sobra if m.editoria == chave]
            if not lista:
                continue
            menu.append(f'<a href="#{chave}">{escape(nome)}</a>')
            cartoes = "".join(self.materia(m, "media" if i < 4 else "texto") for i, m in enumerate(lista))
            secoes.append(f'<section class="secao" id="{chave}"><h4>{escape(nome)}</h4><div class="grade">{cartoes}</div></section>')

        ultimas = "".join(
            f'<li><time>{datetime.fromtimestamp(m.principal.publicado, BRASILIA):%Hh%M}</time>'
            f"""{self.link(m.principal.url, escape(m.principal.titulo), f' data-ler="{identificador(m)}"')}</li>"""
            for m in sorted(self.materias, key=lambda m: -m.principal.publicado)[:10])

        if manchete:
            capa = (f'<main class="capa"><div class="coluna esquerda">{"".join(self.materia(m, "texto") for m in esquerda)}</div>'
                    f'<div class="coluna centro">{self.materia(manchete, "manchete")}<div class="par">{"".join(self.materia(m, "texto") for m in centro)}</div></div>'
                    f'<aside class="coluna ultimas"><h4>Últimas</h4><ol>{ultimas}</ol></aside></main>')
        else:
            capa = "<main><p style='text-align:center;padding:60px 0'>Nenhuma notícia na janela atual.</p></main>"
        return capa + "\n" + "".join(secoes), "".join(menu)

    def endereco_de_contato(self):
        """Endereço do script que envia o e-mail. Sem ele, o menu e a página de contato não aparecem."""
        destino = self.config["site"].get("contato", "")
        return destino if destino.startswith("https://script.google.com/macros/s/") else ""

    def contato_html(self):
        """Página "Contate-nos", montada a partir do mesmo cabeçalho e rodapé da capa."""
        if not self.endereco_de_contato():
            return ""
        capa = self.html()
        cabeca = capa[:capa.index("<body>")]
        cabeca = (cabeca.replace('<script src="leitor.js" defer></script>\n', "")
                  .replace('<script src="placar.js" defer></script>', '<script src="contato.js" defer></script>')
                  .replace('<noscript><meta http-equiv="refresh" content="600"></noscript>\n', "")
                  .replace("<title>", "<title>Contate-nos | "))
        topo = capa[capa.index("<body>"):capa.index('<div id="edicao">')]
        inicio, fim = topo.index('<aside id="ao-vivo"'), topo.index("</div>\n<nav")
        topo = topo[:inicio] + topo[fim:]                       # sem placar nesta página
        topo = topo.replace('<a href="#', '<a href="index.html#').replace(
            '<h1>', '<h1><a href="index.html">').replace("</h1>", "</a></h1>").replace(
            '<a href="contato.html">', '<a href="contato.html" aria-current="page">')
        rodape = capa[capa.index("<footer>"):capa.index("</footer>") + len("</footer>")]
        formulario = f"""<main class="contato">
<h2>Contate-nos</h2>
<p class="contato-intro">Escreva para o {escape(self.config['site']['nome'])}. Todos os campos são obrigatórios.</p>
<form id="form-contato" action="{escape(self.endereco_de_contato())}" method="post" novalidate>
<label for="nome">Nome completo</label>
<input id="nome" name="nome" type="text" autocomplete="name" maxlength="120" required aria-describedby="erro-nome">
<p class="erro" id="erro-nome" aria-live="polite"></p>
<label for="email">E-mail</label>
<input id="email" name="email" type="email" autocomplete="email" maxlength="254" required aria-describedby="erro-email">
<p class="erro" id="erro-email" aria-live="polite"></p>
<label for="mensagem">Mensagem</label>
<textarea id="mensagem" name="mensagem" rows="8" maxlength="1000" required aria-describedby="erro-mensagem contador"></textarea>
<p class="contagem" id="contador">0/1000</p>
<p class="erro" id="erro-mensagem" aria-live="polite"></p>
<div class="isca" aria-hidden="true"><label>Não preencha<input name="site_pessoal" type="text" tabindex="-1" autocomplete="off"></label></div>
<button type="submit">Enviar mensagem</button>
<p id="aviso-envio" role="status"></p>
</form>
<p class="aviso">Seu nome, e-mail e mensagem são enviados por um serviço do Google e usados apenas para este contato.</p>
</main>
"""
        return f"{cabeca}{topo}{formulario}{rodape}\n</div>\n</body>\n</html>\n"

    def html(self):
        site = self.config["site"]
        data = datetime.fromtimestamp(self.agora, BRASILIA)
        por_extenso = f"{DIAS[data.weekday()]}, {data.day} de {MESES[data.month - 1]} de {data.year}".capitalize()
        corpo, menu = self.edicao(self.destaque)
        alternativa = ""
        if self.capa_ao_vivo and self.capa_ao_vivo[0] is not self.destaque:
            materia, jogo = self.capa_ao_vivo
            alternativa = f'<template id="capa-ao-vivo" data-jogo="{escape(str(jogo))}">{self.edicao(materia)[0]}</template>'

        nomes = sorted({self.veiculos[v]["nome"] for m in self.materias
                        for v in [m.principal.veiculo, *(o.veiculo for o in m.adicionais)]})
        return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<noscript><meta http-equiv="refresh" content="600"></noscript>
<title>{escape(site['nome'])}</title>
<meta name="description" content="{escape(site['lema'])}">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,500..800;1,6..72,400..700&family=Source+Serif+4:ital,opsz,wght@0,8..60,400..600;1,8..60,400&family=Work+Sans:ital,wght@0,400..700;1,400&family=Inter:wght@600;700&display=swap">
<link rel="stylesheet" href="estilo.css">
<link rel="icon" type="image/png" sizes="32x32" href="icone-32.png">
<link rel="icon" type="image/png" sizes="512x512" href="icone-512.png">
<link rel="apple-touch-icon" href="icone-180.png">
<script src="leitor.js" defer></script>
<script src="placar.js" defer></script>
</head>
<body>
<div class="pagina">
<header>
<div class="topo sans"><span class="data">{por_extenso}</span><span>Atualizado às {data:%Hh%M} (Brasília)</span></div>
<div class="cabecalho"><h1>{logotipo(site)}</h1><p>{escape(site['lema'])}</p><aside id="ao-vivo" hidden></aside>{self.dados_do_proximo()}</div>
<nav aria-label="Editorias">{menu}{'<a href="contato.html">Contate-nos</a>' if self.endereco_de_contato() else ''}</nav>
</header>
<div id="edicao">
{corpo}
</div>{alternativa}
<footer>
<p>Agregador independente, sem vínculo com o Sport Club Corinthians Paulista. Cada título abre uma sinopse com todas as fontes e o link da reportagem original; textos e fotos pertencem aos respectivos veículos.</p>
<p>Só usamos veículos que não cobram assinatura para ler notícias.</p>
<p>Fontes nesta edição: {escape(', '.join(nomes))}.</p>
</footer>
</div>
<dialog id="leitor" aria-labelledby="leitor-titulo"><div class="folha" tabindex="-1" autofocus>
<button type="button" class="fechar" data-fechar aria-label="Fechar">Fechar ✕</button>
<div class="leitor-conteudo"></div>
</div></dialog>
{''.join(self.leitura(m) for m in self.materias)}
</body>
</html>
"""
