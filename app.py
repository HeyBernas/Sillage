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
from PIL import Image


st.set_page_config(
    page_title="Sillage By Bernas",
    page_icon=Image.open("images/favicon.png"),

    layout="centered"
)

st.markdown("""
<style>
/* Layout geral */
.stMainBlockContainer { padding-top: 2rem !important; max-width: 860px !important; }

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

st.title("✦ Sillage By Bernas")
st.write("Busque por qualquer perfume para ver sua pirâmide olfativa real.")

if "query_confirmada" not in st.session_state:
    st.session_state["query_confirmada"] = None

query_confirmada = st.session_state.get("query_confirmada")

# ── Autocomplete HTML/JS ──────────────────────────────────────────────────────
ALGOLIA_URL  = "https://fgvi612dfz-dsn.algolia.net/1/indexes/*/queries"
ALGOLIA_KEY  = "ZDMzNDY4ZTZjODA5ZDU2MzkyZjJhYjEzMDk3ZjlhOWUzZDgxOGVhZTc2ZjIxMTRiODNhY2IzOWQ5N2I4MDgyYXZhbGlkVW50aWw9MTc4MzQwNDQ0MA=="
ALGOLIA_APP  = "FGVI612DFZ"

selected = st.query_params.get("selected", "")
if selected and selected != query_confirmada:
    st.session_state["query_confirmada"] = selected
    st.query_params.clear()
    st.rerun()

clear = st.query_params.get("clear", "")
if clear == "1":
    st.session_state["query_confirmada"] = None
    st.query_params.clear()
    st.rerun()

components.html(f"""
<!DOCTYPE html>
<html>
<head>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, sans-serif; }}
  body {{ background: transparent; }}
  .wrapper {{ position: relative; width: 100%; }}
  .search-row {{ display: flex; align-items: center; gap: 6px; }}
  input {{
    width: 100%;
    padding: 8px 36px 8px 12px;
    background: #1a1a1a;
    border: 1px solid #333;
    border-radius: 6px;
    color: #e0e0e0;
    font-size: 14px;
    outline: none;
  }}
  input:focus {{ border-color: #666; }}
  .clear-btn {{
    position: absolute;
    right: 10px;
    top: 50%;
    transform: translateY(-50%);
    background: none;
    border: none;
    color: #555;
    cursor: pointer;
    font-size: 14px;
    padding: 0;
    display: {"flex" if query_confirmada else "none"};
    align-items: center;
  }}
  .clear-btn:hover {{ color: #aaa; }}
  .suggestions {{
    position: absolute;
    top: calc(100% + 4px);
    left: 0;
    right: 0;
    background: #111;
    border: 1px solid #2a2a2a;
    border-radius: 6px;
    overflow: hidden;
    z-index: 999;
    display: none;
  }}
  .suggestion-item {{
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 12px;
    cursor: pointer;
    border-bottom: 1px solid #1a1a1a;
  }}
  .suggestion-item:last-child {{ border-bottom: none; }}
  .suggestion-item:hover {{ background: #1e1e1e; }}
  .suggestion-item img {{ width: 32px; height: 32px; object-fit: contain; border-radius: 3px; flex-shrink: 0; }}
  .suggestion-name {{ font-size: 13px; color: #ddd; }}
  .suggestion-brand {{ font-size: 11px; color: #666; margin-top: 1px; }}
</style>
</head>
<body>
<div class="wrapper">
  <div class="search-row">
    <input
      id="search"
      type="text"
      placeholder="Ex: Sauvage, Tobacco Vanille, Malbec..."
      value="{query_confirmada or ''}"
      {"readonly" if query_confirmada else ""}
    />
    <button class="clear-btn" id="clearBtn" onclick="clearSearch()">✕</button>
  </div>
  <div class="suggestions" id="suggestions"></div>
</div>

<script>
const ALGOLIA_URL = "{ALGOLIA_URL}";
const ALGOLIA_KEY = "{ALGOLIA_KEY}";
const ALGOLIA_APP = "{ALGOLIA_APP}";

const input = document.getElementById("search");
const sugBox = document.getElementById("suggestions");
const clearBtn = document.getElementById("clearBtn");
let debounceTimer;

input.addEventListener("input", () => {{
  clearTimeout(debounceTimer);
  const q = input.value.trim();
  if (q.length < 2) {{ sugBox.style.display = "none"; return; }}
  debounceTimer = setTimeout(() => fetchSuggestions(q), 200);
}});

async function fetchSuggestions(q) {{
  try {{
    const res = await fetch(ALGOLIA_URL + "?x-algolia-agent=Algolia+for+JavaScript+(4.14.2)&x-algolia-api-key=" + ALGOLIA_KEY + "&x-algolia-application-id=" + ALGOLIA_APP, {{
      method: "POST",
      headers: {{ "Content-Type": "application/json" }},
      body: JSON.stringify({{
        requests: [{{
          indexName: "fragrantica_perfumes",
          query: q,
          params: "hitsPerPage=7&attributesToRetrieve=id,naslov,dizajner,thumbnail"
        }}]
      }})
    }});
    const data = await res.json();
    const hits = data.results[0].hits;
    renderSuggestions(hits);
  }} catch(e) {{ console.error(e); }}
}}

function renderSuggestions(hits) {{
  if (!hits.length) {{ sugBox.style.display = "none"; return; }}
  sugBox.innerHTML = hits.map(h => `
    <div class="suggestion-item" onclick="selectItem('${{h.naslov}}')">
      <img src="${{h.thumbnail || ''}}" onerror="this.style.display='none'" />
      <div>
        <div class="suggestion-name">${{h.naslov}}</div>
        <div class="suggestion-brand">${{h.dizajner || ''}}</div>
      </div>
    </div>
  `).join("");
  sugBox.style.display = "block";
}}

function selectItem(nome) {{
  sugBox.style.display = "none";
  input.value = nome;
  window.parent.location.href = window.parent.location.pathname + "?selected=" + encodeURIComponent(nome);
}}

function clearSearch() {{
  window.parent.location.href = window.parent.location.pathname + "?clear=1";
}}

document.addEventListener("click", (e) => {{
  if (!e.target.closest(".wrapper")) sugBox.style.display = "none";
}});
</script>
</body>
</html>
""", height=60, scrolling=False)

query = None
if query_confirmada:
    query = query_confirmada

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
