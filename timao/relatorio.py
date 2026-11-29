"""Relatório de auditoria: o que foi juntado, por quê, e a saúde das fontes."""


def gerar(grupos, duvidas, saude, antigas, aviso_ia, veiculos, removidos=()):
    linhas = ["# Auditoria da última edição", "", "## Notícias agrupadas (confira se há junção errada)"]
    for g in sorted(grupos, key=lambda g: -len(g.membros)):
        if len(g.membros) < 2:
            continue
        linhas.append("")
        linhas.append(f"### {g.principal.noticia.titulo}")
        for a, motivo in g.membros:
            linhas.append(f"- [{veiculos[a.noticia.veiculo]['nome']}] {a.noticia.titulo} — _{motivo}_")
    linhas += ["", f"## Casos duvidosos mantidos separados ({len(duvidas)})"]
    linhas += [f"- {a.noticia.titulo}  ⇄  {b.noticia.titulo}" for a, b in duvidas[:60]]
    linhas += ["", f"## Removidos por assunto bloqueado ({len(removidos)})"]
    linhas += [f"- {titulo}" for titulo in removidos]
    linhas += ["", "## Saúde das fontes"]
    linhas += [f"- {'FALHA' if erro else 'ok'} — {rotulo}: {total} itens em {tempo:.1f}s {erro}"
               for rotulo, total, erro, tempo in saude]
    suspeitas = [(n, m) for n, m in antigas if m != "publicada fora da janela"]
    linhas += ["", f"## Redatadas como novas e barradas ({len(suspeitas)})"]
    linhas += [f"- [{veiculos[n.veiculo]['nome']}] {n.titulo} — _{motivo}_ {n.url}" for n, motivo in suspeitas]
    if aviso_ia:
        linhas += ["", "## IA", aviso_ia]
    return "\n".join(linhas) + "\n"
