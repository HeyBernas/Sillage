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
.notes-single {
    margin-top: 0.4rem;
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

/* ── Responsivo mobile ── */
@media (max-width: 640px) {
    .stMainBlockContainer { padding: 1rem 0.25rem !important; }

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


    conc = dados.get("concentration", "").strip()
    if conc in VALID:
        return dados
    dados["concentration"] = "Concentração não informada"
    return dados




def sao_opostos(termo1: str, termo2: str) -> bool:
    """Detecta pares semanticamente contraditórios que não devem ser combinados."""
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
    """Monta uma classificação enriquecida combinando classification + acordes.
    Caso 1: classification com 2+ termos → usa até 2 termos + 1 acorde dominante
            que ainda não esteja representado (ex: Club de Nuit "Oriental Amadeirado"
            + Cítrico → "Oriental Amadeirado Cítrico"). Máx. 3 termos no total.
    Caso 2: classification com 1 termo → acrescenta 1 acorde dominante diferente
            e não-contraditório (máx. 2 termos no total).
    Caso 3: sem classification → usa os 3 primeiros acordes.
    """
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


def eh_gourmand_por_notas(notas: dict) -> bool:
    """Verifica se as notas reais contêm ingredientes gourmand de verdade
    (comida/doce comestível como chocolate, caramelo, café), diferente de
    baunilha sozinha, que não define Gourmand por si só.
    """
    ingredientes_gourmand = [
        "chocolate", "caramelo", "caramel", "café", "coffee", "toffee", "mel", "honey",
        "praliné", "praline", "biscoito", "cookie", "cacau", "cocoa",
        "creme brulee", "crème brûlée", "rum", "amaretto", "toffee", "nutella",
    ]
    todas_notas = " ".join(
        notas.get("top", []) + notas.get("heart", []) + notas.get("base", []) + notas.get("unified", [])
    ).lower()
    return any(ing in todas_notas for ing in ingredientes_gourmand)


def ajustar_gourmand(profile: str, notas: dict) -> str:
    """Corrige 'Doce' para 'Gourmand' no profile quando as notas reais
    confirmam ingredientes gourmand genuínos (não apenas baunilha).
    """
    if "doce" in profile.lower() and "gourmand" not in profile.lower():
        if eh_gourmand_por_notas(notas):
            return re.sub(r"[Dd]oce", "Gourmand", profile)
    return profile


def formatar_profile(profile: str) -> str:
    """Deixa só a primeira letra maiúscula, resto minúsculo.
    Ex: 'Amadeirado Especiado Quente' → 'Amadeirado especiado quente'
    """
    if not profile:
        return profile
    profile = profile.lower()
    return profile[0].upper() + profile[1:]


def tem_aquatico_na_fonte(classification: str | None, accords: list) -> bool:
    """Verifica se 'aquático' aparece no classification bruto (PT ou EN,
    ex: 'Woody Aquatic') ou nos acordes já traduzidos do scraper."""
    if classification and "aquat" in classification.lower():
        return True
    if any("aquát" in a.lower() or "aquat" in a.lower() for a in accords):
        return True
    return False


def garantir_aquatico(profile: str, tem_aquatico: bool) -> str:
    """Se aquático aparece na fonte real (classification ou acordes) mas
    não está representado no profile final da IA, adiciona ele
    obrigatoriamente, respeitando o limite de 3 termos no total.
    """
    if not tem_aquatico:
        return profile
    if "aquát" in profile.lower():
        return profile  # já está presente, nada a fazer
    termos = profile.split()
    if len(termos) >= 3:
        termos = termos[:2]  # corta pra caber o Aquático dentro do limite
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

    # ── 1. Algolia: slug + id + imagem ────────────────────────────────────────
    # Se veio um ID exato (usuário clicou numa sugestão específica), busca por ele.
    # Evita re-buscar por texto e cair num hit diferente (ex: masculino vs feminino
    # com nome idêntico, onde o score de texto pode empatar ou inverter).
    if pid:
        algolia = buscar_perfume_por_id(pid)
        if not algolia:
            algolia = buscar_perfume_algolia(nome)
    else:
        algolia = buscar_perfume_algolia(nome)
    frag_url   = algolia["url"]       if algolia else None
    image_url  = algolia["thumbnail"] if algolia else None
    print(f"[DEBUG] Algolia → url={frag_url} | img={image_url} | pid_usado={pid}")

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
    if fonte.get("year"):           contexto_marca += f"\nAno: {fonte['year']}"
    if fonte.get("accords"):
        contexto_marca += f"\nAcordes principais (ordem de peso nas barrinhas do Fragrantica): {', '.join(fonte['accords'])}"
    classification_enriquecida = montar_classification(
        fonte.get("classification"), fonte.get("accords", [])
    )
    if classification_enriquecida:
        contexto_marca += f"\nResumo oficial do Fragrantica (frase descritiva do perfume): {classification_enriquecida}"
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
- Perfil olfativo: você recebeu duas fontes possíveis — os "Acordes principais" (peso das barrinhas) e o "Resumo oficial" (frase descritiva do site). Elas às vezes divergem porque medem coisas diferentes.
  • Se o Resumo oficial contiver uma família olfativa clara e reconhecível (ex: "Woody Aquatic", "Amadeirado Aquático", "Oriental Spicy"), priorize-o como base do profile — ele é a classificação oficial resumida pelo próprio Fragrantica.
  • Se o Resumo oficial estiver ausente, vazio, ou for genérico demais (ex: apenas cita a marca, sem indicar família olfativa), monte o profile combinando os Acordes principais mais dominantes.
  • Em ambos os casos, escreva o profile em português, de forma natural (ex: "Amadeirado Aquático", não apenas liste acordes em sequência).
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
    
    # ── Ajustes de profile pós-IA ──────────────────────────────────────────
    dados["profile"] = ajustar_gourmand(dados["profile"], dados.get("notes", {}))

    # Garante que 'Aquático' apareça sempre que estiver presente na fonte
    # (classification ou acordes reais), independente do que a IA priorizou.
    aquatico_presente = tem_aquatico_na_fonte(
        fonte.get("classification"), fonte.get("accords", [])
    )
    dados["profile"] = garantir_aquatico(dados["profile"], aquatico_presente)

    # Hardcodes: perfumes com identidade tão marcante que merecem override
    if "erba pura" in dados["name"].lower():
        dados["profile"] = "Oriental Frutado"

    if "secretions magnifiques" in dados["name"].lower():
        dados["profile"] = "Por que diabos você pesquisaria esse perfume seu louco do caralho"
        dados["notes"] = {
            "top":   ["Bom senso"],
            "heart": ["Ainda dá tempo de fechar essa aba"],
            "base":  ["Arrependimento eterno"],
            "unified": [],
        }

    # Formata capitalização: só a primeira palavra com maiúscula
    dados["profile"] = formatar_profile(dados["profile"])

    if algolia:
        dados["_rating"]         = algolia.get("rating")
        dados["_rating_rounded"] = algolia.get("rating_rounded")
        dados["_num_reviews"]    = algolia.get("num_reviews") or {}
        dados["_godina"]         = algolia.get("godina")
        dados["_spol"]           = algolia.get("spol") or ""
    dados["_perfumers"] = (perfume_oficial or {}).get("perfumers", [])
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
            st.session_state["query_confirmada_id"] = None
            st.rerun()

# Apagar o campo limpa a busca
if query_confirmada and not texto.strip():
    st.session_state["query_confirmada"] = None
    st.session_state["query_confirmada_id"] = None
    st.rerun()

query = None

if query_confirmada:
    query = query_confirmada
elif texto and len(texto.strip()) >= 2:
    sugestoes = autocomplete_algolia(texto)
    for s in sugestoes:
        nome  = s.get("naslov", "")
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
                st.rerun()

if query:
    with st.spinner("Buscando dados reais no Fragrantica..."):
        try:
            pid_selecionado = st.session_state.get("query_confirmada_id")
            dados = buscar_perfume(query, pid=pid_selecionado)
            img_url = st.session_state.get("perfume_image")
            img_tag = f'<img src="{img_url}" style="width:180px;border-radius:6px;object-fit:contain">' if img_url else ""

            tags_html = "".join([
                f'<span class="occ-tag">{t}</span>'
                for t in dados.get("occasions", []) + dados.get("seasons", [])
            ])

            notas = dados["notes"]
            unified_list = notas.get("unified", [])
            top_notes   = "<br>".join(notas.get("top",   []))
            heart_notes = "<br>".join(notas.get("heart", []))
            base_notes  = "<br>".join(notas.get("base",  []))
            origem = st.session_state.get("origem_notas", "")

            # Estrelas
            _rating         = dados.get("_rating")
            _rating_rounded = dados.get("_rating_rounded")
            _num_reviews    = dados.get("_num_reviews") or {}
            if _rating_rounded is not None:
                _full  = int(_rating_rounded)
                _half  = 1 if (_rating_rounded - _full) >= 0.5 else 0
                _empty = 5 - _full - _half
                _estrelas  = "★" * _full + ("½" if _half else "") + "☆" * _empty
                _total     = sum(_num_reviews.values()) if isinstance(_num_reviews, dict) else 0
                _total_str = f"{_total:,}".replace(",", ".") if _total else ""
                _avs       = f"({_total_str} avaliações)" if _total_str else ""
                estrelas_html = (
                    f'<div style="margin:3px 0 6px">'
                    f'<span style="color:#f0c040;font-size:0.9rem;letter-spacing:1px">{_estrelas}</span>'
                    f'<span style="color:#888;font-size:0.75rem;margin-left:6px">{_rating:.1f}/5</span>'
                    f'<span style="color:#555;font-size:0.65rem;margin-left:4px">{_avs}</span>'
                    f'</div>'
                )
            else:
                estrelas_html = ""

            # Metadados: ano, gênero, perfumista
            _godina    = dados.get("_godina")
            _spol      = dados.get("_spol") or ""
            _perfumers = dados.get("_perfumers") or []

            meta_parts = []
            if _spol:     meta_parts.append(_spol)
            if _godina:   meta_parts.append(f"Lançamento: {_godina}")
            if _perfumers:
                label_p = "Perfumistas" if len(_perfumers) > 1 else "Perfumista"
                meta_parts.append(f"{label_p}: {', '.join(_perfumers)}")
            meta_html = (
                "<div style='font-size:0.78rem;color:#F2FOEF;margin:4px 0 2px'>"
                + "  ·  ".join(meta_parts)
                + "</div>"
            ) if meta_parts else ""

            card_top = f"""
<div class="perfume-card-inner" style="display:flex;gap:16px;align-items:flex-start;margin-top:0.5rem">
  <div style="flex-shrink:0">{img_tag}</div>
  <div style="flex:1;min-width:0">
    <div class="perfume-name">{dados["name"]}</div>
    <div class="perfume-brand">{dados["brand"]}</div>
    <span class="profile-badge">{dados["profile"]}</span>
"""
            # Notas: lista única quando não há divisão topo/coração/fundo
            # (perfumes com poucas notas catalogadas no Fragrantica), senão
            # as 3 colunas normais.
            if unified_list and not (notas.get("top") or notas.get("heart") or notas.get("base")):
                unified_html = "<br>".join(unified_list)
                notes_section = f"""
    <div class="notes-single">
      <div class="notes-inline-title">Notas</div>
      <div class="notes-inline-item">{unified_html}</div>
    </div>
"""
            else:
                notes_section = f"""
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
"""

            card_bottom = f"""
    {meta_html}
    <div style="margin-bottom:6px">{tags_html}</div>
    {notes_section}
  </div>
</div>
"""
            card_html = card_top + estrelas_html + card_bottom
            st.markdown(card_html, unsafe_allow_html=True)
        except Exception as e:
            st.error(f"Erro ao processar: {e}")
