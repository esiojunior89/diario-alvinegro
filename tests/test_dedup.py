"""Casos reais (coletados em 29/11/2026). Rode com:  python -m unittest discover -s tests"""
import hashlib
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from timao import agenda, aspas, campo, coletor, datas, dedup, destaque, edicao, escalacao, facetas, gols, juiz_ia, notas, posicoes, saude, sinopse, site
from timao.bloqueio import Bloqueio
from timao.modelo import Noticia

CONFIG = json.loads((Path(__file__).parents[1] / "config" / "fontes.json").read_text(encoding="utf-8"))
VEICULOS = CONFIG["veiculos"]
AGORA = 1_796_000_000.0


def n(veiculo, titulo, horas=0, resumo="", url=None):
    return Noticia(titulo=titulo, veiculo=veiculo, publicado=AGORA - horas * 3600, resumo=resumo,
                   url=url or f"https://{VEICULOS[veiculo]['dominios'][0]}/"
                          + hashlib.sha1(f"{titulo}{horas}".encode()).hexdigest())


class Base(unittest.TestCase):
    def juntam(self, *noticias):
        grupos, _ = dedup.agrupar(list(noticias), VEICULOS)
        self.assertEqual(len(grupos), 1, [[a.noticia.titulo for a, _ in g.membros] for g in grupos])
        return grupos[0]

    def separam(self, *noticias):
        grupos, _ = dedup.agrupar(list(noticias), VEICULOS)
        self.assertEqual(len(grupos), len(noticias),
                         [[a.noticia.titulo for a, _ in g.membros] for g in grupos])


class Juncoes(Base):
    def test_mesmo_link_com_rastreio(self):
        self.juntam(n("ge", "Título um", url="https://www.ge.globo.com/a/b?utm_source=x"),
                    n("ge", "Título bem diferente", url="https://ge.globo.com/a/b/"))

    def test_eleicao_com_redacoes_diferentes(self):
        grupo = self.juntam(
            n("terra", "Sérgio Janikian é eleito o novo presidente do Corinthians"),
            n("ge", "Sergio Janikian é eleito novo presidente do Corinthians"),
            n("lance", "Candidato 'barrado' pela Justiça, Sergio Janikian é eleito novo presidente do Corinthians até 2029"),
            n("corinthians", "Corinthians Informa: Sérgio Janikian é o novo presidente do próximo triênio (2027-29)"),
            n("espn", "Sergio Janikian vence eleição e é o novo presidente do Corinthians"))
        self.assertEqual(grupo.principal.noticia.veiculo, "ge", "a fonte de maior reputação lidera")

    def test_guia_do_mesmo_jogo(self):
        self.juntam(n("ge", "Corinthians x Grêmio: onde assistir ao vivo, horário e escalações"),
                    n("lance", "Como assistir Grêmio x Corinthians no Prime Vídeo?"),
                    n("cnnbrasil", "Jogo do Corinthians hoje pelo Brasileirão: que horas começa e onde assistir"),
                    n("metropoles", "Corinthians x Grêmio: onde assistir ao duelo direto contra o rebaixamento"))

    def test_provavel_escalacao(self):
        self.juntam(n("ge", "Escalação do Corinthians: Seedorf faz mistério, mas terá força máxima para enfrentar o Grêmio"),
                    n("gazetaesportiva", "Corinthians encerra preparação para enfrentar o Grêmio; veja provável escalação"),
                    n("terra", "Seedorf prepara Corinthians contra o Grêmio; veja provável escalação"))


class MesmaPauta(Base):
    """Caso real: duas prévias da mesma final, do mesmo veículo, com títulos diferentes."""

    def previas(self, foto_b="https://c.com/up/Captura-092849-300x238.png"):
        a = n("centraldotimao", "Pellegrin confia em virada do Corinthians na final do Paulistão Sub-20", horas=1,
              resumo="O Corinthians enfrenta o Palmeiras nesta segunda-feira (30), às 20h, na Arena Barueri, "
                     "pelo jogo de volta da final do Campeonato Paulista Sub-20. Após perder a primeira partida "
                     "por 3×1, na Neo Química Arena, o Timão precisa vencer por três gols de diferença para "
                     "conquistar o título no tempo normal. Uma vitória por dois")
        b = n("centraldotimao", "Corinthians tenta voltar a vencer rival para conquistar Paulistão Sub-20", horas=4,
              resumo="O Corinthians entra em campo na noite de segunda-feira (30), contra o Palmeiras, pelo "
                     "jogo de volta da final do Campeonato Paulista Sub-20. O jogo acontece às 20h (de "
                     "Brasília), na Arena Barueri. Na partida de ida, o Timãozinho foi derrotado por 3×1 na "
                     "Neo Química Arena. Para sair com o título no tempo regulamentar, …")
        a.imagem, b.imagem = "https://c.com/up/Captura-092849-1-300x238.png", foto_b
        return a, b

    def test_juntam_e_o_segundo_titulo_fica_visivel(self):
        grupo = self.juntam(*self.previas())
        [materia] = edicao.montar_edicao([grupo], VEICULOS, AGORA, 48)
        self.assertEqual(len(materia.adicionais), 1)
        self.assertNotEqual(materia.adicionais[0].titulo, materia.principal.titulo)

    def test_sem_a_mesma_foto_continuam_separadas(self):
        self.separam(*self.previas(foto_b="https://c.com/up/outra-foto.png"))

    def test_mesma_foto_de_arquivo_nao_junta_assuntos_diferentes(self):
        a = n("ge", "Corinthians renova com atacante até 2029", resumo="Contrato foi assinado nesta tarde.")
        b = n("ge", "Corinthians abre venda de ingressos para domingo", resumo="Sócios têm prioridade na compra.")
        a.imagem = b.imagem = "https://s.com/arquivo/arena.jpg"
        self.separam(a, b)


class Vetos(Base):
    def test_masculino_e_feminino(self):
        self.separam(n("ge", "Corinthians x São Bento: onde assistir e horário"),
                     n("meutimao", "Saiba onde assistir Corinthians x São Bento pela Copa Paulista Feminina"))

    def test_adversarios_diferentes(self):
        self.separam(n("ge", "Corinthians x Grêmio: onde assistir ao vivo, horário e escalações"),
                     n("cnnbrasil", "Corinthians x Santos: onde assistir ao vivo, horário e escalações"))

    def test_placares_diferentes(self):
        self.separam(n("ge", "Corinthians vence o Santos por 2 a 0 na Neo Química Arena"),
                     n("cnnbrasil", "Corinthians vence o Santos por 1 a 0 na Neo Química Arena"))

    def test_escalacao_do_rival_nao_e_a_do_corinthians(self):
        self.separam(n("gazetaesportiva", "Corinthians encerra preparação para enfrentar o Grêmio; veja provável escalação"),
                     n("itatiaia", "Escalação do Grêmio: provável time contra Corinthians em 'decisão' pelo Brasileiro"))

    def test_amistoso_da_selecao_nao_entra_no_guia_do_clube(self):
        self.separam(n("ge", "Corinthians x São Bento pela Copa Paulista F: veja onde assistir e horário"),
                     n("meutimao", "Saiba como assistir à dupla do Corinthians em amistoso da Seleção Brasileira Feminina"))

    def test_repercussao_nao_e_o_anuncio(self):
        self.separam(n("ge", "Sergio Janikian é eleito novo presidente do Corinthians"),
                     n("jovempan", "‘Rebaixamento não passa pela minha cabeça’, diz presidente eleito do Corinthians"),
                     n("cnnbrasil", "De dívidas a renovações: os desafios de Sergio Janikian na presidência do Corinthians"),
                     n("band", "Quem é Sérgio Janikian? Veja promessas e polêmicas do presidente do Timão"))

    def test_desdobramento_do_mesmo_veiculo_nao_some_em_qualquer_ordem(self):
        for primeiro, segundo in (("a", "b"), ("b", "a")):  # o link desempata a ordem
            grupos, _ = dedup.agrupar([
                n("ge", "Sergio Janikian é eleito novo presidente do Corinthians"),
                n("terra", "Sérgio Janikian é eleito o novo presidente do Corinthians",
                  url=f"https://terra.com.br/{primeiro}"),
                n("terra", "Sérgio Janikian faz seu primeiro discurso como presidente eleito do Corinthians",
                  url=f"https://terra.com.br/{segundo}"),
            ], VEICULOS)
            tamanhos = sorted(len(g.membros) for g in grupos)
            self.assertEqual(tamanhos, [1, 2], primeiro)

    def test_janela_de_tempo(self):
        self.separam(n("ge", "Corinthians x Grêmio: onde assistir"),
                     n("cnnbrasil", "Corinthians x Grêmio: onde assistir", horas=72))


class FiltroELeitura(unittest.TestCase):
    def test_relevancia(self):
        self.assertFalse(facetas.eh_relevante(n("cnnbrasil", "Neuer espera se aposentar no fim da temporada")))
        self.assertFalse(facetas.eh_relevante(n("cnnbrasil", "Últimas Notícias de Corinthians")))
        self.assertFalse(facetas.eh_relevante(n("placar", "Corinthian Casuals anuncia excursão")))
        self.assertTrue(facetas.eh_relevante(n("cnnbrasil", "Corinthians anuncia reforço")))

    def test_codificacao_com_um_byte_invalido_nao_corrompe_o_resto(self):
        dados = "eleição, técnico, Grêmio".encode("utf-8") + b" \x81"
        self.assertIn("eleição, técnico, Grêmio", coletor.decodificar(dados))
        self.assertIn("eleição", coletor.decodificar("eleição".encode("latin-1")))

    def test_data_em_portugues_e_link_da_folha(self):
        feed = ("<rss><channel><item><title>Corinthians vence</title>"
                "<link>https://redir.folha.com.br/x/*https://www1.folha.uol.com.br/a.shtml</link>"
                "<pubDate>Dom, 29 Nov 2026 13:30:00 -0300</pubDate></item></channel></rss>").encode()
        [item] = coletor.noticias_de_feed(feed, {"veiculo": "ge"})
        self.assertEqual(item.url, "https://www1.folha.uol.com.br/a.shtml")

    def test_dominio_mais_especifico_vence(self):
        self.assertEqual(coletor.veiculo_por_url("https://cbn.globo.com", VEICULOS), "cbn")
        self.assertIsNone(coletor.veiculo_por_url("https://fakege.globo.com.exemplo.net", VEICULOS))


