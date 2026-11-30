// Formulário de contato: confere os campos e entrega a mensagem ao script que envia o e-mail.
(() => {
  const form = document.getElementById("form-contato");
  if (!form) return;
  const { nome, email, mensagem, site_pessoal: isca } = form.elements;
  const contador = document.getElementById("contador");
  const aviso = document.getElementById("aviso-envio");
  const botao = form.querySelector("button");

  const EMAIL = /^[^\s@<>()",;:]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*\.[A-Za-z]{2,}$/;
  const REGRAS = {
    nome: (v) => (/^\S{2,}(\s+\S+)*\s+\S{2,}$/.test(v) ? "" : "Informe seu nome completo (nome e sobrenome)."),
    email: (v) => (EMAIL.test(v) ? "" : "Informe um e-mail válido."),
    mensagem: (v) => (!v ? "Escreva sua mensagem." : v.length > 1000 ? "A mensagem passa de 1000 caracteres." : ""),
  };

  const conferir = (campo) => {
    const erro = REGRAS[campo.name](campo.value.trim());
    document.getElementById(`erro-${campo.name}`).textContent = erro;
    campo.setAttribute("aria-invalid", erro ? "true" : "false");
    return !erro;
  };

  mensagem.addEventListener("input", () => { contador.textContent = `${mensagem.value.length}/1000`; });
  for (const campo of [nome, email, mensagem]) {
    campo.addEventListener("blur", () => { if (campo.value) conferir(campo); });
    campo.addEventListener("input", () => { if (campo.getAttribute("aria-invalid") === "true") conferir(campo); });
  }

  const avisar = (texto, tipo) => {
    aviso.textContent = texto;
    aviso.dataset.tipo = tipo;
  };

  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const invalidos = [nome, email, mensagem].filter((c) => !conferir(c));
    if (invalidos.length) {
      avisar("", "");
      invalidos[0].focus();
      return;
    }
    botao.disabled = true;
    avisar("Enviando…", "");
    try {
      const resposta = await fetch(form.action, {
        method: "POST",
        body: new URLSearchParams({ nome: nome.value.trim(), email: email.value.trim(),
          mensagem: mensagem.value.trim(), site_pessoal: isca.value }),
        signal: AbortSignal.timeout(20000),
      });
      const dados = await resposta.json();
      if (!dados.ok) throw new Error(dados.erro || "recusado");
      form.reset();
      contador.textContent = "0/1000";
      avisar("Mensagem enviada. Obrigado pelo contato!", "ok");
    } catch (erro) {
      // sem confirmação do envio, não diz que foi: o texto continua no formulário
      avisar("Não foi possível confirmar o envio. Seu texto continua aqui; tente novamente em alguns minutos.", "erro");
    } finally {
      botao.disabled = false;
    }
  });
})();
