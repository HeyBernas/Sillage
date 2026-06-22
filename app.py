import os
import streamlit as st
import streamlit.components.v1 as components
import json
import re
import requests
from groq import Groq
from bs4 import BeautifulSoup
from config import SYSTEM_PROMPT, NOTAS_REAIS_TEMPLATE, NOTAS_NAO_ENCONTRADAS, JSON_FORMAT_PROMPT
from scraper import FragranticaScraper, buscar_perfume_algolia, autocomplete_algolia

st.set_page_config(
    page_title="Assistente de Perfumes",
    page_icon="🪷",
    layout="centered"
)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@400;600;700&family=Inter:wght@300;400;500&display=swap');

/* ── Fundo e base ── */
.stApp {
    background-color: #0c0c0e !important;
}
.stMainBlockContainer {
    padding-top: 2.5rem !important;
    max-width: 820px !important;
}

/* ── Título ── */
.sillage-title {
    font-family: 'Playfair Display', serif;
    font-size: 2.4rem;
    font-weight: 700;
    color: #e8d5a3;
    letter-spacing: 0.04em;
    margin-bottom: 0.1rem;
}
.sillage-subtitle {
    font-family: 'Inter', sans-serif;
    font-size: 0.82rem;
    color: #5a5040;
    letter-spacing: 0.06em;
    margin-bottom: 1.4rem;
    text-transform: uppercase;
}

