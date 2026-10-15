import json
import os
import re
from bs4 import BeautifulSoup
from PIL import Image
from groq import Groq
import requests
import streamlit as st
import streamlit.components.v1 as components

from config import (
    JSON_FORMAT_PROMPT,
    NOTAS_NAO_ENCONTRADAS,
    NOTAS_REAIS_TEMPLATE,
    SYSTEM_PROMPT,
)

from scraper import (
    FragranticaScraper,
    autocomplete_algolia,
    buscar_perfume_algolia,
    buscar_perfume_por_id,
)



from scraper import (
    FragranticaScraper,
    autocomplete_algolia,
    buscar_perfume_algolia,
    buscar_perfume_por_id,
)

st.set_page_config(
    page_title="Sillage By Bernas",
    page_icon=Image.open("images/favicon.png"),
    layout="centered",
)

st.markdown(
    "<script>document.title = 'Sillage By Bernas'</script>",
    unsafe_allow_html=True,
)
st.markdown(
    """
<style>
/* Background */
[data-testid="stAppViewContainer"] {
    background-image: url("https://raw.githubusercontent.com/HeyBernas/Sillage/main/images/fundo_pc.png");
    background-size: cover;
    background-position: center;
    background-attachment: fixed;
}

header[data-testid="stHeader"] {
    display: none !important;
}

[data-testid="stAppViewContainer"]::before {
    content: "";
    position: fixed;
    inset: 0;
    background: rgba(0, 0, 0, 0.15);
    z-index: 0;
}
[data-testid="stAppViewBlockContainer"],
[data-testid="stVerticalBlock"] {
    position: relative;
    z-index: 1;
}
/* Layout geral */
.stMainBlockContainer { padding-top: 0.5rem !important; max-width: 860px !important; }
/* Card do perfume */
.perfume-card-inner {
    background: rgba(0, 0, 0, 0.75);
    border-radius: 12px;
    padding: 12px;
}
.perfume-name  { font-size: 1.15rem; font-weight: 700; margin-bottom: 0.1rem; line-height: 1.2; }
.perfume-brand { color: #bbb; font-size: 0.82rem; margin-bottom: 0.35rem; }
.profile-badge {
    display: inline-block;
    background: #1a3a8f;
    color: #c8d8ff;
    border-radius: 20px;
    padding: 1px 10px;
    font-size: 0.75rem;
    margin-bottom: 0.4rem;
}
/* Tags ocasião/estação */
.occ-tag {
    display: inline-block;
    background: #111118;
    border-radius: 20px;
    padding: 2px 9px;
    font-size: 0.72rem;
    margin: 2px;
    color: #ccc;
}
/* Pirâmide de notas */
.notes-inline {
    margin-top: 0.4rem;
    display: grid;
    grid-template-columns: 1fr 1fr 1fr;
    gap: 8px;
}
.notes-inline-title {
    font-size: 0.65rem;
    color: #bbb;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    margin-bottom: 2px;
    font-weight: 700;
}
.notes-inline-item {
    font-size: 0.72rem;
    color: #bbb;
    line-height: 1.3;
}
/* Notas sem divisão (perfumes com poucas notas catalogadas) */
.notes-single { margin-top: 0.4rem; }
/* Captions menores */
.stCaptionContainer { font-size: 0.72rem !important; margin: 1px 0 !important; }
/* Remove foco azul dos inputs */
input:focus { border-color: transparent !important; box-shadow: none !important; outline: none !important; }
[data-baseweb="input"]:focus-within { border-color: transparent !important; box-shadow: none !important; }
/* Remove gap entre colunas da barra de busca */
div[data-testid="stColumns"]:has(div[data-testid="stTextInput"]) {
    gap: 4px !important;
    align-items: center !important;
}
div[data-testid="stColumns"]:has(div[data-testid="stTextInput"]) > div[data-testid="stColumn"]:last-child {
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    padding: 0 !important;
    overflow: visible !important;
}
/* Botão X — sem borda, parece ícone */
div[data-testid="stColumns"]:has(div[data-testid="stTextInput"]) > div[data-testid="stColumn"]:last-child button {
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    color: #888 !important;
    font-size: 1.1rem !important;
    padding: 4px 8px !important;
    min-height: unset !important;
    min-width: unset !important;
    width: auto !important;
    height: auto !important;
    overflow: visible !important;
    line-height: 1 !important;
}
div[data-testid="stColumns"]:has(div[data-testid="stTextInput"]) > div[data-testid="stColumn"]:last-child button:hover {
    color: #ccc !important;
    background: transparent !important;
}
.perfume-padding {
    padding-top: 1.7rem;
    padding-bottom: 1.5rem;
}
/* ── Responsivo mobile ── */
@media (max-width: 640px) {
    [data-testid="stAppViewContainer"] {
        background-image: url("https://raw.githubusercontent.com/HeyBernas/Sillage/main/images/fundo_celular.png");
        background-size: cover;
        background-position: center;
    }

    .perfume-padding {
        padding-top: 0rem !important;
        padding-bottom: 0rem !important;
    }

    .st-key-btn_voltar button {
        margin-top: 0rem !important;
        margin-bottom: -3rem !important;
        transform: translateY(-2.3rem);
    }

    

    .stMainBlockContainer {
        padding-top: 0.4rem !important;
        padding-right: 0.5rem !important;
        padding-bottom: 1rem !important;
        padding-left: 0.5rem !important;
    }
    .perfume-card-inner {
        flex-direction: column !important;
        align-items: center !important;
        margin-top: -2.3rem !important;

    }
    .perfume-card-inner img {
        width: 140px !important;
        margin-bottom: 0.8rem !important;
    }
    .notes-inline {
        grid-template-columns: 1fr 1fr 1fr !important;
        gap: 6px !important;
    }
    .perfume-name {
        font-size: 1.1rem !important;
    }
    .notes-inline-item {
        font-size: 0.78rem !important;
    }
    .occ-tag {
        font-size: 0.68rem !important;
    }
}

</style>
""",
    unsafe_allow_html=True,
)


