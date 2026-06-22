import os
import streamlit as st
from streamlit_keyup import st_keyup
import json
import re
import requests
from groq import Groq
from bs4 import BeautifulSoup
from config import SYSTEM_PROMPT, NOTAS_REAIS_TEMPLATE, NOTAS_NAO_ENCONTRADAS, JSON_FORMAT_PROMPT
from scraper import FragranticaScraper, buscar_perfume_algolia, autocomplete_algolia

st.set_page_config(
    page_title="Assistente de Perfumes",
    page_icon="🧴",
    layout="centered"
)

st.markdown("""
<style>
/* Layout geral */
.stMainBlockContainer { padding-top: 1rem !important; max-width: 860px !important; }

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

/* Captions menores */
.stCaptionContainer { font-size: 0.72rem !important; margin: 1px 0 !important; }

/* Metadados textuais do card */
.meta-item { font-size: 0.7rem; color: #666; display: block; line-height: 1.6; }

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

/* Remove foco azul dos inputs */
input:focus { border-color: transparent !important; box-shadow: none !important; outline: none !important; }
[data-baseweb="input"]:focus-within { border-color: transparent !important; box-shadow: none !important; }

/* Wrapper relativo para sobrepor o X no input */
.search-wrapper {
    position: relative;
}
.search-wrapper [data-testid="stTextInput"] {
    width: 100%;
}
.search-clear-btn {
    position: absolute;
    right: 12px;
    top: 50%;
    transform: translateY(-50%);
    cursor: pointer;
    color: #888;
    font-size: 1rem;
    line-height: 1;
    z-index: 10;
    user-select: none;
}
.search-clear-btn:hover {
    color: #ccc;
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
            "gender": None, "accords": [], "occasions": [], "seasons": []
        }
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


    if concentracao_algolia:
        dados["concentration"] = concentracao_algolia
        print(f"[DEBUG] Concentração do Algolia: {concentracao_algolia}")
        return dados
    conc = dados.get("concentration", "").strip()
    if conc in VALID:
        return dados
    dados["concentration"] = "Concentração não informada"
    return dados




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
    if fonte.get("year"):           contexto_marca += f"\nAno: {fonte['year']}"
    if fonte.get("accords"):        contexto_marca += f"\nAcordes principais: {', '.join(fonte['accords'])}"
    if fonte.get("classification"): contexto_marca += f"\nClassificação: {fonte['classification']}"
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

    # Enriquece dados com campos do Algolia
    if algolia:
        dados["_rating"]             = algolia.get("rating")
        dados["_rating_rounded"]     = algolia.get("rating_rounded")
        dados["_num_reviews"]        = algolia.get("num_reviews") or {}
        dados["_magnitude"]          = algolia.get("magnitude")
        dados["_recent_magnitude"]   = algolia.get("recent_magnitude")
        dados["_compound_magnitude"] = algolia.get("compound_magnitude")
        dados["_collection"]         = algolia.get("collection")
        dados["_godina"]             = algolia.get("godina")
        dados["_spol"]               = algolia.get("spol")
        dados["_brand_algolia"]      = algolia.get("brand")
    dados["_perfumers"] = (perfume_oficial or {}).get("perfumers", [])
    dados["_image"]  = image_url
    dados["_origem"] = st.session_state.get("origem_notas")
    if "cache_perfumes" not in st.session_state:
        st.session_state["cache_perfumes"] = {}
    st.session_state["cache_perfumes"][cache_key] = dados
    return dados


# ── UI ─────────────────────────────────────────────────────────────────────────

st.title("🧴 Assistente de Perfumes")
st.write("Busque por qualquer perfume para ver sua pirâmide olfativa real.")

if "query_confirmada" not in st.session_state:
    st.session_state["query_confirmada"] = None

query_confirmada = st.session_state.get("query_confirmada")

# ── Search bar com X ao lado ──────────────────────────────────────────────────
col_busca, col_x = st.columns([20, 1])
with col_busca:
    texto = st_keyup(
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

# Se o usuário apagou o texto manualmente, também limpa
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

def render_estrelas(rating_rounded):
    """Gera HTML de estrelas a partir do rating arredondado (0–5, meio passo)."""
    if rating_rounded is None:
        return ""
    full  = int(rating_rounded)
    half  = 1 if (rating_rounded - full) >= 0.5 else 0
    empty = 5 - full - half
    return "★" * full + ("½" if half else "") + "☆" * empty


def render_barra(valor, max_val=2000, label=""):
    """Barra de progresso HTML normalizada."""
    if valor is None:
        return ""
    pct = min(int((valor / max_val) * 100), 100)
    return f"""
<div style="margin-bottom:4px">
  <div style="font-size:0.65rem;color:#777;text-transform:uppercase;letter-spacing:0.06em;margin-bottom:2px">{label}</div>
  <div style="background:#2a2a3e;border-radius:4px;height:6px;width:100%">
    <div style="background:#4a6cf7;height:6px;border-radius:4px;width:{pct}%"></div>
  </div>
  <div style="font-size:0.62rem;color:#666;margin-top:1px">{pct}%</div>
</div>"""


def render_tendencia(magnitude, recent_magnitude, compound_magnitude):
    """Indicador de tendência baseado em magnitude vs recent_magnitude."""
    if magnitude is None or recent_magnitude is None:
        return ""
    ratio = recent_magnitude / magnitude if magnitude else 0
    if compound_magnitude and compound_magnitude > 0.05:
        return "🔥 Em alta"
    elif ratio >= 1.1:
        return "📈 Crescendo"
    else:
        return "➖ Estável"


if query:
    with st.spinner("Buscando dados reais no Fragrantica..."):
        try:
            dados = buscar_perfume(query)
            img_url = st.session_state.get("perfume_image")
            img_tag = f'<img src="{img_url}" style="width:180px;border-radius:6px;object-fit:contain">' if img_url else '<div style="width:180px;color:#666;font-size:0.8rem">Imagem não encontrada</div>'

            # ── Tags de ocasião/estação
            tags_html = "".join([
                f'<span class="occ-tag">{t}</span>'
                for t in dados.get("occasions", []) + dados.get("seasons", [])
            ])

            # ── Pirâmide de notas
            notas = dados["notes"]
            top_notes   = "<br>".join(notas.get("top",   []))
            heart_notes = "<br>".join(notas.get("heart", []))
            base_notes  = "<br>".join(notas.get("base",  []))
            origem = st.session_state.get("origem_notas", "")

            # ── Metadados do Algolia
            rating           = dados.get("_rating")
            rating_rounded   = dados.get("_rating_rounded")
            num_reviews      = dados.get("_num_reviews") or {}
            magnitude        = dados.get("_magnitude")
            recent_magnitude = dados.get("_recent_magnitude")
            compound_mag     = dados.get("_compound_magnitude")
            collection       = dados.get("_collection")
            godina           = dados.get("_godina")
            spol             = dados.get("_spol")
            perfumers        = dados.get("_perfumers") or []
            brand_final      = dados.get("_brand_algolia") or dados.get("brand", "")

            # ── Estrelas
            estrelas_html = ""
            if rating_rounded is not None:
                estrelas = render_estrelas(rating_rounded)
                total_reviews = sum(num_reviews.values()) if isinstance(num_reviews, dict) else 0
                estrelas_html = f"""
<div style="margin:4px 0 6px">
  <span style="color:#f5c518;font-size:0.95rem;letter-spacing:1px">{estrelas}</span>
  <span style="color:#aaa;font-size:0.75rem;margin-left:6px">{rating:.1f if rating else ""} / 5</span>
  <span style="color:#666;font-size:0.68rem;margin-left:6px">({total_reviews:,} avaliações globais)</span>
</div>"""

            # ── Barras de popularidade
            barras_html = ""
            if magnitude is not None:
                barras_html += render_barra(magnitude, max_val=2000, label="Popularidade")
            if recent_magnitude is not None:
                barras_html += render_barra(recent_magnitude, max_val=2000, label="Popularidade recente")

            # ── Tendência
            tendencia = render_tendencia(magnitude, recent_magnitude, compound_mag)
            tendencia_html = f'<div style="font-size:0.78rem;margin:4px 0">{tendencia}</div>' if tendencia else ""

            # ── Metadados textuais
            meta_items = []
            if spol:             meta_items.append(f'<span class="meta-item">👤 {spol}</span>')
            if godina:           meta_items.append(f'<span class="meta-item">📅 {godina}</span>')
            if collection:       meta_items.append(f'<span class="meta-item">🗂 {collection}</span>')
            if perfumers:
                label_p = "Perfumistas" if len(perfumers) > 1 else "Perfumista"
                meta_items.append(f'<span class="meta-item">🧪 {label_p}: {", ".join(perfumers)}</span>')
            meta_html = "<br>".join(meta_items) if meta_items else ""

            card_html = f"""
<div style="display:flex;gap:16px;align-items:flex-start;margin-top:0.5rem">
  <div style="flex-shrink:0">{img_tag}</div>
  <div style="flex:1;min-width:0">
    <div class="perfume-name">{dados["name"]}</div>
    <div class="perfume-brand">{brand_final}</div>
    <span class="profile-badge">{dados["profile"]}</span>
    {estrelas_html}
    {barras_html}
    {tendencia_html}
    <div style="margin:4px 0 6px;font-size:0.7rem;color:#666">{meta_html}</div>
    <div style="font-size:0.68rem;color:#555;margin-bottom:6px">Fonte das notas: {origem}</div>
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