class SomenteGratuitos(unittest.TestCase):
    def test_nenhum_veiculo_pago_esta_liberado_nem_tem_feed_ou_busca(self):
        pagos = CONFIG["veiculos_pagos"]
        self.assertFalse(pagos.keys() & VEICULOS.keys())
        self.assertFalse({f["veiculo"] for f in CONFIG["feeds"]} - VEICULOS.keys())
        for dados in pagos.values():
            for dominio in dados["dominios"]:
                self.assertTrue(coletor.eh_pago(f"https://{dominio}/materia", CONFIG))

    def test_subdominio_pago_nao_se_disfarca_de_veiculo_gratuito(self):
        liberado = {"veiculos": {**VEICULOS, "uol": {"dominios": ["uol.com.br"]}},
                    "veiculos_pagos": {"folha": CONFIG["veiculos_pagos"]["folha"]}}
        self.assertTrue(coletor.eh_pago("https://www1.folha.uol.com.br/a", liberado))
        self.assertFalse(coletor.eh_pago("https://band.uol.com.br/a", CONFIG))


class NoticiaVelha(unittest.TestCase):
    """Caso real: matéria de anos atrás apareceu como publicada hoje."""

    def verificar(self, noticia, pagina):
        return datas.verificar([noticia], {}, AGORA, 48, consultar=lambda url: pagina)

    def pagina(self, horas_atras):
        quando = datetime.fromtimestamp(AGORA - horas_atras * 3600, timezone.utc).isoformat()
        return datas.ler_pagina(f'<meta property="article:published_time" content="{quando}">')

    def test_data_da_pagina_derruba_materia_redatada(self):
        recentes, antigas = self.verificar(
            n("gazetaesportiva", "Ramón reforça objetivo do Timão"), self.pagina(2 * 365 * 24))
        self.assertEqual(recentes, [])
        self.assertIn("a página informa", antigas[0][1])

    def test_materia_nova_passa_e_ganha_imagem_e_resumo(self):
        pagina = self.pagina(3)
        pagina.update(imagem="https://img.exemplo.com/a.jpg", resumo="Resumo da página")
        [item], _ = self.verificar(n("lance", "Corinthians treina", horas=3), pagina)
        self.assertEqual((item.imagem, item.resumo), ("https://img.exemplo.com/a.jpg", "Resumo da página"))

    def test_data_antiga_no_endereco(self):
        for url in ("https://ge.globo.com/noticia/2024/11/29/x.ghtml", "https://site.com/2024/11/x"):
            self.assertTrue(datas.data_no_endereco_e_antiga(url, AGORA), url)
        hoje = datetime.fromtimestamp(AGORA, timezone.utc)
        self.assertFalse(datas.data_no_endereco_e_antiga(f"https://s.com/{hoje:%Y/%m/%d}/x", AGORA))
        self.assertFalse(datas.data_no_endereco_e_antiga("https://s.com/noticias/545012/titulo", AGORA))

    def test_pagina_fora_do_ar_mantem_a_data_do_veiculo_mas_respeita_a_janela(self):
        recentes, _ = self.verificar(n("ge", "Corinthians treina", horas=1), None)
        self.assertEqual(len(recentes), 1)
        recentes, _ = self.verificar(n("ge", "Corinthians treina", horas=72), None)
        self.assertEqual(recentes, [])

    def test_sitemap_de_noticias_usa_a_data_do_veiculo(self):
        xml = ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
               'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9"><url><loc>https://www.lance.com.br/a</loc>'
               '<news:news><news:publication_date>2026-11-29T10:00:00-03:00</news:publication_date>'
               '<news:title>Corinthians vence</news:title></news:news></url>'
               '<url><loc>https://www.lance.com.br/sem-data</loc></url></urlset>').encode()
        [item] = coletor.noticias_de_sitemap(xml, {"veiculo": "lance"})
        self.assertEqual((item.titulo, datetime.fromtimestamp(item.publicado, timezone.utc).hour),
                         ("Corinthians vence", 13))

    def test_google_news_nao_e_mais_usado(self):
        self.assertNotIn("news.google.com", json.dumps(CONFIG))


class AssuntoBloqueado(unittest.TestCase):
    """Regra: o dia a dia do rival fica fora; o clássico e o que é do Corinthians aparecem."""
    bloqueio = Bloqueio(CONFIG["assuntos_bloqueados"])

    def limpar(self, *noticias):
        grupos, _ = dedup.agrupar(list(noticias), VEICULOS)
        liberados, _ = self.bloqueio.limpar(grupos)
        return [a.noticia.titulo for g in liberados for a, _ in g.membros]

    def test_dia_a_dia_do_rival_fica_fora_mesmo_citando_o_corinthians(self):
        for titulo in (
            "Sosa herói, charuto e 'Corinthians vai jogar a Série B': como foi a festa insana do Palmeiras após título da Libertadores",
            "'Arerê, o Corinthians vai jogar a Série B': Torcida do Palmeiras provoca rival durante comemoração do título da Libertadores",
            "Festa do tetra do Palmeiras vara a madrugada e provoca o Corinthians",
            "OPINIÃO: Palmeiras celebra sua grandeza, Corinthians e São Paulo 'festejam' mediocridade",
            "Gómez diz que Estudiantes não é só bola parada e liga alerta no Palmeiras: 'É o time que eliminou Corinthians e Flamengo'",
            "Leila Pereira coloca Corinthians e São Paulo como rivais e descarta Flamengo",
            "Leila lamenta crise de Corinthians e São Paulo e cutuca: \"Flamengo não é rival do Palmeiras\"",
            "Leila oferece ajuda ao Vasco e diz: 'Não quero o Corinthians quebrado'",
            "Após votar no Corinthians, sócio celebra título do Palmeiras e viraliza",
            "Palmeiras anuncia reforço para 2027",
            "Ex-Palmeiras acerta com clube da Europa",
        ):
            self.assertEqual(self.limpar(n("espn", titulo)), [], titulo)

    def test_classico_aparece(self):
        for titulo in (
            "Corinthians x Palmeiras: onde assistir ao vivo, horário e escalações",
            "Palmeiras x Corinthians: prováveis escalações",
            "Corinthians vence o Palmeiras por 2 a 1 na Neo Química Arena",
            "Palmeiras empata com o Corinthians no fim",
            "Corinthians e Palmeiras se enfrentam na final do Paulista Sub-20",
            "Timão vai com mudanças para Derby de sábado",
            "Ingressos para o dérbi começam a ser vendidos",
        ):
            self.assertEqual(self.limpar(n("ge", titulo)), [titulo])

    def test_noticia_do_corinthians_que_so_cita_o_rival_aparece(self):
        for titulo, resumo in (
            ("Corinthians anuncia Lucas Macorin, ex-Palmeiras, como técnico do feminino", ""),
            ("Corinthians faz proposta por atacante do Palmeiras", ""),
            ("Pellegrin confia em virada do Corinthians na final do Paulistão Sub-20", "O rival é o Palmeiras."),
            ("São Paulo não disputará novo campeonato; Corinthians, Palmeiras e Santos estão dentro", ""),
            ("Final do Sub-20 tem ingressos esgotados", "Corinthians x Palmeiras decidem o título."),
        ):
            self.assertEqual(self.limpar(n("ge", titulo, resumo=resumo)), [titulo])

    def test_manchete_neutra_sobre_o_rival_fica_fora(self):
        self.assertEqual(self.limpar(
            n("lance", "Festa invade a madrugada", resumo="Elenco do Palmeiras desfila pela cidade."),
            n("placar", "Veja as fotos da comemoração", url="https://placar.com.br/festa-do-palmeiras")), [])

    def test_versao_disfarcada_da_mesma_historia_cai_junto(self):
        self.assertEqual(self.limpar(
            n("espn", "Festa do título tem Sosa herói, charuto e provocação do Palmeiras"),
            n("terra", "Festa do título tem Sosa herói, charuto e provocação")), [])

    def test_fotos(self):
        self.assertTrue(self.bloqueio.foto_proibida("https://img.exemplo.com/festa-palmeiras.jpg"))
        self.assertFalse(self.bloqueio.foto_proibida("https://img.exemplo.com/corinthians-x-palmeiras.jpg"))


class Pagina(unittest.TestCase):
    def test_fonte_adicional_aparece_com_bolinha_e_titulo_sem_injecao(self):
        noticias = [n("ge", "Sergio Janikian é eleito novo presidente do Corinthians"),
                    n("cnnbrasil", "Sergio Janikian é eleito presidente do Corinthians <script>x</script>")]
        grupos, _ = dedup.agrupar(noticias, VEICULOS)
        materias = edicao.montar_edicao(grupos, VEICULOS, AGORA, 48)
        pagina = site.Pagina(CONFIG, materias, AGORA).html()
        self.assertEqual(pagina.count('<article class="materia'), 1)
        self.assertNotIn("Também em", pagina)
        self.assertIn('<span class="icone" style="background:', pagina)
        self.assertNotIn('src="icones/', pagina, "o logotipo dos veículos não é usado")
        self.assertNotIn("<script>x", pagina)


class Leitor(unittest.TestCase):
    def pagina(self):
        longo = "Primeira frase da reportagem. " + "palavra " * 200 + "FIM-DO-TEXTO"
        grupos, _ = dedup.agrupar([
            n("ge", "Corinthians anuncia reforço para a temporada", resumo=longo),
            n("terra", "Corinthians anuncia reforço para a próxima temporada")], VEICULOS)
        materias = edicao.montar_edicao(grupos, VEICULOS, AGORA, 48)
        return site.Pagina(CONFIG, materias, AGORA).html(), materias[0]

    def test_titulo_abre_o_leitor_e_continua_apontando_para_o_original(self):
        pagina, materia = self.pagina()
        ident = site.identificador(materia)
        self.assertIn(f'data-ler="{ident}"', pagina)
        self.assertIn(f'<template id="texto-{ident}">', pagina)
        self.assertIn(f'href="{materia.principal.url}"', pagina)
        self.assertIn('src="leitor.js"', pagina)
        self.assertIn('src="placar.js"', pagina)
        self.assertIn('<aside id="ao-vivo" hidden></aside>', pagina, "o quadro é preenchido pelo placar.js")

    def test_fontes_so_no_modal_e_nunca_o_texto_inteiro(self):
        pagina, materia = self.pagina()
        capa, modal = pagina[:pagina.index("<template")], pagina[pagina.index("<template"):]
        self.assertNotIn("Também em", capa)
        self.assertNotIn(materia.adicionais[0].url, capa)
        self.assertNotIn("FIM-DO-TEXTO", modal)
        self.assertIn("Fontes (2)", modal)
        self.assertIn("Ler a reportagem completa em ge", modal)
        for outra in materia.adicionais:
            self.assertIn(outra.url, modal)