def extract_json(text: str) -> dict:
    text = re.sub(r"```(?:json)?", "", text).strip()
    start = text.find("{")
    end = text.rfind("}") + 1
    if start == -1 or end == 0:
        raise ValueError("JSON não encontrado na resposta")
    json_str = text[start:end]
    try:
        return json.loads(json_str)
    except json.JSONDecodeError:
        pass
    json_str = re.sub(r",\s*([}\]])", r"\1", json_str)
    json_str = json_str.replace("\\'", '"')
    try:
        return json.loads(json_str)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON inválido mesmo após limpeza: {e}")


def extrair_notas_do_html(html: str) -> dict | None:
    try:
        soup = BeautifulSoup(html, "html.parser")
        result = {"top": [], "heart": [], "base": []}
        sections_map = {
            "top": ["notas de topo", "top notes"],
            "heart": ["notas de coração", "heart notes", "middle notes"],
            "base": ["notas de fundo", "base notes", "notas de base"],
        }
        all_elements = soup.find_all(["h4", "div", "b", "span"])
        for el in all_elements:
            text = el.get_text().strip().lower()
            current_category = None
            for cat, keywords in sections_map.items():
                if text in keywords:
                    current_category = cat
                    break
            if current_category:
                container = el.find_next("div")
                if container:
                    note_links = container.find_all(
                        "a", href=re.compile(r"/(notas|notes)/")
                    )
                    for link in note_links:
                        note_name = link.get_text().strip()
                        if (
                            note_name
                            and note_name not in result[current_category]
                            and len(note_name) < 50
                        ):
                            result[current_category].append(note_name)
        all_text = soup.get_text()
        text_patterns = {
            "top": [
                r"notas de topo são:?\s*(.*?)\.",
                r"top notes are:?\s*(.*?)\.",
            ],
            "heart": [
                r"notas de coração são:?\s*(.*?)\.",
                r"notas de meio são:?\s*(.*?)\.",
                r"heart notes are:?\s*(.*?)\.",
                r"middle notes are:?\s*(.*?)\.",
            ],
            "base": [
                r"notas de fundo são:?\s*(.*?)\.",
                r"base notes are:?\s*(.*?)\.",
            ],
        }
        for cat, regexes in text_patterns.items():
            if not result[cat]:
                for reg in regexes:
                    match = re.search(reg, all_text, re.I | re.DOTALL)
                    if match:
                        items = re.split(r",| e | and ", match.group(1))
                        for item in items:
                            clean = item.strip()
                            if 2 < len(clean) < 40 and clean not in result[cat]:
                                result[cat].append(clean)
        if any(result.values()):
            return result
    except Exception as e:
        pass
    return None