/* ── Input de busca ── */
div[data-testid="stTextInput"] input {
    font-family: 'Inter', sans-serif !important;
    background: #131210 !important;
    border: 1px solid #2e2a20 !important;
    border-radius: 4px !important;
    color: #e0d5c0 !important;
    font-size: 0.88rem !important;
}
div[data-testid="stTextInput"] input::placeholder {
    color: #3a3428 !important;
}
input:focus { border-color: #8a6f3a !important; box-shadow: none !important; outline: none !important; }
[data-baseweb="input"]:focus-within { border-color: #8a6f3a !important; box-shadow: none !important; }

/* ── Botões de sugestão do autocomplete ── */
div[data-testid="stVerticalBlock"] div[data-testid="stHorizontalBlock"] button {
    background: transparent !important;
    border: none !important;
    border-bottom: 1px solid #1e1c16 !important;
    border-radius: 0 !important;
    color: #c8b98a !important;
    font-family: 'Inter', sans-serif !important;
    font-size: 0.82rem !important;
    text-align: left !important;
    padding: 6px 4px !important;
    box-shadow: none !important;
}
div[data-testid="stVerticalBlock"] div[data-testid="stHorizontalBlock"] button:hover {
    color: #e8d5a3 !important;
    background: #161410 !important;
}

/* ── Botão X ── */
div[data-testid="stColumns"] div[data-testid="stVerticalBlock"]:last-child button {
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    color: #3a3428 !important;
    font-size: 1rem !important;
    padding: 0 !important;
    min-height: unset !important;
    height: 38px !important;
    width: 100% !important;
}
div[data-testid="stColumns"] div[data-testid="stVerticalBlock"]:last-child button:hover {
    color: #8a6f3a !important;
    background: transparent !important;
}

/* ── Card do perfume ── */
.perfume-name {
    font-family: 'Playfair Display', serif;
    font-size: 1.3rem;
    font-weight: 600;
    color: #e8d5a3;
    margin-bottom: 0.1rem;
    line-height: 1.2;
}
.perfume-brand {
    font-family: 'Inter', sans-serif;
    color: #5a5040;
    font-size: 0.75rem;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    margin-bottom: 0.4rem;
}
.profile-badge {
    display: inline-block;
    background: transparent;
    border: 1px solid #3a2e1a;
    color: #a07840;
    border-radius: 2px;
    padding: 2px 10px;
    font-family: 'Inter', sans-serif;
    font-size: 0.68rem;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    margin-bottom: 0.5rem;
}

/* ── Tags ocasião/estação ── */
.occ-tag {
    display: inline-block;
    background: #131210;
    border: 1px solid #2a2418;
    border-radius: 2px;
    padding: 2px 8px;
    font-family: 'Inter', sans-serif;
    font-size: 0.65rem;
    letter-spacing: 0.06em;
    margin: 2px;
    color: #5a5040;
    text-transform: uppercase;
}

/* ── Pirâmide de notas ── */
.notes-inline {
    margin-top: 0.6rem;
    display: grid;
    grid-template-columns: 1fr 1fr 1fr;
    gap: 12px;
    border-top: 1px solid #1e1c16;
    padding-top: 0.6rem;
}
.notes-inline-title {
    font-family: 'Inter', sans-serif;
    font-size: 0.58rem;
    color: #4a4030;
    text-transform: uppercase;
    letter-spacing: 0.12em;
    margin-bottom: 4px;
    font-weight: 500;
}
.notes-inline-item {
    font-family: 'Inter', sans-serif;
    font-size: 0.75rem;
    color: #9a8a6a;
    line-height: 1.5;
}

/* ── Spinner ── */
.stSpinner > div { border-top-color: #8a6f3a !important; }

/* ── Captions ── */
.stCaptionContainer {
    font-family: 'Inter', sans-serif !important;
    font-size: 0.68rem !important;
    color: #3a3428 !important;
    margin: 1px 0 !important;
}

/* ── Esconde elementos padrão do Streamlit ── */
#MainMenu, footer, header { visibility: hidden !important; }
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
    # Se o scraper já extraiu a marca do briefing do Fragrantica, usa ela diretamente
    if marca_scraper:
        dados["brand"] = marca_scraper
        return dados
    # Fallback: heurísticas por keyword no nome (para quando o scraper não conseguiu)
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


def corrigir_concentracao(dados: dict, concentracao_scraper: str | None = None) -> dict:
    """
    Prioridade:
    1. Concentração extraída pelo scraper do title/slug do Fragrantica (única fonte confiável)
    2. Concentração inferida pela IA com base no segmento da marca
    3. Fallback: valida se o que a IA retornou é um valor reconhecido
    """
    VALID = {
        "Parfum", "Extrait de Parfum", "Eau de Parfum",
        "Eau de Toilette", "Eau de Cologne", "Eau Fraîche",
        "Deo Parfum", "Desodorante Colônia", "Colônia"
    }
    if concentracao_scraper:
        dados["concentration"] = concentracao_scraper
        print(f"[DEBUG] Concentração do scraper: {concentracao_scraper}")
        return dados
    conc = dados.get("concentration", "").strip()
    if conc in VALID:
        return dados
    dados["concentration"] = "Concentração não informada"
    return dados


def extrair_concentracao_do_snippet(snippets: str) -> str | None:
    for conc in ["Extrait de Parfum", "Eau de Parfum", "Eau de Toilette", "Eau de Cologne", "Parfum", "Eau Fraîche"]:
        if conc.lower() in snippets.lower():
            print(f"[DEBUG] Concentração encontrada no snippet: {conc}")
            return conc
    return None


def buscar_perfume(nome: str) -> dict:
    cache_key = nome.strip().lower()
    if cache_key in st.session_state.get("cache_perfumes", {}):
        print(f"[DEBUG] Cache hit: {nome}")
        cached = st.session_state["cache_perfumes"][cache_key]
        st.session_state["perfume_image"] = cached.get("_image")
        st.session_state["origem_notas"] = cached.get("_origem")
        return cached

    client = Groq(api_key=st.secrets.get("GROQ_API_KEY") or os.environ.get("GROQ_API_KEY"))
    scraper = FragranticaScraper()

    # ── 1. Algolia: slug + id + imagem ────────────────────────────────────────
    algolia = buscar_perfume_algolia(nome)
    frag_url   = algolia["url"]       if algolia else None
    image_url  = algolia["thumbnail"] if algolia else None
    print(f"[DEBUG] Algolia → url={frag_url} | img={image_url}")

    # ── 2. Scraping da página (notas, acordes, metadados) ────────────────────
    perfume_oficial = None
    html_content    = None

    if frag_url:
        print(f"[DEBUG] Chamando scraper para: {frag_url}")
        perfume_oficial = scraper.get_perfume_data(frag_url)
        if perfume_oficial:
            # Imagem da página sobrescreve só se Algolia não trouxe
            if not image_url and perfume_oficial.get("image"):
                image_url = perfume_oficial["image"]
        else:
            # Scraper bloqueado — tenta HTML bruto para extrair notas e metadados
            try:
                page = requests.get(frag_url, timeout=12, headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept-Language": "pt-BR,pt;q=0.9",
                    "Referer": "https://www.google.com/"
                })
                if page.status_code == 200:
                    html_content = page.text
                    print(f"[DEBUG] HTML bruto obtido: {len(html_content)} chars")
                    # Imagem do HTML como fallback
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

    # ── 3. Metadados do HTML ──────────────────────────────────────────────────
    html_para_meta = html_content
    metadados_html = extrair_metadados_do_html(html_para_meta) if html_para_meta else {}

    # ── 4. Notas: scraper > HTML bruto > IA ──────────────────────────────────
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
        # Scraper retornou 200 mas notas vazias — tenta extrair do HTML bruto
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

    # ── 5. Contexto de marca para a IA ───────────────────────────────────────
    contexto_marca = ""
    fonte = perfume_oficial or {}
    if fonte.get("brand"):          contexto_marca += f"\nMarca oficial: {fonte['brand']}"
    if fonte.get("name"):           contexto_marca += f"\nNome oficial: {fonte['name']}"
    if fonte.get("concentration"):  contexto_marca += f"\nConcentração oficial: {fonte['concentration']}"
    if fonte.get("year"):           contexto_marca += f"\nAno: {fonte['year']}"
    if fonte.get("accords"):        contexto_marca += f"\nAcordes principais: {', '.join(fonte['accords'])}"
    if fonte.get("classification"): contexto_marca += f"\nClassificação: {fonte['classification']}"
    # Nome da Algolia como fallback se o scraper não retornou
    if not contexto_marca and algolia and algolia.get("nome"):
        contexto_marca = f"\nNome oficial: {algolia['nome']}"

    # ── 6. Chamada à IA ───────────────────────────────────────────────────────
    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"""Usuário: {nome}
{contexto_marca}
Contexto:
{notas_contexto}

IMPORTANTE:
- Perfil olfativo: Derive a família olfativa combinando os acordes MAIS DOMINANTES (ex: Oriental Amadeirado Especiado, não apenas liste acordes em sequência).
- Use a marca fornecida no contexto.
- Não altere o nome oficial.
{JSON_FORMAT_PROMPT}
"""}
        ],
        temperature=0.1
    )

    dados = extract_json(response.choices[0].message.content)
    dados = corrigir_nome(dados, nome)
    marca_scraper = (perfume_oficial or {}).get("brand")
    dados = corrigir_marca_e_nome(dados, marca_scraper)
    concentracao_scraper = (perfume_oficial or {}).get("concentration")
    dados = corrigir_concentracao(dados, concentracao_scraper)

    dados["_image"] = image_url
    dados["_origem"] = st.session_state.get("origem_notas")
    if "cache_perfumes" not in st.session_state:
        st.session_state["cache_perfumes"] = {}
    st.session_state["cache_perfumes"][cache_key] = dados
    return dados