class Sinopse(unittest.TestCase):
    reportagem = "\n".join([
        "O Corinthians confirmou nesta tarde a contratação do atacante para as próximas três temporadas.",
        "O vínculo vale até dezembro de 2029 e foi assinado no centro de treinamento Joaquim Grava.",
        "PUBLICIDADE: siga o canal do portal e receba as notícias no seu celular todos os dias.",
        "O atacante disputou quarenta partidas na última temporada e marcou dezessete gols pelo antigo clube.",
        "A diretoria vai pagar a negociação em quatro parcelas anuais, segundo apurou a reportagem.",
    ] + [f"Parágrafo {i} com detalhes variados sobre a rotina de treinos e o calendário do elenco." for i in range(20)])

    def test_frases_chave_respeitam_limite_ordem_e_ignoram_propaganda(self):
        escolhidas = sinopse.frases_chave("Corinthians contrata atacante", "", self.reportagem)
        self.assertTrue(1 <= len(escolhidas) <= sinopse.MAX_TRECHOS)
        self.assertLessEqual(sum(map(len, escolhidas)), sinopse.LIMITE_DOS_TRECHOS)
        self.assertNotIn("PUBLICIDADE", " ".join(escolhidas))
        self.assertEqual(escolhidas, sorted(escolhidas, key=self.reportagem.index))
        self.assertTrue(all(f in self.reportagem for f in escolhidas), "nada é reescrito")

    def test_falas_soltas_dependentes_e_chamadas_ficam_de_fora(self):
        paragrafo = ('O presidente falou sobre as contas do clube nesta segunda-feira. '
                     '“A situação é delicada demais para todos. Vejo um ponto que é o pilar dos problemas. '
                     'O clube precisa reorganizar as finanças com urgência”, declarou. '
                     'Então viver com essa pressão faz parte do trabalho diário. '
                     'A posse está marcada para o dia quatro de janeiro de 2027 . '
                     'Derrota fora de casa complica a equipe no campeonato nacional')
        self.assertEqual(sinopse.frases_soltas(paragrafo), [
            "O presidente falou sobre as contas do clube nesta segunda-feira.",
            "A posse está marcada para o dia quatro de janeiro de 2027."])

    def test_materia_curta_nunca_passa_de_um_quarto(self):
        curta = "\n".join(self.reportagem.split("\n")[:5])
        escolhidas = sinopse.frases_chave("Corinthians contrata atacante", "", curta)
        self.assertLessEqual(sum(map(len, escolhidas)), len(curta) * sinopse.FRACAO_MAXIMA)

    def test_pontos_vem_de_varias_fontes_sem_repetir_e_com_credito(self):
        abertura = "Sergio Janikian vence a eleição e vai comandar o clube no próximo triênio."
        pontos = sinopse.pontos_dos_resumos([
            n("ge", "Janikian é eleito", resumo=abertura),
            n("terra", "Janikian é eleito", resumo=abertura + " O empresário superou quatro concorrentes na "
              "votação realizada no Parque São Jorge. Veja mais fotos da festa dos apoiadores."),
            n("lance", "Janikian é eleito", resumo="Entre as prioridades está renegociar a dívida acumulada "
              "nos últimos anos. A posse deve acontecer nas próximas sema…")], abertura)
        self.assertEqual([v for _, v in pontos], ["terra", "lance"])
        self.assertIn("quatro concorrentes", pontos[0][0])

    texto = ("O clube informou nesta tarde que o atacante assinou contrato válido por 3 temporadas "
             "e já treina com o elenco principal no centro de treinamento. ") * 8
    bom = {"introducao": "O Corinthians acertou a chegada de um novo atacante, que passa a reforçar o grupo principal "
                         "a partir de agora.",
           "principal": "O vínculo assinado dura 3 temporadas, segundo o comunicado divulgado pelo próprio clube. O "
                        "jogador já participa das atividades ao lado dos companheiros, no local onde o time costuma se "
                        "preparar. A informação foi confirmada no período da tarde, e o reforço passa a ser mais uma "
                        "opção para o setor ofensivo da equipe profissional.",
           "encerramento": "Com o acordo já fechado, o atacante segue a preparação junto do restante dos atletas do "
                           "grupo principal."}
    curto = {"introducao": "Clube acerta com um atacante.",
             "principal": "O vínculo dura 3 temporadas e o jogador já participa das atividades do time.",
             "encerramento": ""}

    def test_resumo_curto_e_devolvido_para_a_ia_com_o_tamanho_exigido(self):
        cliente, chamadas = self.cliente(self.curto, self.bom)
        [materia], cache = self.materias("Corinthians anuncia reforço"), {}
        self.gerar([materia], cache, cliente)
        self.assertEqual(len(chamadas), 2)
        self.assertIn("principal ficou com 76 caracteres e precisa de 300 a 430", chamadas[1]["messages"][0]["content"])
        salvo = sinopse.resumo_salvo(cache, materia.principal.url)
        self.assertEqual(sinopse.curtos(salvo), [])
        self.assertGreaterEqual(sum(map(len, salvo)), 500)

    def test_ia_que_insiste_no_curto_para_no_terceiro_pedido_e_materia_curta_nao_insiste(self):
        cliente, chamadas = self.cliente(self.curto)
        [materia], cache = self.materias("Corinthians anuncia reforço"), {}
        for _ in range(3):
            self.gerar([materia], cache, cliente)
        self.assertEqual(len(chamadas), sinopse.PEDIDOS_POR_RESUMO)
        self.assertTrue(sinopse.resumo_salvo(cache, materia.principal.url), "melhor o curto do que nenhum")
        cliente, chamadas = self.cliente(self.curto)
        sinopse.gerar_com_ia(self.materias("Corinthians anuncia reforço"), {}, cliente, dia="hoje",
                             ler=lambda url: self.texto[:600])
        self.assertEqual(len(chamadas), 1, "reportagem curta não sustenta 500 caracteres")

    def test_resumo_da_regra_anterior_fica_no_ar_ate_o_novo_ficar_pronto(self):
        [materia] = self.materias("Corinthians anuncia reforço")
        url = materia.principal.url
        antigo = {"v": 2, "listas": sinopse.VERSAO_DAS_LISTAS, "aspas_v": sinopse.VERSAO_DAS_ASPAS,
                  "resumo": ["Antigo.", "Curto.", ""]}
        cache = {url: dict(antigo)}
        self.assertTrue(sinopse.resumo_salvo(cache, url))
        recusa, _ = self.cliente("refusal")
        self.gerar([materia], cache, recusa)
        self.assertEqual(sinopse.resumo_salvo(cache, url)[0], "Antigo.")
        cliente, chamadas = self.cliente(self.bom)
        self.gerar([materia], cache, cliente)
        self.gerar([materia], cache, cliente)
        self.assertEqual(len(chamadas), 1)
        self.assertEqual(sinopse.resumo_salvo(cache, url)[0], self.bom["introducao"])


    def cliente(self, *respostas):
        """Cada item é um dict (resposta), uma string (stop_reason) ou uma exceção."""
        chamadas, fila = [], list(respostas)

        def create(**kwargs):
            chamadas.append(kwargs)
            item = fila.pop(0) if len(fila) > 1 else fila[0]
            if isinstance(item, Exception):
                raise item
            motivo, corpo = (item, {}) if isinstance(item, str) else ("end_turn", item)
            return SimpleNamespace(stop_reason=motivo,
                                   content=[SimpleNamespace(type="text", text=json.dumps(corpo))])

        return SimpleNamespace(messages=SimpleNamespace(create=create)), chamadas

    def materias(self, *titulos):
        grupos, _ = dedup.agrupar([n("ge", t) for t in titulos], VEICULOS)
        return edicao.montar_edicao(grupos, VEICULOS, AGORA, 48)

    def gerar(self, materias, cache, cliente, **extra):
        return sinopse.gerar_com_ia(materias, cache, cliente, ler=lambda url: self.texto, dia="hoje", **extra)

    def test_pede_ao_haiku_sem_modelo_reserva_e_resume_uma_vez_so(self):
        cliente, chamadas = self.cliente(self.bom)
        [materia], cache = self.materias("Corinthians anuncia reforço"), {}
        self.gerar([materia], cache, cliente)
        self.gerar([materia], cache, cliente)
        self.assertEqual(len(chamadas), 1)
        self.assertEqual(chamadas[0]["model"], "claude-haiku-5-5")
        self.assertEqual(chamadas[0]["output_config"]["effort"], "low")
        self.assertFalse({"fallbacks", "betas", "temperature", "thinking"} & chamadas[0].keys())
        self.assertEqual(sinopse.resumo_salvo(cache, materia.principal.url)[0], self.bom["introducao"])

    def test_noticia_com_problema_nao_trava_as_outras_nem_e_tentada_para_sempre(self):
        materias = self.materias("Corinthians anuncia reforço", "Corinthians abre venda de ingressos")
        cliente, chamadas = self.cliente("refusal", self.bom, "refusal")
        cache = {}
        for _ in range(5):
            self.gerar(materias, cache, cliente)
        self.assertEqual(len(chamadas), 3, "1ª: duas tentativas; 2ª: uma que deu certo")
        self.assertIn("reprovado", sinopse.por_que_sem_resumo(materias, cache))
        self.assertEqual(sum("resumo" in v for k, v in cache.items() if k != "_uso"), 1)

    def test_erro_da_conta_para_a_rodada_sem_gastar_tentativa(self):
        erro = Exception("chave inválida")
        erro.status_code = 401
        cliente, chamadas = self.cliente(erro)
        materias = self.materias("Corinthians anuncia reforço", "Corinthians abre venda de ingressos")
        cache = {}
        self.assertIn("interrompidos", self.gerar(materias, cache, cliente))
        self.assertEqual(len(chamadas), 1)
        self.assertEqual([v for k, v in cache.items() if k != "_uso"], [{}])

    def test_resumo_longo_ganha_uma_chance_de_correcao(self):
        longo = {**self.bom, "principal": "palavra " * 60 + "final."}
        cliente, chamadas = self.cliente(longo, self.bom)
        [materia], cache = self.materias("Corinthians anuncia reforço"), {}
        self.gerar([materia], cache, cliente)
        self.assertEqual(len(chamadas), 2)
        self.assertIn("texto longo demais", chamadas[1]["messages"][0]["content"])
        self.assertTrue(sinopse.resumo_salvo(cache, materia.principal.url))

    def test_quem_esgotou_tentativas_com_regras_antigas_tenta_de_novo(self):
        cliente, chamadas = self.cliente(self.bom)
        [materia] = self.materias("Corinthians anuncia reforço")
        cache = {materia.principal.url: {"tentativas": 2, "v": sinopse.VERSAO}}
        self.gerar([materia], cache, cliente)
        self.assertEqual(len(chamadas), 1)

    def test_primeiro_article_que_e_so_uma_chamada_nao_esconde_a_materia(self):
        """Caso real do ge e da ESPN: o leitor extraía zero caracteres."""
        frase = "O Corinthians confirmou nesta tarde a escalação para a partida decisiva do campeonato."
        corpo = "".join(f"<p>{frase} Parte {i}.</p>" for i in range(8))
        chamada = "<article><p>Veja outra</p></article>"
        for pagina in (chamada + "<div>" + corpo + "</div>",
                       chamada + "<article>" + corpo + "</article>",
                       chamada + corpo.replace("<p>", '<p class="content-text__container theme">')):
            self.assertIn("Parte 7.", sinopse.extrair_texto(pagina))

    def test_sem_cota_diaria_por_padrao(self):
        cliente, chamadas = self.cliente(self.bom)
        cache = {"_uso": {"dia": "hoje", "chamadas": 100_000}}
        self.assertEqual(self.gerar(self.materias("Corinthians anuncia reforço"), cache, cliente), "")
        self.assertEqual(len(chamadas), 1)

    def test_cota_opcional_funciona_quando_definida(self):
        cliente, chamadas = self.cliente(self.bom)
        cache = {"_uso": {"dia": "hoje", "chamadas": 5}}
        with mock.patch.object(sinopse, "MAX_CHAMADAS_POR_DIA", 5):
            self.assertIn("teto diário", self.gerar(self.materias("Corinthians anuncia reforço"), cache, cliente))
        self.assertEqual(chamadas, [])

    def test_principal_ilegivel_usa_outra_fonte_e_da_o_credito_certo(self):
        """Caso real: a ESPN devolve página vazia ao servidor da publicação."""
        grupos, _ = dedup.agrupar([n("espn", "Corinthians anuncia reforço para a temporada"),
                                   n("lance", "Corinthians anuncia reforço para a próxima temporada")], VEICULOS)
        [materia] = edicao.montar_edicao(grupos, VEICULOS, AGORA, 48)
        self.assertEqual(materia.principal.veiculo, "espn")
        cliente, chamadas = self.cliente(self.bom)
        cache = {}
        sinopse.gerar_com_ia([materia], cache, cliente, dia="hoje",
                             ler=lambda url: "" if "espn" in url else self.texto)
        self.assertIn("próxima temporada", chamadas[0]["messages"][0]["content"])
        materia.resumo_ia = sinopse.resumo_salvo(cache, materia.principal.url)
        materia.fonte_resumo = sinopse.fonte_do_resumo(cache, materia.principal.url)
        pagina = site.Pagina(CONFIG, [materia], AGORA).html()
        self.assertIn("a partir da reportagem de Lance!", pagina)

    def test_resumo_marcado_para_refazer_e_pedido_de_novo_uma_vez(self):
        cliente, chamadas = self.cliente(self.bom)
        [materia] = self.materias("Corinthians anuncia reforço")
        url, cache = materia.principal.url, {}
        self.gerar([materia], cache, cliente)
        self.assertEqual(sinopse.resumo_salvo(cache, url, 1), (), "o antigo deixa de valer")
        for _ in range(3):
            self.gerar([materia], cache, cliente, revisoes={url: 1})
        self.assertEqual(len(chamadas), 2)
        self.assertTrue(sinopse.resumo_salvo(cache, url, 1))

    def test_pouco_material_nao_e_enviado(self):
        cliente, chamadas = self.cliente(self.bom)
        sinopse.gerar_com_ia(self.materias("Corinthians treina"), {}, cliente, ler=lambda url: "curto", dia="hoje")
        self.assertEqual(chamadas, [])

    def test_conferencia_do_resumo(self):
        material = self.texto
        self.assertIsNone(sinopse.validar({**self.bom, "principal": "O vínculo dura 5 temporadas."}, material),
                          "número que não está na reportagem")
        copia = " ".join(material.split()[:15])
        self.assertIsNone(sinopse.validar({**self.bom, "principal": copia}, material))
        _, _, fim_ = sinopse.validar({**self.bom, "encerramento": "A estreia será no dia 30."}, material)
        self.assertEqual(fim_, "", "encerramento inventado sai, o resto fica")
        longo = "Primeira frase curta do resumo. " + "palavra " * 60 + "final."
        intro, principal, _ = sinopse.validar({**self.bom, "principal": longo}, material)
        self.assertEqual(principal, "Primeira frase curta do resumo.")
        self.assertTrue(all(len(x) <= m for x, m in zip(
            sinopse.validar(self.bom, material), sinopse.LIMITES.values())))

    def test_noticia_policial_e_tratada_como_qualquer_outra(self):
        cliente, chamadas = self.cliente(self.bom)
        [materia] = self.materias("Ex-jogador é preso após agressão")
        materia.principal.resumo = "DETALHE-DO-CASO informado pelo veículo nesta tarde."
        cache = {materia.principal.url: {"sensivel": True, "v": sinopse.VERSAO}}  # marca antiga
        sinopse.gerar_com_ia([materia], cache, cliente, dia="hoje",
                             ler=lambda url: self.texto + " Segundo o boletim de ocorrência, houve agressão.")
        self.assertEqual(len(chamadas), 1)
        pagina = site.Pagina(CONFIG, [materia], AGORA).html()
        self.assertIn("DETALHE-DO-CASO", pagina)
        self.assertNotIn("apenas o título e as fontes", pagina)

    def test_resumo_que_fala_do_proprio_texto_e_rejeitado_e_refeito(self):
        for frase in ("O título promete mostrar o confronto.", "A reportagem trata das chapas eleitas.",
                      "Matéria traz como o rival chega."):
            self.assertIsNone(sinopse.validar({**self.bom, "principal": frase}, self.texto), frase)
        [materia] = self.materias("Corinthians anuncia reforço")
        cache = {materia.principal.url: {"v": sinopse.VERSAO,
                                         "resumo": ["A reportagem trata do reforço.", "Texto.", ""]}}
        self.assertEqual(sinopse.resumo_salvo(cache, materia.principal.url), ())
        cliente, chamadas = self.cliente(self.bom)
        self.gerar([materia], cache, cliente)
        self.assertEqual(len(chamadas), 1)

    def test_resumo_de_regras_antigas_e_refeito(self):
        cliente, chamadas = self.cliente(self.bom)
        [materia] = self.materias("Corinthians anuncia reforço")
        cache = {materia.principal.url: {"resumo": ["a", "b", ""]}}
        self.assertEqual(sinopse.resumo_salvo(cache, materia.principal.url), ())
        self.gerar([materia], cache, cliente)
        self.assertEqual(len(chamadas), 1)

    def test_modal_mostra_as_tres_partes_com_aviso(self):
        [materia] = self.materias("Corinthians anuncia reforço")
        materia.resumo_ia = ("Intro do resumo.", "Parte principal.", "Fecho com data.")
        pagina = site.Pagina(CONFIG, [materia], AGORA).html()
        for trecho in ("Intro do resumo.", "Parte principal.", "Fecho com data.",
                       "Resumo feito por inteligência artificial"):
            self.assertIn(trecho, pagina)


