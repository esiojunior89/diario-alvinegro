"""Falas citadas na reportagem. A IA só ESCOLHE; o código confere que cada fala está na matéria,
com as mesmas palavras, como citação e sem corte no meio da frase. Frase que não confere sai."""
import re

from .texto import chave_titulo

MAX_ASPAS = 3
MINIMO, MAXIMO = 25, 320        # caracteres por fala
MAXIMO_SOMADO = 700
INICIO_DE_FALA = ("", '"', ".", "!", "?", ":", "—", "–", "-")
FIM_DE_FALA = ('"', ".", "!", "?", "—", "–")


def _normalizar(texto):
    texto = re.sub(r"[“”„«»]", '"', texto or "").replace("’", "'").replace("‘", "'")
    texto = re.sub(r"[ \t\xa0]+", " ", texto)
    return re.sub(r" +([.,;:!?])", r"\1", texto)


def _limpar(fala):
    fala = _normalizar(fala).strip().strip('"—–- ').strip()
    # corta o crédito do repórter que veio grudado:  fala", afirmou.   |   fala — disse Fulano
    fala = re.sub(r'"\s*[,.]?\s+[a-zà-ú].*$', "", fala)
    fala = re.sub(r"\s+[—–]\s+(?:disse|afirmou|declarou|contou|explicou|completou|finalizou|avisou)\b.*$", "", fala)
    return fala.rstrip().rstrip('".').rstrip() + ("." if re.search(r'\."?$', fala) else "")


def arrumar(fala):
    """Fala pronta para exibir, terminada em pontuação."""
    limpa = _limpar(fala)
    return limpa if not limpa or limpa[-1] in ".!?" else limpa + "."


def _posicao_conferida(fala, fonte):
    """Onde a fala aparece como citação completa, ou -1."""
    procurada = fala.rstrip(".").lower()
    base, inicio = fonte.lower(), 0
    while (i := base.find(procurada, inicio)) >= 0:
        inicio = i + 1
        antes, depois = fonte[:i].rstrip(" "), fonte[i + len(procurada):].lstrip(" ")
        paragrafo = fonte[fonte.rfind("\n", 0, i) + 1:i]
        eh_citacao = (antes.endswith('"') or paragrafo.count('"') % 2 == 1
                      or paragrafo.lstrip().startswith(("—", "–", "-")))
        comeca_bem = antes[-1:] in INICIO_DE_FALA or antes.endswith("\n")
        termina_bem = (not depois or depois.startswith("\n") or depois[0] in FIM_DE_FALA
                       or procurada.endswith(("!", "?")))
        if eh_citacao and comeca_bem and termina_bem:
            return i
    return -1


def _autor_aparece(autor, fonte, posicao, titulo):
    nomes = [p for p in chave_titulo(autor).split() if len(p) >= 3 and p not in ("dos", "das")]
    perto = " " + chave_titulo(fonte[max(posicao - 1500, 0):posicao + 900] + " " + titulo) + " "
    return any(f" {nome} " in perto for nome in nomes)


def validar(itens, texto, titulo=""):
    """[(fala, autor)] aprovadas, na ordem em que aparecem na reportagem."""
    fonte, aprovadas, usadas = _normalizar(texto), [], 0
    for item in itens or []:
        if not isinstance(item, dict):
            continue
        fala, autor = _limpar(str(item.get("fala", ""))), " ".join(str(item.get("autor", "")).split())[:60]
        if not autor or not MINIMO <= len(fala) <= MAXIMO or usadas + len(fala) > MAXIMO_SOMADO:
            continue
        posicao = _posicao_conferida(fala, fonte)
        if posicao < 0 or not _autor_aparece(autor, fonte, posicao, titulo):
            continue
        if any(fala.lower() in outra.lower() or outra.lower() in fala.lower() for _, outra, _ in aprovadas):
            continue
        # devolve o trecho como está na reportagem (maiúsculas e pontuação originais)
        original = fonte[posicao:posicao + len(fala.rstrip("."))].strip()
        aprovadas.append((posicao, original if original[-1] in "!?." else original + ".", autor))
        usadas += len(fala)
        if len(aprovadas) == MAX_ASPAS:
            break
    return [(fala, autor) for _, fala, autor in sorted(aprovadas)]


def tem_citacao(texto):
    fonte = _normalizar(texto)
    return fonte.count('"') >= 2 or bool(re.search(r"(?m)^\s*[—–] ", fonte))
