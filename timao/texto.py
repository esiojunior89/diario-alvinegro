"""Normalização de texto em português para comparar manchetes."""
import re
import unicodedata


def sem_acentos(texto):
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def normalizar(texto):
    return re.sub(r"\s+", " ", sem_acentos(texto).lower()).strip()


def chave_titulo(titulo):
    return " ".join(re.findall(r"[a-z0-9]+", normalizar(titulo)))


PALAVRAS_VAZIAS = set("""
a o as os um uma uns umas de do da dos das em no na nos nas por pelo pela pelos pelas
para pra com sem sob sobre entre ate apos antes contra desde e ou mas que se como quando
onde quem qual quais porque pois ao aos seu sua seus suas dele dela este esta esse essa
isso aquele aquela ele ela eles elas ja nao sim mais menos muito pouco tambem so ainda
ser sao foi era sera esta estao tem ter tinha vai vao pode podem deve diz veja saiba
confira entenda assista leia video fotos foto ex dia ano anos vez nesta neste nessa nesse
hoje ontem amanha domingo segunda terca quarta quinta sexta sabado feira
""".split())

# Aparecem em quase toda manchete deste site, então não distinguem histórias.
PALAVRAS_DO_TEMA = set("corinthians corintiano corinthiano timao alvinegro sccp fiel clube time equipe".split())

EXPRESSOES = [
    (r"\b(onde|como) (assistir|vai passar|ver)\b|\btransmissao\b", " transmissao "),
    (r"\b(campeonato brasileiro|brasileirao|brasileiro serie a)\b", " brasileirao "),
    (r"\bneo quimica arena\b|\bneo quimica\b|\bitaquera\b", " arena "),
    (r"\bsub[ -]?(\d\d)\b", r" sub\1 "),
    (r"\bz[ -]?4\b", " rebaixamento "),
    (r"\bfpf\b|\bfederacao paulista( de futebol)?\b", " federacao "),
    (r"\b(esgota|reserva todos os|vende todos os)\b", " esgota "),
    (r"\b(numero de votantes|quorum)\b", " quorum "),
    (r"\bserie b\b", " rebaixamento "),
]

# Famílias de palavras: prefixo -> radical comum.
FAMILIAS = {
    "eleg": "eleic", "eleit": "eleic", "elei": "eleic",
    "renov": "renov",
    "contrat": "contr", "reforc": "contr",
    "lesao": "lesao", "lesion": "lesao", "machuc": "lesao", "contus": "lesao",
    "demit": "demis", "demiss": "demis",
    "rebaix": "rebai",
    "escal": "escal",
    "vence": "vitor", "vitori": "vitor", "venceu": "vitor",
    "derrot": "derro", "perde": "derro",
    "empat": "empat",
    "divid": "divid",
    "ingress": "ingre",
    "presiden": "presi",
}


def radical(palavra):
    if palavra.isdigit() or palavra.startswith("sub"):
        return palavra
    for prefixo, raiz in FAMILIAS.items():
        if palavra.startswith(prefixo):
            return raiz
    if len(palavra) > 4 and palavra.endswith("s"):
        palavra = palavra[:-1]
    return palavra[:6]


def termos(texto):
    texto = normalizar(texto)
    for padrao, troca in EXPRESSOES:
        texto = re.sub(padrao, troca, texto)
    return [radical(p) for p in re.findall(r"[a-z0-9]+", texto)
            if (len(p) > 1 or p.isdigit())
            and p not in PALAVRAS_VAZIAS and p not in PALAVRAS_DO_TEMA]


def trigramas(texto):
    base = chave_titulo(texto)
    return {base[i:i + 3] for i in range(len(base) - 2)}


def jaccard(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0
