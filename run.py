"""Uso:
  python run.py                 gera o site uma vez em public/
  python run.py servir          abre em http://127.0.0.1:8000 e atualiza a cada 10 min
  opções: --resumos-ia  --ia  --porta 8000  --intervalo 10  --abrir  --offline
"""
import argparse
import functools
import shutil
import sys
import threading
import time
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from timao import agenda, armazenamento as arq
from timao import coletor, datas, dedup, destaque, edicao, escalacao, facetas, juiz_ia, midia, notas, posicoes, relatorio, saude as saude_mod, sinopse
from timao.bloqueio import Bloqueio
from timao.site import Pagina

RAIZ = Path(__file__).resolve().parent
DADOS, PUBLICO = RAIZ / "data", RAIZ / "public"


def gerar(usar_ia=False, offline=False, publicacao=False, resumos_ia=False):
    config = arq.ler_json(RAIZ / "config" / "fontes.json", None)
    if config is None:
        raise SystemExit("config/fontes.json ausente ou com erro de sintaxe")
    veiculos = config["veiculos"]
    agora = time.time()

    novas, saude = [], []
    if not offline:
        novas, saude = coletor.coletar(config)
        if not novas:
            print("Nenhuma fonte respondeu; a edição anterior foi mantida.")
            return False
    relevantes = [n for n in novas if facetas.eh_relevante(n)]
    arquivo = arq.atualizar_arquivo(DADOS / "arquivo.json", relevantes, agora)
    # itens antigos do Google News (data não confiável) são ignorados
    arquivo = [n for n in arquivo if n.veiculo in veiculos and not n.via_google
               and not coletor.eh_pago(n.url, config) and facetas.eh_relevante(n)]
    janela = config["site"]["janela_horas"]
    cache_datas = arq.ler_json(DADOS / "datas.json", {})
    consultar = (lambda url: None) if offline else datas._consultar
    arquivo, antigas = datas.verificar(arquivo, cache_datas, agora, janela, consultar)
    arq.gravar_json(DADOS / "datas.json", cache_datas)

    grupos, duvidas = dedup.agrupar(arquivo, veiculos)
    aviso_ia = ""
    if usar_ia and duvidas:
        cache = arq.ler_json(DADOS / "ia_cache.json", {})
        vereditos, aviso_ia = juiz_ia.julgar(duvidas, cache)
        arq.gravar_json(DADOS / "ia_cache.json", cache)
        if vereditos:
            grupos, duvidas = dedup.agrupar(arquivo, veiculos, vereditos)

    bloqueio = Bloqueio(config.get("assuntos_bloqueados", []))
    grupos, removidos = bloqueio.limpar(grupos)
    duvidas = [(a, b) for a, b in duvidas
               if not bloqueio.barra(a.noticia) and not bloqueio.barra(b.noticia)]

    materias = edicao.montar_edicao(grupos, veiculos, agora, janela)
    if publicacao:  # coleta ruim não substitui o que está no ar
        motivo = saude_mod.motivo_para_nao_publicar(saude, len(materias), config)
        arq.gravar_texto(DADOS / "saude.md", saude_mod.relatorio(saude, len(materias), motivo))
        if motivo:
            print(f"Edição não publicada: {motivo}.")
            return False
    for falha in (s for s in saude if s[2]):
        print(f"  fonte com falha: {falha[0]}: {falha[2]}")
    midia.completar_imagens([m.principal for m in materias if not m.imagem])
    for m in materias:
        m.imagem = m.imagem or m.principal.imagem
        if bloqueio.foto_proibida(m.imagem):  # inclui capas buscadas agora há pouco
            m.imagem = m.principal.imagem = ""
    arq.atualizar_arquivo(DADOS / "arquivo.json", [m.principal for m in materias], agora)

    trechos = arq.ler_json(DADOS / "trechos.json", {})
    if not offline:
        sinopse.gerar_trechos(materias, trechos)
        arq.gravar_json(DADOS / "trechos.json", trechos)
    for m in materias:
        m.trechos = tuple(trechos.get(m.principal.url, []))

    times = arq.ler_json(DADOS / "escalacoes.json", {})
    if not offline:  # cópia direta da matéria, sem IA e sem custo
        escalacao.completar(materias, times, sinopse.texto_da_pagina, facetas.foco)
        arq.gravar_json(DADOS / "escalacoes.json", times)
        print(f"  escalações completas: {sum(1 for m in materias if m.escalacao)}")

    avaliacoes = arq.ler_json(DADOS / "notas.json", {})
    if not offline:  # cópia direta das notas, sem IA e sem custo
        notas.completar(materias, avaliacoes)
        arq.gravar_json(DADOS / "notas.json", avaliacoes)
        print(f"  matérias com lista de notas: {sum(1 for m in materias if m.notas)}")

    sinopses = arq.ler_json(DADOS / "sinopses.json", {})
    if usar_ia or resumos_ia:
        aviso_sinopse = sinopse.gerar_com_ia(materias, sinopses,
                                             revisoes=config.get("resumos_a_refazer", {}))
        arq.gravar_json(DADOS / "sinopses.json", sinopses)
        aviso_ia = "; ".join(a for a in (aviso_ia, aviso_sinopse) if a)
    for m in materias:  # resumos já pagos continuam valendo mesmo sem a opção
        if m.principal.url in config.get("resumos_bloqueados", []):
            continue            # resumo conferido e reprovado: vale a versão sem IA
        resumo = sinopse.resumo_salvo(sinopses, m.principal.url,
                                      config.get("resumos_a_refazer", {}).get(m.principal.url, 0))
        if resumo and not any(bloqueio.titulo_do_rival(parte) for parte in resumo if parte):
            m.resumo_ia = resumo
            m.fonte_resumo = sinopse.fonte_do_resumo(sinopses, m.principal.url)
            m.jogo, m.jogo_lido_em = sinopse.jogo_salvo(sinopses, m.principal.url)
            m.aspas = tuple(f for f in sinopse.aspas_salvas(sinopses, m.principal.url)
                            if not bloqueio.titulo_do_rival(f[0]))
            lista = sinopse.lista_salva(sinopses, m.principal.url)
            if lista and not any(bloqueio.titulo_do_rival(item) for item in lista[1]):
                m.lista_ia = lista
    if usar_ia or resumos_ia:
        com_resumo = sum(1 for m in materias if m.resumo_ia)
        print(f"  IA: {sum(1 for m in materias if m.aspas)} notícias com falas")
        print(f"  IA: {com_resumo} notícias com resumo; chamadas de resumo hoje: "
              f"{sinopses.get('_uso', {}).get('chamadas', 0)}")
        print(f"  IA sem resumo -> {sinopse.por_que_sem_resumo(materias, sinopses)}")
        novos = [m for m in materias if m.resumo_ia and sinopses.get(m.principal.url, {}).get("v") == sinopse.VERSAO]
        pequenos = [m for m in novos if sinopse.curtos(m.resumo_ia)]
        totais = sorted(sum(map(len, m.resumo_ia)) for m in novos)
        print(f"  tamanho dos resumos: {len(novos)} na regra nova; {len(novos) - len(pequenos)} com 100/300/100 ou "
              f"mais; {len(pequenos)} abaixo; mediana {totais[len(totais) // 2] if totais else 0} caracteres")
        for m in pequenos[:15]:
            print(f"  abaixo do tamanho {[len(p) for p in m.resumo_ia]} {m.principal.url}")
        for m in [m for m in materias if not m.resumo_ia][:20]:
            estado = sinopses.get(m.principal.url, {})
            print(f"  sem resumo [tentativas {estado.get('tentativas', 0)}] {m.principal.url} -> "
                  f"{sinopse.diagnostico(m.principal.url)}")

    proximo = arq.ler_json(DADOS / "proximo.json", {})
    if not offline:     # sem IA: agenda da ESPN e canais lidos das matérias de "onde assistir"
        proximo = agenda.atualizar(proximo, arquivo, agora, agenda.texto_da_pagina_de_transmissao)
        arq.gravar_json(DADOS / "proximo.json", proximo)
        for linha in agenda.REGISTRO:
            print(f"    transmissão, leitura de matéria -> {linha}")
    if not agenda.ainda_vale(proximo, agora):
        proximo = {}
    if proximo:
        canais = proximo.get("transmissao", {})
        proximo = {**proximo, "transmissao": {"canais": canais.get("canais", []), "veiculos": [
            veiculos[v]["nome"] if v in veiculos else v for v in canais.get("veiculos", [])]}}
        print(f"  próximo jogo: {proximo['mandante']['nome']} x {proximo['visitante']['nome']} em {proximo['data']}; "
              f"transmissão: {', '.join(proximo['transmissao']['canais']) or 'a confirmar'}")
    else:
        print("  próximo jogo: não informado pela agenda")

    # manchete dos jogos do masculino profissional: ao vivo e pós-jogo passam na frente da pontuação
    jogos = arq.ler_json(DADOS / "jogos.json", [])
    if not offline:
        novos = destaque.jogos_do_clube()
        jogos = novos or destaque.envelhecer(jogos, agora)
        arq.gravar_json(DADOS / "jogos.json", jogos)
    manchete, capa_ao_vivo, explicacao = destaque.definir(materias, jogos, agora)
    # onde cada um joga, pelos titulares dos últimos jogos (para o campinho das escalações)
    atuacoes = arq.ler_json(DADOS / "posicoes.json", {})
    if not offline:
        atuacoes = posicoes.atualizar(atuacoes, jogos)
        arq.gravar_json(DADOS / "posicoes.json", atuacoes)
        print(f"  posições: {len(atuacoes)} jogos recentes lidos")
    print(f"  destaque -> {explicacao}")

    PUBLICO.mkdir(exist_ok=True)
    for arquivo_fixo in ("estilo.css", "leitor.js", "placar.js", "contato.js", "icone-32.png", "icone-180.png", "icone-512.png"):
        shutil.copyfile(RAIZ / "timao" / arquivo_fixo, PUBLICO / arquivo_fixo)
    if config["site"].get("logo"):
        shutil.copyfile(RAIZ / "timao" / config["site"]["logo"], PUBLICO / config["site"]["logo"])
    montagem = Pagina(config, materias, agora, proximo=proximo, destaque=manchete, capa_ao_vivo=capa_ao_vivo,
                      historico=posicoes.historico(atuacoes),
                      pode_mostrar=lambda frase: not bloqueio.titulo_do_rival(frase))
    pagina = montagem.html()
    # trava final: confere cada texto que vai aparecer; se algo escapar, não publica
    exibidas = [x for m in materias for x in (m.principal, *m.adicionais)]
    if any(bloqueio.barra(x) for x in exibidas) or any(bloqueio.foto_proibida(m.imagem) for m in materias):
        print("Assunto bloqueado detectado na página; a edição anterior foi mantida.")
        return False
    arq.gravar_texto(PUBLICO / "index.html", pagina)
    formulario = montagem.contato_html()
    if formulario:
        arq.gravar_texto(PUBLICO / "contato.html", formulario)
    else:
        (PUBLICO / "contato.html").unlink(missing_ok=True)
    arq.gravar_texto(DADOS / "relatorio.md",
                     relatorio.gerar(grupos, duvidas, saude, antigas, aviso_ia, veiculos, removidos))

    falhas = sum(1 for s in saude if s[2])
    juntadas = sum(m.repetidas - 1 for m in materias)
    print(f"{time.strftime('%H:%M')}  {len(arquivo)} textos no arquivo -> {len(materias)} notícias "
          f"({juntadas} repetições agrupadas); fontes com falha: {falhas}/{len(saude)}")
    if aviso_ia:
        print("  " + aviso_ia)
    return True