def extrair_metadados_do_html(html: str) -> dict:
    try:
        soup = BeautifulSoup(html, "html.parser")
        resultado = {
            "name": None, "brand": None, "year": None, "perfumer": None,
            "concentration": None, "gender": None, "accords": [],
            "occasions": [], "seasons": [],
        }
        title_tag = soup.find("title")
        if title_tag:
            title_text = title_tag.get_text()
            for conc in ["Eau de Parfum", "Eau de Toilette", "Eau de Cologne",
                         "Parfum", "Extrait de Parfum", "Eau Fraîche"]:
                if conc.lower() in title_text.lower():
                    resultado["concentration"] = conc
                    break
        accord_divs = soup.find_all("div", class_=re.compile(r"accord-box|main-accord|accord-bar", re.I))
        for div in accord_divs:
            name = div.get_text().strip()
            if name and len(name) < 40 and name not in resultado["accords"]:
                resultado["accords"].append(name)
        return resultado
    except Exception as e:
        return {}


def corrigir_marca_e_nome(dados: dict, marca_scraper: str | None = None) -> dict:
    if marca_scraper:
        dados["brand"] = marca_scraper
        return dados
    nome_lower = dados.get("name", "").lower()
    for kw in ["essencial", "kaiak", "homen", "luna", "ília", "humor", "biografia", "ekos"]:
        if kw in nome_lower:
            dados["brand"] = "Natura"
            return dados
    for kw in ["malbec", "lily", "egeo", "quasar", "floratta", "coffee", "insensatez", "arbo"]:
        if kw in nome_lower:
            dados["brand"] = "O Boticário"
            return dados
    return dados


def corrigir_nome(dados: dict, nome_busca: str) -> dict:
    nome = dados.get("name", "").strip()
    lixos = ["for men", "and men", "and women", "pour femme"]
    changed = True
    while changed:
        changed = False
        nome_lower = nome.lower()
        for lixo in lixos:
            pos = nome_lower.find(lixo)
            if pos != -1:
                nome = nome[:pos].strip()
                changed = True
                break
    if not nome or len(nome) < 3:
        nome = nome_busca
    dados["name"] = nome.title()
    return dados


def sao_opostos(termo1: str, termo2: str) -> bool:
    opostos = [
        ("fresco", "quente"),
        ("aquático", "especiado quente"),
        ("aquático", "oriental"),
    ]
    t1, t2 = termo1.lower(), termo2.lower()
    for a, b in opostos:
        if (a in t1 and b in t2) or (b in t1 and a in t2):
            return True
    return False