class Publicacao(unittest.TestCase):
    boas = [(f"fonte {i}", 10, "", 0.1) for i in range(10)]

    def test_coleta_boa_e_aprovada(self):
        self.assertEqual(saude.motivo_para_nao_publicar(self.boas, 80, {}), "")

    def test_bloqueio_de_muitos_portais_impede_a_publicacao(self):
        bloqueadas = self.boas[:5] + [("a", 0, "HTTPError: 403", 0.1)] * 3 + [("b", 0, "", 0.1)] * 2
        self.assertIn("5 de 10", saude.motivo_para_nao_publicar(bloqueadas, 80, {}))

    def test_edicao_quase_vazia_impede_a_publicacao(self):
        self.assertIn("só 3", saude.motivo_para_nao_publicar(self.boas, 3, {}))


class Escalacao(unittest.TestCase):
    """Caso real: o resumo trouxe só três nomes de uma matéria que tinha o time inteiro."""
    time = ("Hugo Souza; Matheuzinho, André Ramalho (João Pedro Tchoca), Gustavo Henrique e Fabrizio "
            "Angileri; Breno Bidon, André (Raniele) e Rodrigo Garro; Kaio César, Yuri Alberto (Memphis "
            "Depay) e Matheus Bidu")
    materia = ("O Corinthians terá força máxima em campo para enfrentar o Grêmio.\n"
               "A provável escalação para esta partida tem " + time + ".\n"
               "As baixas ficam por conta dos lesionados Gabriel Paulista, Zakaria Labyad e Kayke.")

    def test_time_completo_copiado_sem_mudar_nada(self):
        self.assertEqual(escalacao.achar_escalacao(self.materia), ("Provável escalação", self.time))

    def test_com_dois_times_cada_um_fica_no_seu(self):
        outro = ("Weverton; Gustavo Martins, Wallace, Kannemann e Marlon; Dodi, Cuellar e Edenilson; "
                 "Pavon, Braithwaite e Aravena")
        texto = self.materia + "\nJá o Grêmio deve ir a campo com " + outro + "."
        self.assertEqual(escalacao.achar_escalacao(texto)[1], self.time)
        self.assertEqual(escalacao.achar_escalacao(texto, "gremio")[1], outro)

    def test_lista_que_nao_e_escalacao_e_ignorada(self):
        relacionados = ("Os relacionados são Hugo, Kauê, Felipe, Matheus, André, Breno, Raniele, Garro, "
                        "Kaio, Yuri, Memphis, Vitinho e Talles.")
        self.assertIsNone(escalacao.achar_escalacao(relacionados))

    def test_campinho_poe_cada_um_do_lado_certo(self):
        lugares = {nome: (x, y) for nome, _, x, y in campo.posicoes(campo.montar(self.time))}
        self.assertEqual(len(lugares), 11)
        self.assertGreater(lugares["Matheuzinho"][0], 80, "lateral-direito à direita")
        self.assertLess(lugares["Fabrizio Angileri"][0], 20, "lateral-esquerdo à esquerda")
        self.assertGreater(lugares["Kaio César"][0], lugares["Matheus Bidu"][0])
        self.assertGreater(lugares["Hugo Souza"][1], lugares["Gustavo Henrique"][1])
        self.assertGreater(lugares["Breno Bidon"][1], lugares["Yuri Alberto"][1])

    def test_campinho_tem_as_marcacoes_do_campo(self):
        html = campo.desenhar(self.time)[0]
        for trecho in ('M30 565H710', 'r="91.5"', 'M168.4 40V205', 'M278.4 40V95', 'class="marcas"', "A14 14"):
            self.assertIn(trecho, html)

    def test_campinho_mantem_as_alternativas_como_na_fonte(self):
        html = campo.desenhar(self.time)[0]
        self.assertIn("<b>Yuri Alberto</b><small>(Memphis Depay)</small>", html)
        self.assertIn("<b>André Ramalho</b><small>(João Pedro Tchoca)</small>", html)

    def test_campinho_com_cinco_linhas_e_recusa_do_que_nao_fecha_onze(self):
        cinco = "Hugo; A, B, C e D; E e F; G, H e I; J"
        self.assertEqual(len(campo.posicoes(campo.montar(cinco))), 11)
        self.assertIsNone(campo.montar("Hugo; A, B e C; D e E"))
        self.assertEqual(campo.desenhar("texto qualquer"), ("", False))

    def test_modal_mostra_todos_os_jogadores(self):
        grupos, _ = dedup.agrupar([n("ge", "Escalação do Corinthians: Seedorf faz mistério")], VEICULOS)
        materias = edicao.montar_edicao(grupos, VEICULOS, AGORA, 48)
        escalacao.completar(materias, {}, lambda url: self.materia, facetas.foco)
        pagina = site.Pagina(CONFIG, materias, AGORA).html()
        for nome in ("Hugo Souza", "Matheuzinho", "João Pedro Tchoca", "Gustavo Henrique", "Fabrizio Angileri",
                     "Breno Bidon", "Raniele", "Rodrigo Garro", "Kaio César", "Memphis Depay", "Matheus Bidu"):
            self.assertIn(nome, pagina)

    def test_caso_real_materia_atualizada_com_corte_troca_a_escalacao(self):
        materias, cache = self.materias_de_escalacao(), {}
        escalacao.completar(materias, cache, lambda url: self.materia, facetas.foco)
        self.assertIn("Rodrigo Garro", materias[0].escalacao[1])
        nova = self.materia.replace("Rodrigo Garro", "Vitinho")
        escalacao.completar(materias, cache, lambda url: nova, facetas.foco)
        self.assertIn("Vitinho", materias[0].escalacao[1])
        self.assertNotIn("Rodrigo Garro", materias[0].escalacao[1])
        escalacao.completar(materias, cache, lambda url: "", facetas.foco)
        self.assertIn("Vitinho", materias[0].escalacao[1], "página fora do ar mantém a última lida")

    def materias_de_escalacao(self):
        grupos, _ = dedup.agrupar([n("ge", "Escalação do Corinthians: veja o time para enfrentar o Grêmio")], VEICULOS)
        return edicao.montar_edicao(grupos, VEICULOS, AGORA, 48)

    def test_resumo_so_e_refeito_quando_o_time_muda(self):
        materias, cache, chamadas = self.materias_de_escalacao(), {}, []
        corpo = {"introducao": "O Corinthians prepara o time.", "principal": "O treinador deve manter a base da equipe.",
                 "encerramento": ""}

        def create(**kwargs):
            chamadas.append(kwargs)
            return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(corpo))])

        cliente = SimpleNamespace(messages=SimpleNamespace(create=create))
        rodar = lambda: sinopse.gerar_com_ia(materias, cache, cliente, ler=lambda u: self.materia, dia="hoje")
        materias[0].escalacao = ("Provável escalação", "time A", "ge")
        rodar()
        rodar()
        self.assertEqual(len(chamadas), 1, "mesmo time: não paga de novo")
        materias[0].escalacao = ("Provável escalação", "time B", "ge")
        rodar()
        rodar()
        self.assertEqual(len(chamadas), 2)
        self.assertTrue(sinopse.resumo_salvo(cache, materias[0].principal.url))

    def test_lista_da_ia_so_vale_se_todos_os_itens_estiverem_na_materia(self):
        base = {"lista_titulo": "Desfalques", "lista": ["Gabriel Paulista", "Zakaria Labyad", "Kayke"]}
        self.assertEqual(sinopse.validar_lista(base, self.materia)[1], tuple(base["lista"]))
        self.assertEqual(sinopse.validar_lista({**base, "lista": ["Gabriel Paulista", "Romário"]}, self.materia), ())