# ── UI ─────────────────────────────────────────────────────────────────────────

st.markdown('<div class="sillage-title">✦ Sillage</div>', unsafe_allow_html=True)
st.markdown('<div class="sillage-subtitle">Descubra a pirâmide olfativa real de qualquer perfume.</div>', unsafe_allow_html=True)

if "query_confirmada" not in st.session_state:
    st.session_state["query_confirmada"] = None

query_confirmada = st.session_state.get("query_confirmada")

# Search bar sempre visível + ✕ ao lado
col_busca, col_x = st.columns([20, 1])
with col_busca:
    texto = st.text_input(
        "Busca",
        value=query_confirmada or "",
        placeholder="Ex: Sauvage, Tobacco Vanille, Malbec...",
        key="campo_busca",
        label_visibility="collapsed",
    )
with col_x:
    if query_confirmada:
        if st.button("✕", key="btn_limpar"):
            st.session_state["query_confirmada"] = None
            st.rerun()

# Apagar o campo limpa a busca
if query_confirmada and not texto.strip():
    st.session_state["query_confirmada"] = None
    st.rerun()

query = None

if query_confirmada:
    query = query_confirmada
elif texto and len(texto.strip()) >= 2:
    sugestoes = autocomplete_algolia(texto)
    for s in sugestoes:
        cols = st.columns([1, 12])
        with cols[0]:
            if s.get("thumbnail"):
                st.image(s["thumbnail"], width=38)
        with cols[1]:
            nome  = s.get("naslov", "")
            marca = s.get("dizajner", "")
            label = f"{nome}  —  {marca}" if marca else nome
            if st.button(label, key=f"sug_{s['id']}"):
                st.session_state["query_confirmada"] = nome
                st.rerun()

if query:
    with st.spinner("Buscando dados reais no Fragrantica..."):
        try:
            dados = buscar_perfume(query)
            img_url = st.session_state.get("perfume_image")
            img_tag = f'<img src="{img_url}" style="width:180px;border-radius:6px;object-fit:contain">' if img_url else ""

            tags_html = "".join([
                f'<span class="occ-tag">{t}</span>'
                for t in dados.get("occasions", []) + dados.get("seasons", [])
            ])

            notas = dados["notes"]
            top_notes   = "<br>".join(notas.get("top",   []))
            heart_notes = "<br>".join(notas.get("heart", []))
            base_notes  = "<br>".join(notas.get("base",  []))
            origem = st.session_state.get("origem_notas", "")

            card_html = f"""
<div style="display:flex;gap:16px;align-items:flex-start;margin-top:0.5rem">
  <div style="flex-shrink:0">{img_tag}</div>
  <div style="flex:1;min-width:0">
    <div class="perfume-name">{dados["name"]}</div>
    <div class="perfume-brand">{dados["brand"]}</div>
    <span class="profile-badge">{dados["profile"]}</span>
    <div style="font-size:0.72rem;color:#888;margin:2px 0">Concentração: {dados["concentration"]}</div>
    <div style="font-size:0.72rem;color:#888;margin-bottom:4px">Fonte das notas: {origem}</div>
    <div style="margin-bottom:6px">{tags_html}</div>
    <div class="notes-inline">
      <div>
        <div class="notes-inline-title">Topo</div>
        <div class="notes-inline-item">{top_notes}</div>
      </div>
      <div>
        <div class="notes-inline-title">Coração</div>
        <div class="notes-inline-item">{heart_notes}</div>
      </div>
      <div>
        <div class="notes-inline-title">Fundo</div>
        <div class="notes-inline-item">{base_notes}</div>
      </div>
    </div>
  </div>
</div>
"""
            st.markdown(card_html, unsafe_allow_html=True)
        except Exception as e:
            st.error(f"Erro ao processar: {e}")
