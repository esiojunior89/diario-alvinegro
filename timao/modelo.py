from dataclasses import asdict, dataclass, field


@dataclass
class Noticia:
    titulo: str
    url: str
    veiculo: str              # chave em config/fontes.json
    publicado: float          # timestamp UTC
    resumo: str = ""
    imagem: str = ""
    categorias: list = field(default_factory=list)
    dedicado: bool = False    # veio de um feed só sobre o Corinthians
    via_google: bool = False  # veio do Google News (só título, link redirecionado)

    def para_dict(self):
        return asdict(self)