class Aspas(unittest.TestCase):
    materia = ("Eleito presidente, Sérgio Janikian evitou falar sobre rebaixamento.\n"
               "“Não vou falar de rebaixamento porque isso não passa pela minha cabeça. Entendo ser um momento "
               "delicado esportivamente, mas os jogadores são capazes de reverter esse quadro”, afirmou.\n"
               "— Gosto muito do elenco e vamos trabalhar juntos até o fim — disse Seedorf.\n"
               "O dirigente assume o cargo em janeiro e promete auditoria nas contas do clube.")

    def validar(self, fala, autor="Sérgio Janikian"):
        return aspas.validar([{"fala": fala, "autor": autor}], self.materia)

    def test_fala_igual_a_da_reportagem_e_aceita(self):
        self.assertEqual(self.validar('"Não vou falar de rebaixamento porque isso não passa pela minha cabeça."'),
                         [("Não vou falar de rebaixamento porque isso não passa pela minha cabeça.", "Sérgio Janikian")])
        self.assertTrue(self.validar("Gosto muito do elenco e vamos trabalhar juntos até o fim", "Seedorf"))

    def test_fala_inventada_alterada_ou_cortada_e_recusada(self):
        for fala in ("Vamos evitar o rebaixamento custe o que custar neste ano.",
                     "Não vou falar de rebaixamento porque isso não me preocupa.",
                     "falar de rebaixamento porque isso não passa pela minha cabeça",
                     "Não vou falar de rebaixamento porque isso"):
            self.assertEqual(self.validar(fala), [], fala)

    def test_frase_do_reporter_e_autor_ausente_sao_recusados(self):
        self.assertEqual(self.validar("O dirigente assume o cargo em janeiro e promete auditoria nas contas do clube."), [])
        self.assertEqual(self.validar("Entendo ser um momento delicado esportivamente, mas os jogadores são capazes "
                                      "de reverter esse quadro", "Memphis"), [])

    def test_resumo_antigo_ganha_falas_sem_sumir_se_a_nova_tentativa_falhar(self):
        grupos, _ = dedup.agrupar([n("ge", "Presidente fala sobre o momento")], VEICULOS)
        materias = edicao.montar_edicao(grupos, VEICULOS, AGORA, 48)
        url = materias[0].principal.url
        cache = {url: {"v": sinopse.VERSAO, "listas": sinopse.VERSAO_DAS_LISTAS, "resumo": ["a.", "b.", ""],
                       "rodada": sinopse.RODADA_DE_TENTATIVAS}}
        recusa = SimpleNamespace(messages=SimpleNamespace(
            create=lambda **k: SimpleNamespace(stop_reason="refusal", content=[])))
        for _ in range(3):
            sinopse.gerar_com_ia(materias, cache, recusa, ler=lambda u: self.materia * 2, dia="hoje")
            self.assertEqual(sinopse.resumo_salvo(cache, url), ("a.", "b.", ""))
        self.assertEqual(cache[url]["aspas_v"], sinopse.VERSAO_DAS_ASPAS, "para de tentar")

    def test_modal_mostra_as_falas(self):
        grupos, _ = dedup.agrupar([n("ge", "Presidente fala sobre o momento")], VEICULOS)
        [materia] = edicao.montar_edicao(grupos, VEICULOS, AGORA, 48)
        materia.resumo_ia, materia.aspas = ("Intro.", "Principal.", ""), (("Uma fala conferida.", "Janikian"),)
        pagina = site.Pagina(CONFIG, [materia], AGORA).html()
        self.assertIn("O que disseram", pagina)
        self.assertIn("“Uma fala conferida.”", pagina)


class Gols(unittest.TestCase):
    """Caso real: matéria de gols atualizada durante Corinthians x Grêmio."""
    texto = ("O Corinthians enfrenta o Grêmio neste domingo.\n"
             "O primeiro gol do jogo foi marcado aos nove minutos de jogo pelo Corinthians. Yuri Alberto recebeu "
             "cruzamento de Kaio César e bateu rasteiro. Cinco minutos depois, foi a vez de Kaio marcar e fazer 2 a 0.\n"
             "Aos 17 minutos, Balbuena pegou errado na bola e acabou encobrindo o goleiro, fazendo 3 a 0. "
             "Nos acréscimos, Francis Amuzu diminuiu após rebote de Hugo Souza.")

    def resposta(self, quantos=4):
        todos = [("9", "Yuri Alberto", "Corinthians", False), ("14", "Kaio César", "Corinthians", False),
                 ("17", "Balbuena", "Corinthians", True), ("acréscimos", "Francis Amuzu", "Grêmio", False)]
        return {"mandante": "Corinthians", "visitante": "Grêmio", "gols": [
            {"minuto": m, "jogador": j, "time": t, "contra": c, "lance": f"Lance de {j}."}
            for m, j, t, c in todos[:quantos]]}

    def test_quatro_gols_minutos_gol_contra_e_placar(self):
        jogo = gols.validar(self.resposta(), self.texto)
        self.assertEqual(gols.placar(jogo), (3, 1))
        self.assertEqual([g["minuto"] for g in jogo["gols"]], ["9'", "14'", "17'", "acréscimos"])
        self.assertTrue(jogo["gols"][2]["contra"])

    def test_jogador_inventado_derruba_o_placar_e_minuto_sem_apoio_some(self):
        errado = self.resposta()
        errado["gols"][0]["jogador"] = "Romero"
        self.assertEqual(gols.validar(errado, self.texto), {})
        sem_apoio = self.resposta(1)
        sem_apoio["gols"][0]["minuto"] = "33"
        self.assertEqual(gols.validar(sem_apoio, self.texto)["gols"][0]["minuto"], "")

    copinha = ("O Corinthians venceu o Atlético-MG de virada por 3 a 2, pela Copinha feminina.\n"
               "⚽ Alice, aos 17' do 1ºT (Atlético-MG) ⚽ Dani, aos 51' do 1ºT (Corinthians) ⚽ Letícia, aos 8' do 2ºT "
               "(Corinthians) ⚽ Amaral, aos 43' do 2ºT (Corinthians)\n"
               "Alice abriu o placar. Dani empatou. Letícia virou. Minutos depois, Letícia voltou a marcar para "
               "ampliar. No final, Amaral diminuiu a desvantagem do Atlético-MG.")

    def jogo_da_copinha(self, time_do_amaral, minuto_da_segunda="43"):
        lances = [("17' 1ºT", "Alice", "Atlético-MG"), ("51' 1ºT", "Dani", "Corinthians"),
                  ("8' 2ºT", "Letícia", "Corinthians"), (minuto_da_segunda, "Letícia", "Corinthians"),
                  ("43' 2ºT", "Amaral", time_do_amaral)]
        return {"mandante": "Corinthians", "visitante": "Atlético-MG", "gols": [
            {"minuto": m, "jogador": j, "time": t, "contra": False, "lance": f"Gol de {j} número {i}."}
            for i, (m, j, t) in enumerate(lances)]}

    def test_caso_real_placar_que_contradiz_a_materia_e_recusado(self):
        self.assertEqual(gols.validar(self.jogo_da_copinha("Corinthians"), self.copinha), {})
        certo = gols.validar(self.jogo_da_copinha("Atlético-MG"), self.copinha)
        self.assertEqual(gols.placar(certo), (3, 2))
        self.assertEqual(certo["gols"][2]["minuto"], "8' 2ºT")
        self.assertEqual(certo["gols"][3]["minuto"], "", "o minuto 43 é de Amaral, não de Letícia")

    def test_quem_diminui_tem_de_estar_perdendo_mesmo_sem_resultado_na_abertura(self):
        sem_abertura = "Jogo da Copinha feminina.\n" + self.copinha.split("\n", 1)[1]
        self.assertEqual(gols.validar(self.jogo_da_copinha("Corinthians"), sem_abertura), {})

    def test_materia_de_gols_e_relida_e_a_ia_so_e_chamada_quando_muda(self):
        chamadas, versao = [], {"texto": self.texto.split("\nAos 17")[0] * 2, "gols": 2}

        def create(**k):
            chamadas.append(1)
            corpo = {"introducao": "Gols do jogo.", "principal": "O Corinthians saiu na frente.",
                     "encerramento": "", "lista_titulo": "", "lista": [], "aspas": [],
                     **self.resposta(versao["gols"])}
            return SimpleNamespace(stop_reason="end_turn",
                                   content=[SimpleNamespace(type="text", text=json.dumps(corpo))])

        cliente = SimpleNamespace(messages=SimpleNamespace(create=create))
        grupos, _ = dedup.agrupar([n("lance", "Veja gols em Corinthians x Grêmio: Kaio amplia")], VEICULOS)
        materias = edicao.montar_edicao(grupos, VEICULOS, AGORA, 48)
        url, cache = materias[0].principal.url, {}
        rodar = lambda: sinopse.gerar_com_ia(materias, cache, cliente, ler=lambda u: versao["texto"], dia="hoje")
        rodar()
        rodar()
        self.assertEqual((len(chamadas), gols.placar(sinopse.jogo_salvo(cache, url)[0])), (1, (2, 0)))
        versao.update(texto=self.texto, gols=4)
        rodar()
        rodar()
        self.assertEqual((len(chamadas), gols.placar(sinopse.jogo_salvo(cache, url)[0])), (2, (3, 1)))

    def test_modal_mostra_placar_e_gols(self):
        grupos, _ = dedup.agrupar([n("lance", "Veja gols em Corinthians x Grêmio")], VEICULOS)
        [materia] = edicao.montar_edicao(grupos, VEICULOS, AGORA, 48)
        materia.jogo, materia.jogo_lido_em = gols.validar(self.resposta(), self.texto), AGORA
        pagina = site.Pagina(CONFIG, [materia], AGORA).html()
        for trecho in ("<strong>3 x 1</strong>", "Francis Amuzu", "gol contra · gol do Corinthians", "Não é tempo real"):
            self.assertIn(trecho, pagina)

    def test_fala_sem_o_credito_do_reporter(self):
        for suja in ('Não passa pela minha cabeça", afirmou.', 'Não passa pela minha cabeça".',
                     "Não passa pela minha cabeça — disse Janikian."):
            self.assertEqual(aspas.arrumar(suja), "Não passa pela minha cabeça.", suja)