def montar_classification(classification: str | None, accords: list) -> str:
    termos = [t for t in classification.strip().split() if t.lower() not in {"compartilhável", "compartilhado", "shared"}] if classification else []
    if len(termos) >= 3:
        return " ".join(termos[:3])
    if len(termos) >= 2:
        base = termos[:2]
        base_lower = {t.lower() for t in base}
        tem_baunilha = "baunilha" in base_lower or "vanilla" in base_lower
        tem_chipre_frutado = "chipre" in base_lower and "frutado" in base_lower
        if tem_baunilha or tem_chipre_frutado:
            return " ".join(base)
        tem_gourmand = "gourmand" in base_lower
        if tem_gourmand:
            return " ".join(base)
        for acorde in accords:
            ja_representado = any(
                acorde.lower() in t.lower() or t.lower() in acorde.lower()
                for t in base
            )
            eh_oposto = any(sao_opostos(t, acorde) for t in base)
            eh_ambar_redundante = acorde.lower() in {"âmbar", "ambarado"} and ("oriental" in base_lower or "chipre" in base_lower)
            eh_skip = acorde.lower() in {"rosa", "mel", "patchouli"}
            eh_baunilha_acorde = acorde.lower() in {"baunilha", "vanilla", "abaunilhado"}
            if eh_baunilha_acorde:
                break
            if not ja_representado and not eh_oposto and not eh_ambar_redundante and not eh_skip:
                if acorde.lower() in {"âmbar", "ambarado", "oriental"} and "oriental" not in base_lower:
                    return " ".join(["Oriental"] + base)
                return " ".join(base + [acorde])
        return " ".join(base)
    if len(termos) == 1:
        for acorde in accords:
            if acorde.lower() in {"rosa", "mel", "patchouli"}:
                continue
            if acorde.lower() != termos[0].lower() and not sao_opostos(termos[0], acorde):
                if acorde.lower() in {"âmbar", "ambarado", "oriental"}:
                    if "oriental" not in termos[0].lower():
                        return f"Oriental {termos[0]}"
                    else:
                        continue
                return f"{termos[0]} {acorde}"
        return termos[0]
    if accords:
        resultado = []
        for acorde in accords:
            if acorde.lower() in {"âmbar", "ambarado", "oriental"}:
                if "oriental" not in [r.lower() for r in resultado]:
                    resultado.insert(0, "Oriental")
                continue
            resultado.append(acorde)
            if len(resultado) >= 3:
                break
        return " ".join(resultado[:3]) if resultado else ""
    return ""


def garantir_gourmand_do_classification(profile: str, classification_raw: str | None) -> str:
    if not classification_raw or "gourmand" not in classification_raw.lower():
        return profile
    if "gourmand" in profile.lower():
        return profile
    termos = profile.split()
    if len(termos) >= 3:
        termos = termos[:2]
    termos.append("Gourmand")
    return " ".join(termos)


def formatar_profile(profile: str) -> str:
    if not profile:
        return profile
    profile = profile.lower()
    palavras = profile.split()
    if len(palavras) > 3:
        profile = " ".join(palavras[:3])
    return profile[0].upper() + profile[1:]


def profile_aquatico_do_classification(classification_raw: str | None, accords: list) -> str | None:
    if not classification_raw or ("aquat" not in classification_raw.lower() and "marinh" not in classification_raw.lower()):
        return None
    trad_simples = {
        "woody": "Amadeirado", "oriental": "Oriental", "floral": "Floral",
        "fresh": "Fresco", "spicy": "Especiado", "citrus": "Cítrico",
        "aromatic": "Aromático", "green": "Verde", "fruity": "Frutado",
        "gourmand": "Gourmand", "chypre": "Chipre", "leather": "Couro",
        "aquatic": "Aquático", "amber": "Âmbar", "warm": "Quente", "soft": "Suave",
    }
    palavras = classification_raw.lower().split()
    resto = []
    for p in palavras:
        if "aquat" in p or "marinh" in p:
            continue
        traduzido = trad_simples.get(p, p.capitalize())
        if traduzido not in resto:
            resto.append(traduzido)
    resultado = ["Aquático"] + resto[:1]
    for acorde in accords:
        ja_tem = any(acorde.lower() == r.lower() for r in resultado)
        if not ja_tem:
            resultado.append(acorde)
            break
    return " ".join(resultado[:3])


def garantir_aquatico_por_acordes(profile: str, accords: list) -> str:
    top3 = accords[:3]
    tem_aquatico_top3 = any("aquát" in a.lower() or "aquat" in a.lower() or "marinh" in a.lower() for a in top3)
    if not tem_aquatico_top3:
        return profile
    if "aquát" in profile.lower() or "marinh" in profile.lower():
        return profile
    termos = profile.split()
    if len(termos) >= 3:
        termos = termos[:2]
    termos.append("Aquático")
    return " ".join(termos)


