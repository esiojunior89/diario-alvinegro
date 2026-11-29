# Publicar no GitHub Pages (grátis)

## Antes
O repositório precisa ser **público** no plano gratuito: código, configurações e a lista de termos do
filtro ficam visíveis. O site passa a distribuir fotos e frases de outros veículos: crédito e link
não garantem autorização, então confira os termos de uso. Confirme também que pode usar o
logotipo e o selo.

## Passo a passo
1. No GitHub, em **Settings → Emails**, marque **Keep my email addresses private** e anote o
   endereço `...@users.noreply.github.com`.
2. Crie um repositório **público** e vazio (sem README), por exemplo `diario-alvinegro`.
3. No PowerShell, trocando `SEU-USUARIO` e o e-mail:

   ```powershell
   cd caminho\do\projeto
   git init -b main
   git config user.name "SEU-USUARIO"
   git config user.email "NUMERO+SEU-USUARIO@users.noreply.github.com"
   git add .
   git status          # confira: data/ e public/ não devem aparecer
   git commit -m "Primeira versão do site"
   git remote add origin https://github.com/SEU-USUARIO/diario-alvinegro.git
   ```
4. No repositório, em **Settings → Pages → Build and deployment → Source**, escolha **GitHub Actions**.
5. Envie o projeto: `git push -u origin main`.
6. Abra a aba **Actions** e acompanhe "Publicar o site". Ao terminar, o endereço será
   `https://SEU-USUARIO.github.io/diario-alvinegro/`.

## Como saber se funcionou
Na página de cada execução, o resumo **Saúde das fontes** mostra quantos itens cada portal entregou.
Portais podem bloquear os servidores do GitHub; **isso ainda não foi testado**.

A edição **não é publicada** se mais de 40% das fontes falharem ou vierem vazias, ou se houver menos
de 25 notícias. A execução fica vermelha e a última edição boa continua no ar (na primeira vez, não
haverá site). Os limites podem ser mudados em `config/fontes.json`:

```json
"publicacao": {"minimo_noticias": 25, "maximo_fontes_com_falha": 0.4}
```

## Se um resumo por IA sair errado
Em `config/fontes.json`, ponha o link em `resumos_a_refazer` com um número maior que o atual (a IA
refaz) ou em `resumos_bloqueados` (volta para a versão gratuita). Depois envie a mudança.

## Rotina
- A agenda é a cada 15 minutos, mas o GitHub pode atrasar ou pular execuções.
- Em repositório público, a agenda é desativada após 60 dias sem atividade no repositório.
  Reative na aba **Actions**.
- Para atualizar o site depois de uma mudança: `git add .`, `git commit -m "..."`, `git push`.
- A publicação usa `--ia` (resumos e repetidas no Haiku 5.5). Sem o segredo, nada é cobrado.

## Resumos por IA (opcional, com custo)
1. No [Console da Anthropic](https://console.anthropic.com), coloque créditos, defina um **limite de
   gastos** e crie uma chave de API. (A cobrança é separada da assinatura do Claude.)
2. Guarde a chave como segredo do repositório, sem colocá-la em arquivo ou conversa:
   `gh secret set ANTHROPIC_API_KEY --repo SEU-USUARIO/diario-alvinegro` (cole quando for pedido),
   ou em **Settings → Secrets and variables → Actions → New repository secret**.
3. Na aba **Actions**, rode "Publicar o site" (**Run workflow**). No registro do passo "Montar a
   edição" aparece quantas notícias têm resumo e quantas chamadas foram feitas no dia.

Para desligar, apague o segredo: o site volta à versão gratuita (resumos já feitos continuam
aparecendo enquanto estiverem no histórico).