class JuizIA(unittest.TestCase):
    """A camada de IA com um cliente falso: nenhuma chamada real à API."""

    def cliente(self, stop_reason="end_turn"):
        chamadas = []

        def create(**kwargs):
            chamadas.append(kwargs)
            pares = json.loads(kwargs["messages"][0]["content"])
            texto = json.dumps({"vereditos": [{"par": p["par"], "mesma_historia": True} for p in pares]})
            return SimpleNamespace(stop_reason=stop_reason,
                                   content=[SimpleNamespace(type="text", text=texto)])

        return SimpleNamespace(messages=SimpleNamespace(create=create)), chamadas

    def noticias(self):
        return [n("ge", "Veja os relacionados do Grêmio"),
                n("terra", "Grêmio terá apenas um desfalque; confira a lista")]

    def test_veredito_junta_e_fica_em_cache(self):
        a, b = map(dedup.analisar, self.noticias())
        cliente, chamadas = self.cliente()
        cache = {}
        vereditos, aviso = juiz_ia.julgar([(a, b)], cache, cliente)
        juiz_ia.julgar([(a, b)], cache, cliente)
        self.assertEqual((aviso, len(chamadas)), ("", 1))
        grupos, _ = dedup.agrupar(self.noticias_de(a, b), VEICULOS, vereditos)
        self.assertEqual(len(grupos), 1)

    def noticias_de(self, a, b):
        return [a.noticia, b.noticia]

    def test_falha_da_ia_nao_derruba_o_site(self):
        a, b = map(dedup.analisar, self.noticias())
        cliente, chamadas = self.cliente("refusal")
        cache = {}
        for _ in range(3):
            vereditos, _aviso = juiz_ia.julgar([(a, b)], cache, cliente)
        self.assertEqual(list(vereditos.values()), [False], "na dúvida, mantém separadas")
        self.assertEqual(len(chamadas), 1, "não paga de novo pelo mesmo par")
        self.assertEqual(chamadas[0]["model"], "claude-haiku-5-5")
        self.assertFalse({"fallbacks", "betas"} & chamadas[0].keys())

    def test_teto_diario_da_analise_de_repetidas(self):
        a, b = map(dedup.analisar, self.noticias())
        cliente, chamadas = self.cliente()
        cache = {"_uso": {"dia": "hoje", "chamadas": 5}}
        with mock.patch.object(juiz_ia, "MAX_CHAMADAS_POR_DIA", 5):
            _, aviso = juiz_ia.julgar([(a, b)], cache, cliente, dia="hoje")
        self.assertEqual(chamadas, [])
        self.assertIn("teto", aviso)

    def test_ia_nao_passa_por_cima_de_veto(self):
        x, y = n("ge", "Corinthians vence o Santos por 2 a 0"), n("cnnbrasil", "Corinthians vence o Santos por 1 a 0")
        grupos, _ = dedup.agrupar([x, y], VEICULOS,
                                  {frozenset((dedup.url_canonica(x.url), dedup.url_canonica(y.url))): True})
        self.assertEqual(len(grupos), 2)