def buscar_perfume(nome: str, pid: str | None = None) -> dict:
    cache_key = f"{nome.strip().lower()}::{pid or ''}"
    if cache_key in st.session_state.get("cache_perfumes", {}):
        cached = st.session_state["cache_perfumes"][cache_key]
        st.session_state["perfume_image"] = cached.get("_image")
        st.session_state["origem_notas"] = cached.get("_origem")
        return cached

    client = Groq(
        api_key=st.secrets.get("GROQ_API_KEY") or os.environ.get("GROQ_API_KEY")
    )
    scraper = FragranticaScraper()

    if pid:
        algolia = buscar_perfume_por_id(pid)
        if not algolia:
            algolia = buscar_perfume_algolia(nome)
    else:
        algolia = buscar_perfume_algolia(nome)
    frag_url = algolia["url"] if algolia else None
    image_url = algolia["thumbnail"] if algolia else None

    perfume_oficial = None
    html_content = None
    og_desc_text = ""

    if frag_url:
        perfume_oficial = scraper.get_perfume_data(frag_url)
    st.session_state["perfume_image"] = image_url

    html_para_meta = html_content
    metadados_html = extrair_metadados_do_html(html_para_meta) if html_para_meta else {}

    origem_notas = "IA (Conhecimento Prévio)"
    notas_contexto = ""

    if perfume_oficial and perfume_oficial.get("notes") and any(perfume_oficial["notes"].values()):
        origem_notas = "Fragrantica (Dados Reais)"
        n = perfume_oficial["notes"]
        notas_contexto = NOTAS_REAIS_TEMPLATE.format(
            top=", ".join(n["top"]) if n["top"] else "não encontrado",
            heart=", ".join(n["heart"]) if n["heart"] else "não encontrado",
            base=", ".join(n["base"]) if n["base"] else "não encontrado",
        )
    elif perfume_oficial and not any(perfume_oficial["notes"].values()):
        try:
            page = requests.get(
                frag_url,
                timeout=12,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept-Language": "pt-BR,pt;q=0.9",
                    "Referer": "https://www.google.com/",
                },
            )
            if page.status_code == 200:
                html_content = page.text
                og = BeautifulSoup(html_content, "html.parser").find("meta", property="og:description")
                if og:
                    og_desc_text = og.get("content", "")
                notas_reais = extrair_notas_do_html(html_content)
                if notas_reais and any(notas_reais.values()):
                    origem_notas = "Fragrantica (Dados Reais)"
                    notas_contexto = NOTAS_REAIS_TEMPLATE.format(
                        top=", ".join(notas_reais["top"]) if notas_reais["top"] else "não encontrado",
                        heart=", ".join(notas_reais["heart"]) if notas_reais["heart"] else "não encontrado",
                        base=", ".join(notas_reais["base"]) if notas_reais["base"] else "não encontrado",
                    )
                    html_para_meta = html_content
        except Exception as e:
            pass
            
    if not notas_contexto:
        notas_contexto = NOTAS_NAO_ENCONTRADAS

    st.session_state["origem_notas"] = origem_notas

    contexto_marca = ""
    fonte = perfume_oficial or {}
    if algolia:
        if not fonte.get("brand") and algolia.get("brand"):
            fonte["brand"] = algolia["brand"]
        if not fonte.get("year") and algolia.get("godina"):
            fonte["year"] = algolia["godina"]
    marca = fonte.get("brand") or (algolia or {}).get("brand")
    if marca:
        contexto_marca += f"\nMarca oficial: {marca}"
    if fonte.get("name"):
        contexto_marca += f"\nNome oficial: {fonte['name']}"
    if fonte.get("year"):
        contexto_marca += f"\nAno: {fonte['year']}"
    if fonte.get("accords"):
        contexto_marca += f"\nAcordes principais (ordem de peso nas barrinhas do Fragrantica): {', '.join(fonte['accords'])}"
    classification_enriquecida = montar_classification(
        fonte.get("classification"), fonte.get("accords", [])
    )
    if classification_enriquecida:
        contexto_marca += f"\nResumo oficial do Fragrantica (frase descritiva do perfume): {classification_enriquecida}"
    if not contexto_marca and algolia and algolia.get("nome"):
        contexto_marca = f"\nNome oficial: {algolia['nome']}"

    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"""Usuário: {nome}
{contexto_marca}
Contexto:
{notas_contexto}

IMPORTANTE:
- Perfil olfativo: você recebeu duas fontes possíveis — os "Acordes principais" (peso das barrinhas) e o "Resumo oficial" (frase descritiva do site). Elas às vezes divergem porque medem coisas diferentes.
  • Se o Resumo oficial contiver uma família olfativa clara e reconhecível (ex: "Woody Aquatic", "Amadeirado Aquático", "Oriental Spicy"), priorize-o como base do profile — ele é a classificação oficial resumida pelo próprio Fragrantica.
  • Se o Resumo oficial estiver ausente, vazio, ou for genérico demais (ex: apenas cita a marca, sem indicar família olfativa), monte o profile combinando os Acordes principais mais dominantes.
  • Em ambos os casos, escreva o profile em português, de forma natural (ex: "Amadeirado Aquático", não apenas liste acordes em sequência).
- Use a marca fornecida no contexto.
- NUNCA ofereça respostas diferentes de perfil olfativo, se retorna por exemplo, cítrico gourmand no description é esse que você vai usar.
- Não altere o nome oficial.
{JSON_FORMAT_PROMPT}
""",
            },
        ],
        temperature=0,
    )

    dados = extract_json(response.choices[0].message.content)
    dados = corrigir_nome(dados, nome)
    marca_scraper = (perfume_oficial or {}).get("brand")
    dados = corrigir_marca_e_nome(dados, marca_scraper)

    dados["profile"] = garantir_gourmand_do_classification(
        dados["profile"], fonte.get("classification")
    )
    profile_aquatico = profile_aquatico_do_classification(
        fonte.get("classification"), fonte.get("accords", [])
    )
    if profile_aquatico:
        dados["profile"] = profile_aquatico
    else:
        if len((fonte.get("classification") or "").split()) < 3:
            dados["profile"] = garantir_aquatico_por_acordes(
                dados["profile"], fonte.get("accords", [])
            )



    if "erba pura" in dados["name"].lower():
        dados["profile"] = "Oriental Frutado"

    if "armani code" in dados["name"].lower() and "women" in dados["name"].lower():
        dados["occasions"] = ["Uso noturno", "Encontros românticos", "Jantares formais"]
        dados["seasons"] = ["Outono", "Inverno"]


    if "secretions magnifiques" in dados["name"].lower():
        dados["notes"] = {
            "top": ["Bom senso"],
            "heart": ["Ainda dá tempo de fechar essa aba"],
            "base": ["Arrependimento eterno"],
            "unified": [],
        }

    dados["profile"] = (
        dados["profile"]
        .replace("Fougere", "Fougère")
        .replace("fougere", "fougère")
    )
    dados["profile"] = dados["profile"].replace("/", " ")
    dados["profile"] = dados["profile"].replace("Âmbar", "Ambarado").replace("âmbar", "ambarado")
    dados["profile"] = (
        dados["profile"]
        .replace("Musk", "Almiscarado")
        .replace("musk", "Almiscarado")
    )
    dados["profile"] = (
        dados["profile"]
        .replace("Couro", "Acoureado")
        .replace("couro", "acoureado")
    )
    dados["profile"] = re.sub(
        r'\b(abaunilhado|baunilha|vanilla)\b',
        'Abaunilhado',
        dados["profile"],
        flags=re.IGNORECASE
    )

    # Garante que Fougère sempre aparece primeiro
    profile_palavras = dados["profile"].split()
    fougere_idx = next((i for i, p in enumerate(profile_palavras) if "fougère" in p.lower()), None)
    if fougere_idx is not None and fougere_idx > 0:
        fougere_termo = profile_palavras.pop(fougere_idx)
        profile_palavras.insert(0, fougere_termo)
        dados["profile"] = " ".join(profile_palavras)

    dados["profile"] = formatar_profile(dados["profile"])
    if "secretions magnifiques" in dados["name"].lower():
        dados["profile"] = "Por que diabos você pesquisaria esse perfume seu louco do caralho"


    if algolia:
        dados["_rating"] = algolia.get("rating")
        dados["_rating_rounded"] = algolia.get("rating_rounded")
        dados["_num_reviews"] = algolia.get("num_reviews") or {}
        dados["_godina"] = algolia.get("godina")
        dados["_spol"] = algolia.get("spol") or ""

    perfumistas = (perfume_oficial or {}).get("perfumers", [])
    TERMOS_GENERICOS_PERFUMISTA = [
        "companies", "such as", "givaudan", "firmenich", "international flavors",
        "iff", "symrise", "mane", "takasago",
    ]
    perfumistas = [
        p for p in perfumistas
        if not any(termo in p.lower() for termo in TERMOS_GENERICOS_PERFUMISTA)
    ]
    dados["_perfumers"] = perfumistas
    dados["_image"] = image_url
    dados["_origem"] = st.session_state.get("origem_notas")
    if "cache_perfumes" not in st.session_state:
        st.session_state["cache_perfumes"] = {}
    st.session_state["cache_perfumes"][cache_key] = dados
    return dados