def servir(args):
    gerar(args.ia, args.offline, resumos_ia=args.resumos_ia)
    if not (PUBLICO / "index.html").exists():
        raise SystemExit("Não foi possível gerar a primeira edição.")

    def atualizar():
        while True:
            time.sleep(max(args.intervalo, 5) * 60)
            try:
                gerar(args.ia, args.offline, resumos_ia=args.resumos_ia)
            except Exception as erro:
                print(f"Falha na atualização: {erro}", file=sys.stderr)

    threading.Thread(target=atualizar, daemon=True).start()

    class Silencioso(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    manipulador = functools.partial(Silencioso, directory=str(PUBLICO))
    servidor = ThreadingHTTPServer(("127.0.0.1", args.porta), manipulador)
    endereco = f"http://127.0.0.1:{args.porta}"
    print(f"Site no ar em {endereco}  (Ctrl+C para parar)")
    if args.abrir:
        webbrowser.open(endereco)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


def main():
    for fluxo in (sys.stdout, sys.stderr):
        fluxo.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Agregador de notícias do Corinthians")
    p.add_argument("comando", nargs="?", choices=["gerar", "servir"], default="gerar")
    p.add_argument("--ia", action="store_true", help="resumos e casos duvidosos de repetição, com Claude Haiku (tem custo)")
    p.add_argument("--resumos-ia", action="store_true", help="só os resumos, com Claude Haiku (tem custo)")
    p.add_argument("--porta", type=int, default=8000)
    p.add_argument("--intervalo", type=int, default=10, help="minutos entre atualizações")
    p.add_argument("--abrir", action="store_true", help="abre o navegador")
    p.add_argument("--offline", action="store_true", help="só reprocessa o arquivo local")
    p.add_argument("--publicacao", action="store_true",
                   help="falha se a coleta vier ruim (usado pelo GitHub Actions)")
    args = p.parse_args()
    if args.comando == "servir":
        servir(args)
    elif not gerar(args.ia, args.offline, args.publicacao, args.resumos_ia):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