class ProximoJogo(unittest.TestCase):
    meutimao = ("O duelo será exibido com exclusividade pelo serviço de streaming Amazon Prime Video , ao vivo e com imagens.\n"
                "Os espectadores também poderão acompanhar a cobertura pelo Meu Timão , que oferecerá duas opções de "
                "acompanhamento em tempo real:\n"
                "Site: o portal disponibiliza uma narração lance a lance , com atualizações minuto a minuto.\n"
                "YouTube: a transmissão pelo canal do Meu Timão começa às 15h30, com narração ao vivo e sem imagens do confronto.")

    def noticia(self, veiculo, titulo="Corinthians x Remo: onde assistir ao jogo", dias=1):
        partida = agenda._horario("2026-12-03T00:30Z")
        return Noticia(titulo=titulo, url=f"https://{veiculo}.com/a-{dias}-{len(titulo)}", veiculo=veiculo,
                       publicado=partida - dias * 86400)

    def test_caso_real_so_entra_transmissao_com_imagens(self):
        self.assertEqual(agenda.canais_do_texto(self.meutimao), ["Prime Video"])
        outros = ("A transmissão em tempo real é no ge.\nA Rádio Globo transmite a partida.\n"
                  "Narração sem imagens: transmissão na ESPN.")
        self.assertEqual(agenda.canais_do_texto(outros), [])
        self.assertEqual(agenda.canais_do_texto("Onde assistir\nPremiere e ge tv"), ["ge tv", "Premiere"])

    def test_canal_precisa_de_dois_veiculos_e_ignora_outros_times_e_jogos_antigos(self):
        jogo = {"adversario": "Remo", "data": "2026-12-03T00:30Z"}
        textos = {"a": "A transmissão é do Premiere.", "b": "Transmissão: Premiere e SporTV.",
                  "c": "A transmissão é da Record."}
        noticias = [self.noticia(v) for v in "abc"]
        achada = agenda.transmissao(jogo, noticias, lambda url: textos[url[8]])
        self.assertEqual((achada["canais"], achada["veiculos"]), (["Premiere"], ["a", "b"]))
        fora = [self.noticia("a", "Corinthians x Remo pelo Paulista F: onde assistir"),
                self.noticia("b", "Corinthians x Remo Sub-20: onde assistir"),
                self.noticia("c", "Corinthians x Remo: onde assistir", dias=120),
                self.noticia("d", "Corinthians x Grêmio: onde assistir")]
        self.assertEqual(agenda.materias_de_transmissao(jogo, fora), [])

    def test_caso_real_remo_propaganda_e_frase_curta(self):
        """Lance! trouxe 'Clique para assistir no Premiere com Prime Video!'; o ge e a Gazeta têm frases curtas."""
        jogo = {"adversario": "Remo", "data": "2026-12-03T00:30Z"}
        paginas = {
            "ge": "<h1>Remo x Corinthians</h1><p>Premiere transmite ao vivo</p><p>Onde assistir</p><p>Transmissão: Premiere</p>"
                  "<p>Tempo real: o ge acompanha os lances (clique aqui).</p>",
            "gazetaesportiva": "<h1>Remo x Corinthians</h1><p>Onde assistir</p><p>A partida terá transmissão do Premiere.</p>",
            "lance": "<h1>Remo x Corinthians</h1><p>A partida terá transmissão do Premiere.</p>"
                     "<p>Clique para assistir no Premiere com Prime Video!</p>",
            "jovempan": "<h1>Remo x Corinthians</h1><p>O torcedor pode acompanhar a partida por Premiere (pay-per-view) "
                        "e Globoplay (streaming).</p>",
            "meutimao": "<h1>Remo x Corinthians</h1><p>A Rede Globo exibirá o confronto gratuitamente em sinal aberto para "
                        "grande parte do país.</p>",
            "centraldotimao": "<h1>Remo x Corinthians</h1><p>Poderão assistir exclusivamente pela TV Globo (em algumas "
                              "regiões) e no Premiere.</p>"}
        noticias = [self.noticia(v) for v in paginas]
        achada = agenda.transmissao(jogo, noticias, lambda url: agenda.texto_de_transmissao(paginas[url[8:].split(".")[0]]))
        self.assertEqual(achada["canais"], ["TV Globo (algumas regiões)", "Premiere"], "Prime Video era propaganda")
        self.assertIn("meutimao", achada["veiculos"])
        self.assertNotIn("Prime Video", " ".join(achada["canais"]))

    def test_globo_aberta_vem_com_a_ressalva_quando_a_maioria_a_cita(self):
        jogo = {"adversario": "Remo", "data": "2026-12-03T00:30Z"}
        textos = {"a": "Poderá assistir pela TV Globo (em algumas regiões) e no Premiere.",
                  "b": "A Globo transmite em sinal aberto, exceto em Santos, e o Premiere também.",
                  "c": "Transmissão: Premiere."}
        achada = agenda.transmissao(jogo, [self.noticia(v) for v in textos], lambda url: textos[url[8]])
        self.assertEqual(achada["canais"], ["TV Globo (algumas regiões)", "Premiere"])

    def test_frase_sobre_outro_jogo_nao_conta(self):
        texto = "Corinthians x Grêmio tem transmissão do Prime Video. Para o Remo, a transmissão é do Premiere."
        self.assertEqual(agenda.canais_do_texto(texto, "Remo"), ["Premiere"])

    def test_estados_da_frase_real_da_trivela_sem_cidades_nem_excecoes(self):
        frase = ("A partida terá transmissão ao vivo na Globo (TV Aberta) para São Paulo (exceto as cidades de Santos, "
                 "Sorocaba, Itapetininga e São José do Rio Preto), Pará (exceto Santarém) e Paraná, além do Premiere "
                 "(Streaming).")
        self.assertEqual(agenda.estados_da_frase(frase), ["SP", "PA", "PR"])
        self.assertEqual(agenda.canais_do_texto(frase, "Remo"), ["TV Globo (SP, PA, PR)", "Premiere"])
        self.assertEqual(agenda.estados_da_frase("Vai passar para parte do país, mas não em Minas Gerais nem Bahia."),
                         ["MG", "BA"])
        self.assertEqual(agenda.estados_da_frase("A Globo exibe para grande parte do país."), [])

    def test_regiao_com_estados_vale_mais_que_a_generica_e_a_cbf_herda_a_ressalva(self):
        jogo = {"adversario": "Remo", "data": "2026-12-03T00:30Z"}
        textos = {"a": "Poderão assistir pela TV Globo (em algumas regiões) e no Premiere.",
                  "b": "A Globo transmite para São Paulo, Pará e Paraná, exceto em Santarém, e o Premiere também."}
        achada = agenda.transmissao(jogo, [self.noticia(v) for v in textos], lambda url: textos[url[8]])
        self.assertEqual(achada["canais"], ["TV Globo (SP, PA, PR)", "Premiere"])

    def test_cbf_canais_do_campo_oficial_do_jogo(self):
        casos = {"Jogo: 380 Globo, Premiere Remo X Confira lista de gols Corinthians": ["TV Globo", "Premiere"],
                 "Jogo: 370 Premiere, Record, YouTube / Cazé TV Chapecoense 3 X 0 Confira": ["Premiere", "Record", "CazéTV"],
                 "Jogo: 2 Amazon Prime Botafogo 4 X 0 Confira": ["Prime Video"],
                 "Jogo: 3 GE TV, Globo, Premiere São Paulo 2 X 1 Confira": ["ge tv", "TV Globo", "Premiere"]}
        mandantes = ["Remo", "Chapecoense", "Botafogo", "São Paulo"]
        for (texto, esperado), mandante in zip(casos.items(), mandantes):
            self.assertEqual(agenda.canais_da_cbf(texto, mandante), esperado)
        self.assertEqual(agenda.canais_da_cbf("Página sem o campo do jogo", "Remo"), [])

    def test_cbf_manda_e_as_materias_dao_a_ressalva_regional(self):
        jogo = {"id": "1", "data": "2026-12-03T00:30Z", "campeonato": "Brasileirão", "adversario": "Remo",
                "mandante": {"nome": "Remo"}, "visitante": {"nome": "Corinthians"}}
        evento = {"id": "1", "date": "2026-12-03T00:30Z", "competitions": [{"competitors": [
            {"homeAway": "home", "team": {"id": "9", "displayName": "Remo"}},
            {"homeAway": "away", "team": {"id": "874", "displayName": "Corinthians"}}],
            "status": {"type": {"state": "pre"}}}]}

        anteriores = [{**evento, "id": f"a{i}", "date": f"2026-{4 + i // 10:02d}-{1 + i % 10:02d}T00:30Z",
                       "competitions": [{**evento["competitions"][0], "status": {"type": {"state": "post"}}}]}
                      for i in range(37)]

        def agenda_falsa(url):          # 37 jogos anteriores: o de dezembro é a rodada 38
            return {"events": [*anteriores, evento]} if "/bra.1/" in url else {"events": []}

        pagina = ("Campeonato Brasileiro | Rodada 38 | Jogo: 380 Globo, Premiere Remo X Corinthians "
                  "Escala de Árbitros")
        paginas = {}

        def cbf(url):
            paginas[url] = pagina if url.endswith("/832270") else ""
            return paginas[url]

        noticias = [self.noticia(v) for v in ("central", "trivela")]
        textos = {"central": "Poderão assistir pela TV Globo (em algumas regiões) e no Premiere.",
                  "trivela": "A Globo transmite, exceto em Santos, e o Premiere também."}
        achado = agenda.atualizar({}, noticias, agenda._horario("2026-11-30T12:00Z"),
                                  lambda url: textos[url[8:].split(".")[0]], agenda_falsa, cbf)
        self.assertEqual(achado["transmissao"]["canais"], ["TV Globo (algumas regiões)", "Premiere"])
        self.assertEqual((achado["transmissao"]["veiculos"], achado["cbf_id"]), (["CBF"], 832270))
        self.assertEqual(sum(1 for u in paginas if u.endswith("/832270")), 1)

    def test_escolhe_o_proximo_jogo_nao_iniciado_e_guarda_o_conhecido_se_a_fonte_falhar(self):
        def evento(n, data, estado):
            times = [{"homeAway": lado, "team": {"id": i, "displayName": nome}}
                     for lado, i, nome in (("home", "1", "Remo"), ("away", "874", "Corinthians"))]
            return {"id": n, "date": data, "competitions": [{"competitors": times, "status": {"type": {"state": estado}}}]}

        agora = agenda._horario("2026-11-29T22:00Z")

        def ler(url):
            if "/bra.1/" in url:
                return {"events": [evento(1, "2026-11-29T21:30Z", "in"), evento(2, "2026-12-03T00:30Z", "pre")]}
            return {"events": [evento(3, "2027-01-10T20:00Z", "pre")] if "paulista" in url else []}

        jogo = agenda.atualizar({}, [], agora, lambda url: "", ler, lambda url: "")
        self.assertEqual((jogo["id"], jogo["adversario"], jogo["campeonato"]), ("2", "Remo", "Brasileirão"))

        def sem_brasileirao(url):
            if "/bra.1/" in url:
                raise OSError("fora do ar")
            return ler(url)

        self.assertEqual(agenda.atualizar(jogo, [], agora, lambda url: "", sem_brasileirao, lambda url: "")["id"], "2")


class ManchetesDeJogo(unittest.TestCase):
    inicio = agenda._horario("2026-11-29T21:30Z")

    def jogo(self, estado):
        return {"id": "9", "data": "2026-11-29T21:30Z", "estado": estado, "adversario": "Grêmio",
                "mandante": {"nome": "Corinthians"}, "visitante": {"nome": "Grêmio"}}

    def materia(self, titulo, minutos, importancia=1.0, editoria="futebol", imagem="foto.jpg"):
        n = Noticia(titulo=titulo, url=f"https://a.com/{abs(hash(titulo))}", veiculo="ge",
                    publicado=self.inicio + minutos * 60)
        return SimpleNamespace(principal=n, adicionais=[], editoria=editoria, importancia=importancia, imagem=imagem)

    def edicao_do_dia(self):
        return [self.materia("Sergio Janikian é eleito presidente do Corinthians", -900, 9.0),
                self.materia("Corinthians x Grêmio: onde assistir ao vivo e escalações", -200, 5.0),
                self.materia("AO VIVO: siga Corinthians x Grêmio pelo Brasileirão", -60, 1.0),
                self.materia("Corinthians vence o Grêmio e respira no Brasileirão", 125, 2.0),
                self.materia("Ficha técnica: Corinthians 3 x 1 Grêmio", 126, 7.0),
                self.materia("Técnico analisa duelo do Corinthians com o Grêmio", 150, 4.0),
                self.materia("Corinthians vence o Grêmio no feminino pela Copa Paulista F", 130, 8.0, "feminino"),
                self.materia("Corinthians vence o Grêmio no Sub-20", 130, 8.0)]

    def test_ao_vivo_vale_acima_da_pontuacao(self):
        manchete, reserva, _ = destaque.definir(self.edicao_do_dia(), [self.jogo("in")], self.inicio + 1800)
        self.assertTrue(manchete.principal.titulo.startswith("AO VIVO"))
        self.assertEqual(reserva[1], "9")

    def test_pos_jogo_poe_o_resultado_na_frente_e_ignora_feminino_e_base(self):
        manchete, reserva, _ = destaque.definir(self.edicao_do_dia(), [self.jogo("post")], self.inicio + 3 * 3600)
        self.assertEqual(manchete.principal.titulo, "Corinthians vence o Grêmio e respira no Brasileirão")
        self.assertIsNone(reserva)

    def test_pos_jogo_acaba_depois_de_doze_horas_e_antes_do_jogo_so_prepara_o_ao_vivo(self):
        depois = self.inicio + destaque.DURACAO + destaque.HORAS_DE_POS_JOGO * 3600 + 60
        self.assertEqual(destaque.definir(self.edicao_do_dia(), [self.jogo("post")], depois)[:2], (None, None))
        manchete, reserva, _ = destaque.definir(self.edicao_do_dia(), [self.jogo("pre")], self.inicio - 3600)
        self.assertIsNone(manchete)
        self.assertTrue(reserva[0].principal.titulo.startswith("AO VIVO"))

    def test_jogo_guardado_como_ao_vivo_vence_com_o_tempo(self):
        self.assertEqual(destaque.envelhecer([self.jogo("in")], self.inicio + 4 * 3600)[0]["estado"], "post")


class ResultadoDoJogo(Base):
    reais = [("metropoles", "Corinthians vence o Grêmio e afunda o Tricolor na zona de rebaixamento"),
             ("meutimao", "Ficha técnica: Corinthians 3 x 1 Grêmio"),
             ("band", "Corinthians vence o Grêmio por 3 a 1"),
             ("gazetaesportiva", "Corinthians vence, afunda Grêmio e encaminha permanência na Série A"),
             ("meutimao", "Corinthians vence o Grêmio com início avassalador e encaminha permanência na elite do Brasileirão"),
             ("espn", "Corinthians 3 x 1 Grêmio: veja os gols da vitória do Timão no Brasileirão"),
             ("lance", "Corinthians domina Grêmio e respira na fuga do rebaixamento")]

    def textos(self, pares):
        return [Noticia(titulo=t, url=f"https://{v}.com/{i}", veiculo=v, publicado=1_795_000_000 + i * 60)
                for i, (v, t) in enumerate(pares)]

    def grupos(self, pares):
        veiculos = json.loads((Path(__file__).parents[1] / "config" / "fontes.json").read_text(encoding="utf-8"))["veiculos"]
        return dedup.agrupar(self.textos(pares), veiculos)[0]

    def test_caso_real_o_mesmo_resultado_vira_uma_so_materia(self):
        grupos = self.grupos(self.reais)
        self.assertEqual([len(g.membros) for g in grupos], [7])

    def test_notas_coletiva_gols_e_outro_adversario_continuam_separados(self):
        outros = [("ge", "Atuações do Corinthians: ataque dá show em vitória contra o Grêmio; dê suas notas"),
                  ("lance", "Diniz elogia ataque após Corinthians vencer o Grêmio"),
                  ("espn", "Corinthians vence o Remo por 2 a 0")]
        grupos = self.grupos(self.reais + outros)
        self.assertEqual(sorted(len(g.membros) for g in grupos), [1, 1, 1, 7])

    def test_materia_de_antes_do_jogo_nao_entra_no_grupo_do_resultado(self):
        antes = ("trivela", "Corinthians pode encaminhar permanência na Série A em duelo direto contra o Grêmio; veja tabela")
        grupos = self.grupos([antes, self.reais[3], self.reais[0]])
        self.assertEqual(sorted(len(g.membros) for g in grupos), [1, 2])

    def test_remo_adversario_e_futebol_principal(self):
        for titulo in ("Corinthians vence o Remo por 2 a 0", "Remo x Corinthians: onde assistir",
                       "Corinthians divulga relacionados para enfrentar o Remo"):
            self.assertEqual(facetas.modalidade(self.textos([("ge", titulo)])[0]), "principal", titulo)
        regata = self.textos([("ge", "Remadores do Corinthians vencem regata")])[0]
        self.assertEqual(facetas.modalidade(regata), "outras")