# ── UI ─────────────────────────────────────────────────────────────────────────

if "query_confirmada" not in st.session_state:
    st.session_state["query_confirmada"] = None

query_confirmada = st.session_state.get("query_confirmada")

# ── TELA DO PERFUME ──────────────────────────────────────────────────────────
if query_confirmada:
    st.markdown('<div class="perfume-padding">&nbsp;</div>', unsafe_allow_html=True)
    if st.button("← Voltar", key="btn_voltar"):
        st.session_state["query_confirmada"] = None
        st.session_state["query_confirmada_id"] = None
        st.rerun()

    with st.spinner("Buscando dados reais no Fragrantica..."):
        try:
            pid_selecionado = st.session_state.get("query_confirmada_id")
            dados = buscar_perfume(query_confirmada, pid=pid_selecionado)

            img_url = st.session_state.get("perfume_image")
            img_tag = (
                f'<img src="{img_url}" style="width:180px;border-radius:6px;object-fit:contain">'
                if img_url else ""
            )

            tags_html = "".join([
                f'<span class="occ-tag">{t}</span>'
                for t in dados.get("occasions", []) + dados.get("seasons", [])
            ])

            notas = dados["notes"]
            unified_list = notas.get("unified", [])
            top_notes = "<br>".join(notas.get("top", []))
            heart_notes = "<br>".join(notas.get("heart", []))
            base_notes = "<br>".join(notas.get("base", []))

            _rating = dados.get("_rating")
            _rating_rounded = dados.get("_rating_rounded")
            _num_reviews = dados.get("_num_reviews") or {}
            if _rating_rounded is not None:
                _full = int(_rating_rounded)
                _half = 1 if (_rating_rounded - _full) >= 0.5 else 0
                _empty = 5 - _full - _half
                _estrelas = "★" * _full + ("½" if _half else "") + "☆" * _empty
                _total = sum(_num_reviews.values()) if isinstance(_num_reviews, dict) else 0
                _total_str = f"{_total:,}".replace(",", ".") if _total else ""
                _avs = f"({_total_str} avaliações)" if _total_str else ""
                estrelas_html = (
                    f'<div style="margin:3px 0 6px">'
                    f'<span style="color:#f0c040;font-size:0.9rem;letter-spacing:1px">{_estrelas}</span>'
                    f'<span style="color:#888;font-size:0.75rem;margin-left:6px">{_rating:.1f}/5</span>'
                    f'<span style="color:#555;font-size:0.65rem;margin-left:4px">{_avs}</span>'
                    f"</div>"
                )
            else:
                estrelas_html = ""

            _godina = dados.get("_godina")
            _spol = dados.get("_spol") or ""
            _perfumers = dados.get("_perfumers") or []

            meta_parts = []
            if _spol:
                meta_parts.append(_spol)
            if _godina:
                meta_parts.append(f"Lançamento: {_godina}")
            if _perfumers:
                label_p = "Perfumistas" if len(_perfumers) > 1 else "Perfumista"
                meta_parts.append(f"{label_p}: {', '.join(_perfumers)}")
            meta_html = (
                "<div style='font-size:0.78rem;color:#F2FOEF;margin:4px 0 2px'>"
                + "  ·  ".join(meta_parts)
                + "</div>"
            ) if meta_parts else ""

            if unified_list and not (notas.get("top") or notas.get("heart") or notas.get("base")):
                unified_html = "<br>".join(unified_list)
                notes_section = (
                    f'<div class="notes-single">'
                    f'<div class="notes-inline-title">Notas</div>'
                    f'<div class="notes-inline-item">{unified_html}</div>'
                    f"</div>"
                )
            else:
                notes_section = (
                    f'<div class="notes-inline">'
                    f'<div><div class="notes-inline-title">Topo</div><div class="notes-inline-item">{top_notes}</div></div>'
                    f'<div><div class="notes-inline-title">Coração</div><div class="notes-inline-item">{heart_notes}</div></div>'
                    f'<div><div class="notes-inline-title">Fundo</div><div class="notes-inline-item">{base_notes}</div></div>'
                    f"</div>"
                )

            card_top = (
                f'<div class="perfume-card-inner" style="display:flex;gap:16px;align-items:flex-start;margin-top:0.5rem">'
                f'<div style="flex-shrink:0">{img_tag}</div>'
                f'<div style="flex:1;min-width:0">'
                f'<div class="perfume-name">{dados["name"]}</div>'
                f'<div class="perfume-brand">{dados["brand"]}</div>'
                f'<span class="profile-badge">{dados["profile"]}</span>'
            )

            card_bottom = (
                f"{meta_html}"
                f'<div style="margin-bottom:6px">{tags_html}</div>'
                f"{notes_section}"
                f"</div>"
                f"</div>"
            )

            card_html = card_top + estrelas_html + card_bottom
            st.markdown(card_html, unsafe_allow_html=True)
        except Exception as e:
            st.error(f"Erro ao processar: {e}")

