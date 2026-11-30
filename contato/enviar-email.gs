// Google Apps Script: recebe o formulário "Contate-nos" e envia o e-mail para a conta que
// publicou este script. Nenhum endereço fica escrito aqui nem na página do site.

var ASSUNTO = 'Contato pelo site Tobogã Alvinegro';
var MAXIMO_POR_HORA = 20;   // freio contra envio em massa

function doPost(e) {
  var p = (e && e.parameter) || {};
  if (p.site_pessoal) return responder(true);          // campo-isca: só robô preenche

  var nome = linhaUnica(p.nome);
  var email = linhaUnica(p.email);
  var mensagem = String(p.mensagem || '').replace(/\r\n/g, '\n').trim();

  if (!/^\S{2,}( \S+)* \S{2,}$/.test(nome) || nome.length > 120) return responder(false, 'nome');
  if (!/^[^\s@<>()",;:]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/.test(email) || email.length > 254) return responder(false, 'email');
  if (!mensagem || mensagem.length > 1000) return responder(false, 'mensagem');
  if (!dentroDoLimite()) return responder(false, 'limite');

  MailApp.sendEmail({
    to: Session.getEffectiveUser().getEmail(),
    replyTo: email,                                    // "Responder" vai para quem escreveu
    subject: ASSUNTO,
    body: 'Mensagem de: ' + nome + ' - ' + email + '\n' + mensagem
  });
  return responder(true);
}

function linhaUnica(valor) {
  return String(valor || '').replace(/\s+/g, ' ').trim();
}

function dentroDoLimite() {
  var trava = LockService.getScriptLock();
  trava.waitLock(10000);
  try {
    var memoria = CacheService.getScriptCache();
    var chave = 'envios-' + Math.floor(Date.now() / 3600000);
    var feitos = Number(memoria.get(chave) || 0);
    if (feitos >= MAXIMO_POR_HORA) return false;
    memoria.put(chave, String(feitos + 1), 3600);
    return true;
  } finally {
    trava.releaseLock();
  }
}

function responder(ok, erro) {
  return ContentService.createTextOutput(JSON.stringify({ ok: ok, erro: erro || '' }))
    .setMimeType(ContentService.MimeType.JSON);
}

// Rode esta função uma vez no editor para o Google pedir a autorização e para testar o recebimento.
function testarEnvio() {
  MailApp.sendEmail({
    to: Session.getEffectiveUser().getEmail(),
    subject: ASSUNTO + ' (teste)',
    body: 'Mensagem de: Teste do Formulário - teste@exemplo.com\nSe você recebeu este e-mail, o envio funciona.'
  });
}