class Notas(unittest.TestCase):
    @staticmethod
    def pagina(quantos=9, nota="6.5"):
        nomes = ["Hugo Souza", "Matheuzinho", "André Ramalho", "Gustavo Henrique", "Angileri", "Breno Bidon",
                 "Carrillo", "Raniele", "Kaio César", "Yuri Alberto"]
        cartao = ('<li class="card-player" data-atleta-id="1"> <div class="card-player__header" data-name-player="{n}" '
                  'data-pos-player="MEI"></div><span class="describe"> nota ge </span> <span class="big '
                  'card-player__scores__score__value-ge-score__value"> {v} </span><span class="describe"> público </span>'
                  '<span class="big card-player__scores__score__value-public-score__value"> 2.0 </span>'
                  '<div class="card-player__resume"> <p>Fez boa partida e ajudou bastante a equipe no setor.</p> </div> </li>')
        return "<ul>" + "".join(cartao.format(n=n, v=nota) for n in nomes[:quantos]) + "</ul>"

    def test_copia_a_nota_do_veiculo_e_nao_a_do_publico(self):
        achados = notas.cartoes(self.pagina())
        self.assertEqual(len(achados), 9)
        self.assertEqual(achados[0][:3], ("Hugo Souza", "MEI", "6,5"))
        self.assertEqual(notas.cartoes(self.pagina(quantos=3)), [], "leitura incompleta não é mostrada")
        self.assertEqual(notas.cartoes(self.pagina(nota="65")), [])

    def test_a_ia_recebe_cada_comentario_com_nome_e_nota(self):
        self.assertIn("Hugo Souza (MEI), nota 6,5: Fez boa partida", sinopse.extrair_texto(self.pagina()))

    def test_modal_mostra_a_lista_e_resumo_antigo_de_atuacoes_e_refeito(self):
        grupos, _ = dedup.agrupar([n("ge", "Atuações do Corinthians: ataque dá show; dê suas notas")], VEICULOS)
        [materia] = edicao.montar_edicao(grupos, VEICULOS, AGORA, 48)
        notas.completar([materia], {}, ler=lambda url: self.pagina())
        pagina = site.Pagina(CONFIG, [materia], AGORA).html()
        self.assertIn('class="notas"', pagina)
        self.assertIn("<b>Yuri Alberto</b>", self.pagina_com_dez(materia))
        antigo = {"resumo": ["a", "b", "c"], "v": sinopse.VERSAO, "listas": sinopse.VERSAO_DAS_LISTAS}
        self.assertTrue(sinopse._desatualizado(antigo, materia.principal.titulo))
        self.assertFalse(sinopse._desatualizado(antigo, "Corinthians treina"))

    def pagina_com_dez(self, materia):
        materia.notas = ()
        notas.completar([materia], {}, ler=lambda url: self.pagina(quantos=10))
        return site.Pagina(CONFIG, [materia], AGORA).html()


class Contato(unittest.TestCase):
    destino = "https://script.google.com/macros/s/ENSAIO/exec"

    def montar(self, destino):
        grupos, _ = dedup.agrupar([n("ge", "Corinthians anuncia reforço para a temporada")], VEICULOS)
        materias = edicao.montar_edicao(grupos, VEICULOS, AGORA, 48)
        config = {**CONFIG, "site": {**CONFIG["site"], "contato": destino}}
        return site.Pagina(config, materias, AGORA)

    def test_sem_o_servico_de_envio_o_menu_nao_oferece_formulario_que_nao_funciona(self):
        for destino in ("", "https://outro.exemplo/form"):
            montagem = self.montar(destino)
            self.assertNotIn("Contate-nos", montagem.html())
            self.assertEqual(montagem.contato_html(), "")

    def test_menu_e_formulario_com_os_tres_campos_e_limite(self):
        montagem = self.montar(self.destino)
        self.assertIn('<a href="contato.html">Contate-nos</a></nav>', montagem.html())
        pagina = montagem.contato_html()
        for trecho in ('id="nome"', 'type="email"', 'maxlength="1000"', f'action="{self.destino}"',
                       'src="contato.js"', 'href="index.html"'):
            self.assertIn(trecho, pagina)
        for trecho in ("placar.js", "leitor.js", 'id="ao-vivo"', "<template"):
            self.assertNotIn(trecho, pagina)

    def test_script_monta_o_corpo_pedido_e_nao_guarda_endereco_de_ninguem(self):
        codigo = (Path(__file__).parents[1] / "contato" / "enviar-email.gs").read_text(encoding="utf-8")
        self.assertIn("body: 'Mensagem de: ' + nome + ' - ' + email + '\\n' + mensagem", codigo)
        self.assertIn("mensagem.length > 1000", codigo)
        self.assertNotRegex(codigo, r"[\w.]+@(gmail|hotmail|outlook)\.")


class PosicoesPeloHistorico(unittest.TestCase):
    # o mesmo caso da captura: a reportagem lista os homens de frente em outra ordem
    time = ("Hugo Souza; Matheuzinho, André Ramalho, Gustavo Henrique e Fabrizio Angileri (Hugo); "
            "Carrillo (Raniele), Breno Bidon e Rodrigo Garro; Matheus Bidu (Dieguinho), Kaio César e Yuri Alberto")
    titulares = {"Hugo Souza": "G", "Mateuzinho": "RB", "André Ramalho": "CD-R", "Gustavo Henrique": "CD-L",
                 "Fabrizio Angileri": "LB", "Breno Bidon": "LM", "André": "RM", "Kaio": "AM-R", "Rodrigo Garro": "AM",
                 "Matheus Bidu": "AM-L", "Yuri Alberto": "F"}

    def historico(self):
        antigo = {**self.titulares, "André Carrillo": "RM", "Matheus Bidu": "LB"}
        del antigo["André"]
        return posicoes.historico({"2": {"data": "2026-11-29", "titulares": self.titulares},
                                   "1": {"data": "2026-11-19", "titulares": antigo}})

    def lugares(self, time=None):
        return {nome: (x, y) for nome, _, x, y in
                campo.posicoes_habituais(campo.montar(time or self.time), self.historico())}

    def test_caso_real_cada_um_no_seu_lado(self):
        l = self.lugares()
        self.assertEqual(l["Yuri Alberto"], (50, 11.0), "centroavante")
        self.assertLess(l["Matheus Bidu"][0], l["Rodrigo Garro"][0])
        self.assertEqual(l["Rodrigo Garro"][0], 50, "meia por dentro")
        self.assertGreater(l["Kaio César"][0], 50, "aberto pela direita")
        self.assertGreater(l["Carrillo"][1], l["Rodrigo Garro"][1], "volante fica atrás do meia")
        self.assertLess(l["Breno Bidon"][0], l["Carrillo"][0])
        self.assertLess(l["Fabrizio Angileri"][0], l["Gustavo Henrique"][0])
        self.assertGreater(l["Matheuzinho"][0], l["André Ramalho"][0])

    def test_caso_real_com_dois_de_frente_um_recua_para_meia(self):
        historico = self.historico()
        historico["Memphis Depay"] = [(1.0, posicoes.MEIA, 0), (0.8, posicoes.ATAQUE, 0), (0.64, posicoes.ATAQUE, 0)]
        time = self.time.replace("e Rodrigo Garro", "e André").replace("Carrillo (Raniele), Breno Bidon e André",
                                                                       "Carrillo e Breno Bidon").replace(
            "Kaio César e Yuri Alberto", "Kaio César, Memphis Depay e Yuri Alberto").replace("Matheus Bidu (Dieguinho), ", "Matheus Bidu, ")
        time = ("Hugo Souza; Matheuzinho, André Ramalho, Gustavo Henrique e Angileri; Carrillo e Breno Bidon; "
                "Matheus Bidu, Kaio César, Memphis Depay e Yuri Alberto")
        l = {nome: (x, y) for nome, _, x, y in campo.posicoes_habituais(campo.montar(time), historico)}
        self.assertEqual(l["Yuri Alberto"], (50, 11.0))
        self.assertEqual(l["Memphis Depay"], (50, 31.0))
        self.assertEqual((l["Matheus Bidu"][0], l["Kaio César"][0]), (18, 82))

    def test_caso_real_o_meia_central_fica_no_meio_e_o_ponta_mais_antigo_mantem_o_lado(self):
        historico = self.historico()
        historico["Dieguinho"] = [(0.5, posicoes.MEIA, 2)]
        time = ("Hugo Souza; Matheuzinho, André Ramalho, Gustavo Henrique e Matheus Bidu; Carrillo e Breno Bidon; "
                "Kaio César, Rodrigo Garro, Dieguinho e Yuri Alberto")
        l = {nome: x for nome, _, x, y in campo.posicoes_habituais(campo.montar(time), historico)}
        self.assertEqual((l["Dieguinho"], l["Rodrigo Garro"], l["Kaio César"]), (18, 50, 82))

    def test_quem_aparece_na_defesa_da_reportagem_joga_de_lateral(self):
        com_bidu_atras = self.time.replace("e Fabrizio Angileri (Hugo)", "e Matheus Bidu").replace(
            "Matheus Bidu (Dieguinho)", "Dieguinho")
        l = self.lugares(com_bidu_atras)
        self.assertEqual(l["Matheus Bidu"][0], min(x for x, _ in l.values()))
        self.assertGreater(l["Matheus Bidu"][1], 60)

    def test_sem_historico_suficiente_volta_a_ordem_do_texto(self):
        outro = "A; B, C, D e E; F, G e H; I, J e K"
        self.assertIsNone(campo.posicoes_habituais(campo.montar(outro), self.historico()))
        self.assertFalse(campo.desenhar(outro, self.historico())[1])
        self.assertTrue(campo.desenhar(self.time, self.historico())[1])

    def test_nome_duvidoso_nao_e_adivinhado(self):
        self.assertEqual(posicoes.reconhecer("André", ["André", "André Ramalho"]), "André")
        self.assertIsNone(posicoes.reconhecer("André", ["André Carrillo", "André Ramalho"]))
        self.assertEqual(posicoes.reconhecer("Carrillo", ["André Carrillo", "André"]), "André Carrillo")


if __name__ == "__main__":
    unittest.main()
