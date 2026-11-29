// Canto do cabeçalho: placar ao vivo com a bola rolando (inclui o intervalo) e, fora disso, o
// próximo jogo. O navegador lê os dados públicos da ESPN, sem IA e sem esperar a republicação.
(() => {
  const caixa = document.getElementById("ao-vivo");
  if (!caixa) return;

  const CORINTHIANS = "874";
  const LIGAS = ["bra.1", "bra.copa_do_brazil", "conmebol.libertadores", "conmebol.sudamericana",
    "bra.camp.paulista", "bra.supercopa_do_brazil"];
  const AO_VIVO = 20000;       // com jogo rolando
  const PERTO = 30000;         // perto da hora do jogo
  const PARADO = 300000;       // sem jogo por perto
  const VALIDADE = 120000;     // sem resposta por esse tempo, o placar sai da tela
  const AGENDA = 600000;       // a agenda é relida a cada 10 minutos
  const ATRASO = 3 * 3600000;  // jogo atrasado ainda conta como o próximo
  const NOMES = { "bra.1": "Brasileirão", "bra.copa_do_brazil": "Copa do Brasil",
    "conmebol.libertadores": "Libertadores", "conmebol.sudamericana": "Sul-Americana",
    "bra.camp.paulista": "Paulistão", "bra.supercopa_do_brazil": "Supercopa do Brasil" };

  let ligaAtual = "", ultimaResposta = 0, relogio = 0, buscando = false, perto = false;
  let agendaLida = 0, doSite = null, daAgenda = null;
  try {
    doSite = JSON.parse(document.getElementById("proximo-jogo")?.textContent || "null");
  } catch { /* sem cópia na página: vale só a agenda */ }

  const pedir = async (caminho) => {
    const resposta = await fetch(`https://site.api.espn.com/apis/site/v2/sports/soccer/${caminho}`,
      { cache: "no-store", signal: AbortSignal.timeout(10000) });
    if (!resposta.ok) throw new Error(resposta.status);
    return resposta.json();
  };

  const buscar = async (liga) => {
    const dados = await pedir(`${liga}/scoreboard`);
    return (dados.events || []).filter((e) =>
      e.competitions[0].competitors.some((c) => c.team.id === CORINTHIANS)).map((e) => ({ ...e, liga }));
  };

  const criar = (tag, classe, texto) => {
    const el = document.createElement(tag);
    if (classe) el.className = classe;
    if (texto !== undefined) el.textContent = texto;
    return el;
  };

  const situacao = (status) => {
    const tipo = status.type.name, minuto = status.displayClock || "";
    if (/HALFTIME/.test(tipo)) return "Intervalo";
    if (/SHOOTOUT|PENALT/.test(tipo)) return "Pênaltis";
    if (/DELAY|SUSPEND|ABANDON/.test(tipo)) return "Paralisado";
    if (/OVERTIME|EXTRA|END_OF_REGULATION/.test(tipo)) return `Prorrogação ${minuto}`.trim();
    const tempo = status.period === 1 ? "1º tempo" : status.period === 2 ? "2º tempo" : "Ao vivo";
    return `${tempo} ${minuto}`.trim().replace(/ (?=\d+')/, String.fromCharCode(10));
  };

  const time = (competidor) => ({
    nome: competidor.team.shortDisplayName || competidor.team.displayName,
    escudo: competidor.team.logos?.[0]?.href || competidor.team.logo || "",
  });

  const buscarAgenda = async (liga) => {
    const dados = await pedir(`${liga}/teams/${CORINTHIANS}/schedule?fixture=true`);
    return (dados.events || []).filter((e) => e.competitions[0].status?.type?.state !== "post"
      && e.competitions[0].status?.type?.state !== "in").map((e) => {
      const disputa = e.competitions[0];
      const lado = (qual) => time(disputa.competitors.find((c) => c.homeAway === qual));
      return { id: String(e.id), data: e.date, hora_certa: e.timeValid !== false, campeonato: NOMES[liga],
        mandante: lado("home"), visitante: lado("away"), estadio: disputa.venue?.fullName || "",
        cidade: disputa.venue?.address?.city || "" };
    });
  };

  const proximoJogo = async () => {
    const agora = Date.now();
    const reserva = doSite && Date.parse(doSite.data) > agora ? doSite : null;
    if (agora - agendaLida > AGENDA) {
      const consultas = await Promise.allSettled(LIGAS.map(buscarAgenda));
      const jogos = consultas.flatMap((c) => c.value || []).filter((j) => Date.parse(j.data) > agora - ATRASO);
      // se algum campeonato não respondeu, a cópia da página entra na disputa pelo mais próximo
      if (consultas.some((c) => c.status === "rejected") && reserva) jogos.push(reserva);
      jogos.sort((a, b) => Date.parse(a.data) - Date.parse(b.data));
      daAgenda = jogos[0] || null;
      agendaLida = agora;
    }
    return daAgenda && Date.parse(daAgenda.data) > agora - ATRASO ? daAgenda : reserva;
  };

  const escudo = (time) => {
    const bloco = criar("div", "av-time");
    if (String(time.escudo).startsWith("https://a.espncdn.com/")) {
      const img = criar("img");
      img.src = time.escudo;
      img.alt = "";
      img.width = img.height = 44;
      bloco.append(img);
    } else {
      bloco.append(criar("i", "av-sem-escudo", time.nome.slice(0, 1)));
    }
    bloco.append(criar("span", "", time.nome));
    return bloco;
  };

  const gols = (jogo, idDoTime) => {
    const porJogador = new Map();
    for (const d of jogo.details || []) {
      if (!d.scoringPlay || d.shootout || d.team?.id !== idDoTime) continue;
      const nome = (d.athletesInvolved?.[0]?.shortName || "Gol") + (d.ownGoal ? " (contra)" : "");
      const minuto = (d.clock?.displayValue || "") + (d.penaltyKick ? " pên." : "");
      porJogador.set(nome, [...(porJogador.get(nome) || []), minuto]);
    }
    const lista = criar("ul");
    for (const [nome, minutos] of porJogador) lista.append(criar("li", "", `${nome} ${minutos.join(", ")}`));
    return lista;
  };

  const mostrar = (evento) => {
    const jogo = evento.competitions[0];
    const casa = jogo.competitors.find((c) => c.homeAway === "home");
    const fora = jogo.competitors.find((c) => c.homeAway === "away");
    const pontos = (c) => criar("strong", "av-pontos",
      c.score + (c.shootoutScore !== undefined ? ` (${c.shootoutScore})` : ""));
    const linha = criar("div", "av-linha");
    linha.append(escudo(time(casa)), pontos(casa), criar("span", "av-situacao", situacao(evento.status)),
      pontos(fora), escudo(time(fora)));
    const autores = criar("div", "av-gols");
    autores.append(gols(jogo, casa.team.id), gols(jogo, fora.team.id));
    caixa.replaceChildren(linha, autores, criar("p", "av-fonte", "Placar ao vivo: ESPN"));
    caixa.setAttribute("aria-label",
      `Ao vivo: ${casa.team.displayName} ${casa.score}, ${fora.team.displayName} ${fora.score}`);
    caixa.hidden = false;
  };

  const mostrarProximo = (jogo) => {
    const quando = new Date(jogo.data);
    const formatar = (opcoes) => quando.toLocaleString("pt-BR", { timeZone: "America/Sao_Paulo", ...opcoes });
    const centro = criar("div", "av-quando");
    centro.append(
      criar("span", "", `${formatar({ weekday: "short" })} ${formatar({ day: "2-digit", month: "2-digit" })}`),
      criar("strong", "", jogo.hora_certa
        ? formatar({ hour: "2-digit", minute: "2-digit" }).replace(":", "h") : "a definir"));
    if (jogo.hora_certa) centro.append(criar("small", "", "Brasília"));
    const linha = criar("div", "av-linha av-proximo");
    linha.append(escudo(jogo.mandante), centro, escudo(jogo.visitante));
    const cidade = jogo.cidade === "Sao Paulo" ? "São Paulo" : jogo.cidade;
    const local = [jogo.estadio, cidade].filter(Boolean).join(", ") || "Local a definir";
    const tv = doSite && doSite.id === jogo.id ? doSite.transmissao : null;
    const canais = tv?.canais?.length ? tv.canais.join(", ") : "";
    const onde = criar("p", "av-tv");
    onde.append(criar("b", "", "Onde assistir: "), canais || "a confirmar");
    caixa.replaceChildren(criar("p", "av-rotulo", `Próximo jogo · ${jogo.campeonato}`), linha,
      criar("p", "av-local", local), onde, criar("p", "av-fonte",
        "Jogo: ESPN" + (canais ? ` · Transmissão: ${tv.veiculos.join(", ")}` : "")));
    caixa.setAttribute("aria-label", `Próximo jogo: ${jogo.mandante.nome} contra ${jogo.visitante.nome}`);
    caixa.hidden = false;
  };

  // com a bola rolando, entra a capa que tem a cobertura ao vivo na manchete (já vem pronta na página)
  const ligarCapaAoVivo = (idDoJogo) => {
    const modelo = document.getElementById("capa-ao-vivo");
    const edicao = document.getElementById("edicao");
    if (!modelo || !edicao || modelo.dataset.jogo !== String(idDoJogo)) return;
    edicao.replaceChildren(modelo.content.cloneNode(true));
    modelo.remove();
  };

  const esconder = () => {
    caixa.hidden = true;
    caixa.replaceChildren();
  };

  const atualizar = async () => {
    if (buscando) return;
    buscando = true;
    clearTimeout(relogio);
    if (ultimaResposta && Date.now() - ultimaResposta > VALIDADE) {   // nunca mostra placar velho
      ultimaResposta = 0;
      ligaAtual = "";
      esconder();
    }
    try {
      // com jogo em andamento consulta só o campeonato dele; sem jogo, procura em todos
      const consultas = await Promise.allSettled((ligaAtual ? [ligaAtual] : LIGAS).map(buscar));
      const boas = consultas.filter((c) => c.status === "fulfilled");
      if (boas.length) {
        const jogos = boas.flatMap((c) => c.value);
        const rolando = jogos.find((e) => e.status.type.state === "in");
        if (rolando) {
          ultimaResposta = Date.now();
          ligaAtual = rolando.liga;
          mostrar(rolando);
          ligarCapaAoVivo(rolando.id);
        } else {
          if (ultimaResposta) agendaLida = 0;   // o jogo acabou: relê a agenda para achar o seguinte
          ligaAtual = "";
          ultimaResposta = 0;
        }
        perto = jogos.some((e) => e.status.type.state === "pre" && Math.abs(Date.parse(e.date) - Date.now()) < 900000);
      }
      if (!ultimaResposta) {                    // não há placar ao vivo na tela
        const jogo = await proximoJogo();
        if (jogo) {
          mostrarProximo(jogo);
          perto = perto || Math.abs(Date.parse(jogo.data) - Date.now()) < 900000;
        } else {
          esconder();
        }
      }
    } finally {
      buscando = false;
      if (!document.hidden) relogio = setTimeout(atualizar, ligaAtual ? AO_VIVO : perto ? PERTO : PARADO);
    }
  };

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) clearTimeout(relogio);
    else atualizar();
  });
  atualizar();
})();
