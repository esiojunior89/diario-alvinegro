// Placar ao vivo no cabeçalho. O navegador lê o placar público da ESPN, sem IA e sem esperar
// o site ser republicado. Só aparece com a bola rolando (inclui o intervalo).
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

  let ligaAtual = "", ultimaResposta = 0, relogio = 0, buscando = false, perto = false;

  const buscar = async (liga) => {
    const resposta = await fetch(`https://site.api.espn.com/apis/site/v2/sports/soccer/${liga}/scoreboard`,
      { cache: "no-store", signal: AbortSignal.timeout(10000) });
    if (!resposta.ok) throw new Error(resposta.status);
    const dados = await resposta.json();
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

  const escudo = (time) => {
    const bloco = criar("div", "av-time");
    if (String(time.logo || "").startsWith("https://a.espncdn.com/")) {
      const img = criar("img");
      img.src = time.logo;
      img.alt = "";
      img.width = img.height = 44;
      bloco.append(img);
    }
    bloco.append(criar("span", "", time.shortDisplayName || time.displayName));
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
    linha.append(escudo(casa.team), pontos(casa), criar("span", "av-situacao", situacao(evento.status)),
      pontos(fora), escudo(fora.team));
    const autores = criar("div", "av-gols");
    autores.append(gols(jogo, casa.team.id), gols(jogo, fora.team.id));
    caixa.replaceChildren(linha, autores, criar("p", "av-fonte", "Placar ao vivo: ESPN"));
    caixa.setAttribute("aria-label",
      `Ao vivo: ${casa.team.displayName} ${casa.score}, ${fora.team.displayName} ${fora.score}`);
    caixa.hidden = false;
  };

  const esconder = () => {
    caixa.hidden = true;
    caixa.replaceChildren();
  };

  const atualizar = async () => {
    if (buscando) return;
    buscando = true;
    clearTimeout(relogio);
    if (Date.now() - ultimaResposta > VALIDADE) esconder();   // nunca mostra placar velho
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
        } else {
          ligaAtual = "";
          esconder();
        }
        perto = jogos.some((e) => e.status.type.state === "pre" && Math.abs(Date.parse(e.date) - Date.now()) < 900000);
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
