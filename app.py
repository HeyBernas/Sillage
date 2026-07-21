import os
import streamlit as st
import streamlit.components.v1 as components
import json
import re
import requests
from groq import Groq
from bs4 import BeautifulSoup
from config import SYSTEM_PROMPT, NOTAS_REAIS_TEMPLATE, NOTAS_NAO_ENCONTRADAS, JSON_FORMAT_PROMPT
from scraper import FragranticaScraper, buscar_perfume_algolia, autocomplete_algolia, buscar_perfume_por_id
from PIL import Image


st.set_page_config(
    page_title="Sillage By Bernas",
    page_icon=Image.open("images/favicon.png"),

    layout="centered"
)

st.markdown("<script>document.title = 'Sillage By Bernas'</script>", unsafe_allow_html=True)
st.markdown("""
<style>
/* Layout geral */
.stMainBlockContainer { padding-top: 0.5rem !important; max-width: 860px !important; }

/* Card do perfume */
.perfume-name  { font-size: 1.15rem; font-weight: 700; margin-bottom: 0.1rem; line-height: 1.2; }
.perfume-brand { color: #888; font-size: 0.82rem; margin-bottom: 0.35rem; }

.profile-badge {
    display: inline-block;
    background: #e8f0fe;
    color: #1a56db;
    border-radius: 20px;
    padding: 1px 10px;
    font-size: 0.75rem;
    margin-bottom: 0.4rem;
}

/* Tags ocasião/estação */
.occ-tag {
    display: inline-block;
    background: #2a2a3e;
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
    color: #777;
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

/* Botão X — sem borda, parece ícone */
div[data-testid="stColumns"] div[data-testid="stVerticalBlock"]:last-child button {
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    color: #888 !important;
    font-size: 1rem !important;
    padding: 0 !important;
    min-height: unset !important;
    height: 38px !important;
    width: 100% !important;
}
div[data-testid="stColumns"] div[data-testid="stVerticalBlock"]:last-child button:hover {
    color: #ccc !important;
    background: transparent !important;
}

/* ── Responsivo mobile ── */
@media (max-width: 640px) {
    .stMainBlockContainer { padding: 1rem 0.5rem !important; }

    /* Card: empilha foto em cima das infos */
    .perfume-card-inner {
        flex-direction: column !important;
        align-items: center !important;
    }
    .perfume-card-inner img {
        width: 140px !important;
        margin-bottom: 0.8rem !important;
    }

    /* Notas: mantém 3 colunas mesmo no mobile, só aperta o gap */
    .notes-inline {
        grid-template-columns: 1fr 1fr 1fr !important;
        gap: 6px !important;
    }

    /* Fonte maior pra leitura no celular */
    .perfume-name  { font-size: 1.1rem !important; }
    .notes-inline-item { font-size: 0.78rem !important; }

    /* Tags quebram linha melhor */
    .occ-tag { font-size: 0.68rem !important; }
}
</style>
""", unsafe_allow_html=True)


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
            "top":   ["notas de topo", "top notes"],
            "heart": ["notas de coração", "heart notes", "middle notes"],
            "base":  ["notas de fundo", "base notes", "notas de base"]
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
                    note_links = container.find_all("a", href=re.compile(r"/(notas|notes)/"))
                    for link in note_links:
                        note_name = link.get_text().strip()
                        if note_name and note_name not in result[current_category] and len(note_name) < 50:
                            result[current_category].append(note_name)
        all_text = soup.get_text()
        text_patterns = {
            "top":   [r"notas de topo são:?\s*(.*?)\.", r"top notes are:?\s*(.*?)\."],
            "heart": [r"notas de coração são:?\s*(.*?)\.", r"notas de meio são:?\s*(.*?)\.", r"heart notes are:?\s*(.*?)\.", r"middle notes are:?\s*(.*?)\."],
            "base":  [r"notas de fundo são:?\s*(.*?)\.", r"base notes are:?\s*(.*?)\."]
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
        print(f"[DEBUG] Notas extraídas do HTML: {result}")
        if any(result.values()):
            return result
    except Exception as e:
        print(f"[DEBUG] Erro no parsing de notas: {e}")
    return None


def extrair_metadados_do_html(html: str) -> dict:
    try:
        soup = BeautifulSoup(html, "html.parser")
        resultado = {
            "name": None, "brand": None, "year": None, "perfumer": None,
            "concentration": None, "gender": None, "accords": [], "occasions": [], "seasons": []
        }
        title_tag = soup.find("title")
        if title_tag:
            title_text = title_tag.get_text()
            print(f"[DEBUG] Title da página: {title_text}")
            for conc in ["Eau de Parfum", "Eau de Toilette", "Eau de Cologne", "Parfum", "Extrait de Parfum", "Eau Fraîche"]:
                if conc.lower() in title_text.lower():
                    resultado["concentration"] = conc
                    print(f"[DEBUG] Concentração encontrada no title: {conc}")
                    break
        accord_divs = soup.find_all("div", class_=re.compile(r"accord-box|main-accord|accord-bar", re.I))
        for div in accord_divs:
            name = div.get_text().strip()
            if name and len(name) < 40 and name not in resultado["accords"]:
                resultado["accords"].append(name)
        return resultado
    except Exception as e:
        print(f"[DEBUG] Erro ao extrair metadados: {e}")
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
    lixos = ["for men", "for women", "and men", "and women", "pour homme", "pour femme"]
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
    termos = classification.strip().split() if classification else []
    if len(termos) >= 2:
        base = termos[:2]
        for acorde in accords:
            ja_representado = any(
                acorde.lower() in t.lower() or t.lower() in acorde.lower() for t in base
            )
            eh_oposto = any(sao_opostos(t, acorde) for t in base)
            if not ja_representado and not eh_oposto:
                return " ".join(base + [acorde])
        return " ".join(base)
    if len(termos) == 1:
        for acorde in accords:
            if acorde.lower() != termos[0].lower() and not sao_opostos(termos[0], acorde):
                return f"{termos[0]} {acorde}"
        return termos[0]
    return " ".join(accords[:3]) if accords else ""


def garantir_gourmand_do_classification(profile: str, classification_raw: str | None) -> str:
    """Se o classification oficial do Fragrantica contém 'gourmand' mas o
    profile final não menciona isso (porque montar_classification só pega
    os 2 primeiros termos do classification, então 'gourmand' pode ficar
    de fora se vier em 3º lugar ou depois), garante que apareça.
    """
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
    return profile[0].upper() + profile[1:]


def profile_aquatico_do_classification(classification_raw: str | None, accords: list) -> str | None:
    """Se o classification BRUTO (a frase oficial do Fragrantica, não os
    acordes soltos que podem ter peso baixo) contém 'aquatic'/'aquático',
    monta o profile como Aquático + resto do classification + 1 acorde
    diferente. Retorna None se não for esse caso — evita falsos positivos
    tipo Malbec Noir, que tem Aquático como acorde secundário de peso baixo
    mas não é um perfume aquático de verdade.
    """
    if not classification_raw or "aquat" not in classification_raw.lower():
        return None

    trad_simples = {
        "woody": "Amadeirado", "oriental": "Oriental", "floral": "Floral",
        "fresh": "Fresco", "spicy": "Especiado", "citrus": "Cítrico",
        "aromatic": "Aromático", "green": "Verde", "fruity": "Frutado",
        "gourmand": "Gourmand", "chypre": "Chipre", "leather": "Couro",
        "aquatic": "Aquático", "amber": "Âmbar", "warm": "Quente",
        "soft": "Suave",
    }
    palavras = classification_raw.lower().split()
    resto = []
    for p in palavras:
        if "aquat" in p:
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
    """Fallback quando o classification não menciona aquático: só
    considera aquático se estiver entre os 3 primeiros acordes (peso
    alto), evitando falso positivo tipo Malbec Noir (aquático em posição
    baixa/irrelevante nas barrinhas). Cobre casos como Quasar Rush, que
    é aquático de verdade mas o classification oficial é só "Fougère
    Aromatic" sem menção a isso.
    """
    top3 = accords[:3]
    tem_aquatico_top3 = any("aquát" in a.lower() or "aquat" in a.lower() for a in top3)
    if not tem_aquatico_top3:
        return profile
    if "aquát" in profile.lower():
        return profile
    termos = profile.split()
    if len(termos) >= 3:
        termos = termos[:2]
    termos.append("Aquático")
    return " ".join(termos)


def buscar_perfume(nome: str, pid: str | None = None) -> dict:
    cache_key = f"{nome.strip().lower()}::{pid or ''}"
    if cache_key in st.session_state.get("cache_perfumes", {}):
        print(f"[DEBUG] Cache hit: {nome}")
        cached = st.session_state["cache_perfumes"][cache_key]
        st.session_state["perfume_image"] = cached.get("_image")
        st.session_state["origem_notas"] = cached.get("_origem")
        return cached

    client = Groq(api_key=st.secrets.get("GROQ_API_KEY") or os.environ.get("GROQ_API_KEY"))
    scraper = FragranticaScraper()

    if pid:
        algolia = buscar_perfume_por_id(pid)
        if not algolia:
            algolia = buscar_perfume_algolia(nome)
    else:
        algolia = buscar_perfume_algolia(nome)
    frag_url   = algolia["url"]       if algolia else None
    image_url  = algolia["thumbnail"] if algolia else None
    print(f"[DEBUG] Algolia → url={frag_url} | img={image_url} | pid_usado={pid}")

    perfume_oficial = None
    html_content    = None

    if frag_url:
        print(f"[DEBUG] Chamando scraper para: {frag_url}")
        perfume_oficial = scraper.get_perfume_data(frag_url)
        if perfume_oficial:
            if not image_url and perfume_oficial.get("image"):
                image_url = perfume_oficial["image"]
        else:
            try:
                page = requests.get(frag_url, timeout=12, headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept-Language": "pt-BR,pt;q=0.9",
                    "Referer": "https://www.google.com/"
                })
                if page.status_code == 200:
                    html_content = page.text
                    print(f"[DEBUG] HTML bruto obtido: {len(html_content)} chars")
                    if not image_url:
                        soup_img = BeautifulSoup(html_content, "html.parser")
                        img_tag = soup_img.find("img", {"itemprop": "image"})
                        if img_tag:
                            image_url = img_tag.get("src")
                else:
                    print(f"[DEBUG] Fragrantica bloqueou: {page.status_code}")
            except Exception as e:
                print(f"[DEBUG] Erro HTML bruto: {e}")

    st.session_state["perfume_image"] = image_url

    html_para_meta = html_content
    metadados_html = extrair_metadados_do_html(html_para_meta) if html_para_meta else {}

    origem_notas  = "IA (Conhecimento Prévio)"
    notas_contexto = ""

    if perfume_oficial and perfume_oficial.get("notes") and any(perfume_oficial["notes"].values()):
        origem_notas = "Fragrantica (Dados Reais)"
        n = perfume_oficial["notes"]
        notas_contexto = NOTAS_REAIS_TEMPLATE.format(
            top=  ", ".join(n["top"])   if n["top"]   else "não encontrado",
            heart=", ".join(n["heart"]) if n["heart"] else "não encontrado",
            base= ", ".join(n["base"])  if n["base"]  else "não encontrado",
        )
    elif perfume_oficial and not any(perfume_oficial["notes"].values()):
        try:
            page = requests.get(frag_url, timeout=12, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept-Language": "pt-BR,pt;q=0.9",
                "Referer": "https://www.google.com/"
            })
            if page.status_code == 200:
                html_content = page.text
                og = BeautifulSoup(html_content, "html.parser").find("meta", property="og:description")
                print(f"[DEBUG] og:description: {og.get('content', '')[:400] if og else 'NAO ENCONTRADO'}")
                notas_reais = extrair_notas_do_html(html_content)
                if notas_reais and any(notas_reais.values()):
                    origem_notas = "Fragrantica (Dados Reais)"
                    notas_contexto = NOTAS_REAIS_TEMPLATE.format(
                        top=  ", ".join(notas_reais["top"])   if notas_reais["top"]   else "não encontrado",
                        heart=", ".join(notas_reais["heart"]) if notas_reais["heart"] else "não encontrado",
                        base= ", ".join(notas_reais["base"])  if notas_reais["base"]  else "não encontrado",
                    )
                    html_para_meta = html_content
        except Exception as e:
            print(f"[DEBUG] Erro fallback HTML: {e}")

    if not notas_contexto:
        notas_contexto = NOTAS_NAO_ENCONTRADAS

    st.session_state["origem_notas"] = origem_notas

    contexto_marca = ""
    fonte = perfume_oficial or {}
    if fonte.get("brand"):          contexto_marca += f"\nMarca oficial: {fonte['brand']}"
    if fonte.get("name"):           contexto_marca += f"\nNome oficial: {fonte['name']}"
    if fonte.get("year"):           contexto_marca += f"\nAno: {fonte['year']}"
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
            {"role": "user", "content": f"""Usuário: {nome}
{contexto_marca}
Contexto:
{notas_contexto}

IMPORTANTE:
- Perfil olfativo: você recebeu duas fontes possíveis — os "Acordes principais" (peso das barrinhas) e o "Resumo oficial" (frase descritiva do site). Elas às vezes divergem porque medem coisas diferentes.
  • Se o Resumo oficial contiver uma família olfativa clara e reconhecível (ex: "Woody Aquatic", "Amadeirado Aquático", "Oriental Spicy"), priorize-o como base do profile — ele é a classificação oficial resumida pelo próprio Fragrantica.
  • Se o Resumo oficial estiver ausente, vazio, ou for genérico demais (ex: apenas cita a marca, sem indicar família olfativa), monte o profile combinando os Acordes principais mais dominantes.
  • Em ambos os casos, escreva o profile em português, de forma natural (ex: "Amadeirado Aquático", não apenas liste acordes em sequência).
- Use a marca fornecida no contexto.
- Não altere o nome ofic
