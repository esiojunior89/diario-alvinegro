// Abre a notícia por cima da capa. O endereço ganha #ler-<id>, então o botão "voltar"
// fecha o leitor. Ctrl+clique e clique do meio continuam indo ao site original.
(() => {
  const caixa = document.getElementById('leitor');
  if (!caixa || typeof caixa.showModal !== 'function') return; // sem suporte: os links abrem o original
  const alvo = caixa.querySelector('.leitor-conteudo');
  const tituloDaCapa = document.title;
  let abertoAqui = false;   // fomos nós que criamos a entrada no histórico?
  let recarregar = false;

  const pedido = () => (location.hash.match(/^#ler-([a-f0-9]+)$/) || [])[1];
  const limparEndereco = () => history.replaceState(null, '', location.pathname + location.search);

  function sincronizar() {
    const id = pedido();
    const modelo = id && document.getElementById('texto-' + id);
    if (modelo) {
      alvo.replaceChildren(modelo.content.cloneNode(true));
      if (!caixa.open) caixa.showModal();
      caixa.scrollTop = 0;
      document.title = alvo.querySelector('.leitor-titulo').textContent + ' | ' + tituloDaCapa;
    } else {
      if (id) limparEndereco();   // a notícia saiu da edição
      if (caixa.open) caixa.close();
    }
  }

  function fechar() {
    if (abertoAqui) { abertoAqui = false; history.back(); }
    else { limparEndereco(); sincronizar(); }
  }

  document.addEventListener('click', (e) => {
    const link = e.target.closest('a[data-ler]');
    if (!link || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    if (!document.getElementById('texto-' + link.dataset.ler)) return;
    e.preventDefault();
    abertoAqui = true;
    location.hash = 'ler-' + link.dataset.ler;
  });

  caixa.addEventListener('click', (e) => {
    if (e.target === caixa || e.target.closest('[data-fechar]')) fechar(); // fora da folha ou no botão
  });
  caixa.addEventListener('cancel', (e) => { e.preventDefault(); fechar(); });  // tecla Esc
  caixa.addEventListener('close', () => {
    document.title = tituloDaCapa;
    if (recarregar) location.reload();
  });
  window.addEventListener('hashchange', sincronizar);

  // atualiza a edição a cada 10 minutos, sem interromper quem está lendo
  setInterval(() => { if (caixa.open) recarregar = true; else location.reload(); }, 600000);

  sincronizar();
})();
