"""Correções determinísticas de perfumes do Sillage.

As regras deste arquivo são aplicadas depois da resposta da LLM e antes da
montagem das ocasiões/estações. Assim, exceções conhecidas não gastam tokens.
"""

import unicodedata


def _normalizar(texto: str) -> str:
    texto = str(texto or "").lower().strip()
    texto = texto.replace("’", "'").replace("‘", "'").replace("`", "'")
    return "".join(
        caractere
        for caractere in unicodedata.normalize("NFD", texto)
        if unicodedata.category(caractere) != "Mn"
    )


PERFUME_OVERRIDES = {
    "terre d'hermes eau givree": {
        "formalidade": 8,
        "noturnidade": 2,
        "estacoes": {"primavera": 9, "verao": 9, "outono": 3, "inverno": 2},
    },
    "terre hermes eau givree": {
        "formalidade": 8,
        "noturnidade": 2,
        "estacoes": {"primavera": 9, "verao": 9, "outono": 3, "inverno": 2},
    },
    "rain essence": {"formalidade": 3},
    "glacial essence": {"formalidade": 3},
    "soleil blanc": {
        "noturnidade": 2,
        "estacoes": {"primavera": 8, "verao": 10, "outono": 2, "inverno": 1},
    },
    "tero": {
        "marca": "nishane",
        "noturnidade": 9,
        "estacoes": {"primavera": 2, "verao": 1, "outono": 9, "inverno": 9},
    },
    "malbec magnetic": {
        "noturnidade": 8,
        "estacoes": {"primavera": 2, "verao": 1, "outono": 8, "inverno": 9},
    },
    "aquatica": {
        "marca": "rayhaan",
        "estacoes": {"primavera": 8, "verao": 9, "outono": 2, "inverno": 1},
    },
    "floratta red passion": {
        "noturnidade": 8,
        "estacoes": {"primavera": 2, "verao": 1, "outono": 8, "inverno": 9},
    },
    "aventus": {"marca": "creed", "formalidade": 8, "noturnidade": 3},
    "bleu de chanel": {"formalidade": 8, "noturnidade": 3},
    "hacivat": {"marca": "nishane", "formalidade": 8, "noturnidade": 3},
    "armani code ultimate": {
        "noturnidade": 9,
        "estacoes": {"primavera": 2, "verao": 1},
    },
    "armani code for women": {
        "noturnidade": 9,
        "estacoes": {"primavera": 2, "verao": 1},
    },
    "malbec noir": {
        "noturnidade": 8,
        "estacoes": {"primavera": 2, "verao": 1},
    },
    "malbec sport": {
        "noturnidade": 8,
        "estacoes": {"primavera": 2, "verao": 1, "outono": 8, "inverno": 8},
    },
    "oud mystery intense": {
        "noturnidade": 9,
        "estacoes": {"primavera": 2, "verao": 1, "outono": 9, "inverno": 9},
    },
    "club 6 cassino": {
        "noturnidade": 9,
        "formalidade": 8,
        "estacoes": {"primavera": 2, "verao": 1, "outono": 8, "inverno": 9},
    },
    "versace eros": {
        "noturnidade": 8,
        "formalidade": 7,
        "estacoes": {"primavera": 3, "verao": 2, "outono": 8, "inverno": 9},
    },
}


def aplicar_overrides(dados_llm: dict, marca: str | None = None) -> dict:
    """Aplica exceções por nome/marca e sanitizações determinísticas."""
    if not isinstance(dados_llm, dict):
        return dados_llm

    nome = _normalizar(dados_llm.get("name", ""))
    marca_dados = _normalizar(dados_llm.get("brand", "") or marca or "")

    for chave, regras in PERFUME_OVERRIDES.items():
        if _normalizar(chave) not in nome:
            continue

        marca_exigida = regras.get("marca")
        if marca_exigida and _normalizar(marca_exigida) not in marca_dados:
            continue

        for campo in ("noturnidade", "formalidade"):
            if campo in regras:
                dados_llm[campo] = regras[campo]

        estacoes = regras.get("estacoes")
        if estacoes:
            if not isinstance(dados_llm.get("estacoes"), dict):
                dados_llm["estacoes"] = {}
            dados_llm["estacoes"].update(estacoes)
        break

    # Preserva a ordem exata das ocasiões que o app.py usava para Armani Code feminino.
    if "armani code" in nome and ("women" in nome or "ultimate femme" in nome):
        dados_llm["_occasions_override"] = [
            "Uso noturno", "Encontros românticos", "Jantares formais"
        ]
        dados_llm["_seasons_override"] = ["Outono", "Inverno"]

    # Exceção de perfil que antes ficava diretamente no app.py.
    if "erba pura" in nome:
        dados_llm["profile"] = "Oriental Frutado"

    # Easter egg que antes ficava diretamente no app.py.
    if "secretions magnifiques" in nome:
        dados_llm["notes"] = {
            "top": ["Bom senso"],
            "heart": ["Ainda dá tempo de fechar essa aba"],
            "base": ["Arrependimento eterno"],
            "unified": [],
        }
        dados_llm["profile"] = "Por que diabos você pesquisaria esse perfume seu louco"

    if isinstance(dados_llm.get("profile"), str):
        dados_llm["profile"] = dados_llm["profile"].replace("/", " ")

    return dados_llm