# ── TELA HOME ────────────────────────────────────────────────────────────────
elif not st.session_state.get("loading"):
    st.markdown("""
<div style="text-align:center; padding: 7rem 0 2.5rem 0;">
    <div style="font-size:2.2rem; font-weight:800; color:#fff; letter-spacing:0.02em;">✦ Sillage By Bernas</div>
    <div style="font-size:0.95rem; color:#ccc; margin-top:0.4rem;">Busque por qualquer perfume para ver sua pirâmide olfativa real.</div>
</div>
""", unsafe_allow_html=True)

    _, col_busca, _ = st.columns([2, 12, 2])
    with col_busca:
        texto = st.text_input(
            "Busca",
            value=st.session_state.get("ultimo_nome", ""),
            placeholder="Ex: Sauvage, Tobacco Vanille, Malbec...",
            key="campo_busca",
            label_visibility="collapsed",
        )

    if texto and len(texto.strip()) >= 2:
        sugestoes = autocomplete_algolia(texto)
        for s in sugestoes:
            nome = s.get("naslov", "")
            marca = s.get("dizajner", "")
            thumb = s.get("thumbnail", "")
            cols = st.columns([1, 12])
            with cols[0]:
                if thumb:
                    st.image(thumb, width=38)
            with cols[1]:
                label = f"{nome}  —  {marca}" if marca else nome
                if st.button(label, key=f"sug_{s['id']}"):
                    st.session_state["query_confirmada"] = nome
                    st.session_state["query_confirmada_id"] = s.get("id")
                    st.session_state["ultimo_nome"] = texto
                    st.rerun()
        st.markdown('<div style="min-height: 280px"></div>', unsafe_allow_html=True)
    else:
        st.markdown('<div style="min-height: 280px"></div>', unsafe_allow_html=True)
