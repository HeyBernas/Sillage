import random
import time
from datetime import datetime, timezone
import requests
from bs4 import BeautifulSoup
import re
import streamlit as st

HEADERS_FRAG = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Referer": "https://www.google.com.br/",
    "Cache-Control": "max-age=0",
}

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:127.0) Gecko/20100101 Firefox/127.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15",
]

ALGOLIA_URL = "https://fgvi612dfz-dsn.algolia.net/1/indexes/*/queries"
ALGOLIA_AGENT = "Algolia for JavaScript (4.26.0); Browser (lite); autocomplete-core (1.17.4); autocomplete-js (1.17.4)"
ALGOLIA_APP_ID = "FGVI612DFZ"

# O Fragrantica gera uma chave de busca nova a cada visita (validade de ~20 dias) e a
# embute no HTML da página: `let toAbby = "..."; let validUntil = 1799964434;`.
# Buscamos essa chave no site e guardamos por 6h. Se falhar, usa ALGOLIA_API_KEY dos secrets.
_CHAVE_ALGOLIA_RE = re.compile(r'let\s+toAbby\s*=\s*"([^"]+)"')
_VALIDADE_ALGOLIA_RE = re.compile(r"let\s+validUntil\s*=\s*(\d+)")
_MARGEM_VALIDADE_SEG = 6 * 3600   # só aceita chave que ainda vale por mais de 6h
_PAUSA_APOS_FALHA_SEG = 10 * 60   # depois de uma falha, não insiste no site por 10 min
_busca_chave_pausada_ate = 0.0


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _buscar_chave_algolia_no_site() -> str:
    # Se levantar exceção, o st.cache_data NÃO guarda o resultado (falhas não ficam em cache).
    resp = requests.get(FRAGRANTICA_DOMAIN + "/", headers=HEADERS_FRAG, timeout=10)
    resp.raise_for_status()
    achou_chave = _CHAVE_ALGOLIA_RE.search(resp.text)
    if not achou_chave:
        raise ValueError("chave não encontrada no HTML")
    achou_validade = _VALIDADE_ALGOLIA_RE.search(resp.text)
    if achou_validade and int(achou_validade.group(1)) < time.time() + _MARGEM_VALIDADE_SEG:
        raise ValueError("a chave encontrada já venceu ou está pra vencer")
    validade = (
        datetime.fromtimestamp(int(achou_validade.group(1)), timezone.utc).strftime("%d/%m/%Y")
        if achou_validade else "?"
    )
    # Só roda quando o cache está vazio (no máximo ~4x por dia): confirma nos logs que a busca funcionou.
    print(f"[algolia] chave nova obtida do site (validade até {validade})", flush=True)
    return achou_chave.group(1)


def _chave_algolia() -> str:
    global _busca_chave_pausada_ate
    if time.time() >= _busca_chave_pausada_ate:
        try:
            return _buscar_chave_algolia_no_site()
        except Exception as e:
            _busca_chave_pausada_ate = time.time() + _PAUSA_APOS_FALHA_SEG
            print(f"[algolia] não consegui pegar a chave no site ({e}); usando a dos secrets", flush=True)
    try:
        return st.secrets.get("ALGOLIA_API_KEY", "")
    except Exception:
        return ""


def _algolia_params() -> dict:
    return {
        "x-algolia-agent": ALGOLIA_AGENT,
        "x-algolia-api-key": _chave_algolia(),
        "x-algolia-application-id": ALGOLIA_APP_ID,
    }

FRAGRANTICA_DOMAIN = "https://www.fragrantica.com.br"

ALGOLIA_HEADERS = {
    "Content-Type": "application/json",
    "Origin": "https://www.fragrantica.com",
    "Referer": "https://www.fragrantica.com/",
}

DICIONARIO_ACORDES = {
    "amber": "Âmbar", "woody": "Amadeirado",
    "warm spicy": "Especiado Quente", "fresh spicy": "Especiado Fresco",
    "soft spicy": "Especiado Suave", "citrus": "Cítrico", "aromatic": "Aromático",
    "powdery": "Atalcado", "vanilla": "Baunilha", "leather": "Couro",
    "balsamic": "Balsâmico", "sweet": "Doce", "smoky": "Defumado",
    "animalic": "Animálico", "patchouli": "Patchouli", "musky": "Almiscarado",
    "floral": "Floral", "aquatic": "Aquático", "green": "Verde", "fruity": "Frutado",
    "earthy": "Terroso", "gourmand": "Gourmand", "caramel": "Caramelo",
    "lavender": "Lavanda", "rose": "Rosa", "white floral": "Floral Branco",
    "iris": "Íris", "ozonic": "Ozônico", "marine": "Marinho", "herbal": "Herbal",
    "mossy": "Musgoso", "resinous": "Resinoso", "spicy": "Especiado",
    "conifer": "Conífera", "salty": "Salgado", "tropical": "Tropical",
    "honey": "Mel", "tobacco": "Tabaco", "coffee": "Café", "chocolate": "Chocolate",
    "âmbar": "Âmbar", "amadeirado": "Amadeirado",
    "especiado quente": "Especiado Quente", "especiado fresco": "Especiado Fresco",
    "cítrico": "Cítrico", "aromático": "Aromático", "atalcado": "Atalcado",
    "gourmand": "Gourmand", "caramelo": "Caramelo", "lavanda": "Lavanda",
    "aquático": "Aquático", "marinho": "Marinho", "frutal": "Frutal",
    "floral": "Floral", "verde": "Verde", "doce": "Doce",
}

ACORDES_GENERICOS = {
    "aquático", "abaunilhado", "aquatic", "marinho", "marine", "ozônico", "ozonic",
    "salgado", "salty", "atalcado", "powdery", "amadeirado", "woody",
    "aromático", "aromatic", "floral", "especiado", "spicy",
    "especiado quente", "warm spicy", "especiado fresco", "fresh spicy",
    "especiado suave", "soft spicy", "ambarado",
    "doce", "sweet", "verde", "green", "frutal", "frutado", "fruity",
    "terroso", "earthy", "gourmand", "musgoso", "mossy", "resinoso",
    "resinous", "conífera", "conifer", "tropical", "almiscarado", "musky",
    "animálico", "animalic", "fumado/defumado", "smoky", "balsâmico",
    "balsamic", "floral branco", "white floral", "herbal",
}

VARIANTES = [
    "for her", "for women", "pour femme", "for him", "pour homme",
    "intense", "noir", "blue", "bleu", "gold", "sport", "aqua",
    "extrait", "absolu", "privee", "privée", "exclusive", "collector",
    "deep", "night", "summer", "winter", "platinum", "sky",
    "edition", "reef", "geographic", "pristine", "seas", "dive",
    "caribbean", "ice",
]


def filtrar_acordes_das_notas(notes: dict) -> dict:
    resultado = {}
    for categoria, lista in notes.items():
        resultado[categoria] = [
            n for n in lista if n.lower().strip() not in ACORDES_GENERICOS
        ]
    return resultado


def autocomplete_algolia(query: str) -> list[dict]:
    if not query or len(query.strip()) < 2:
        return []
    palavras = query.strip().split()
    query_sem_marca = " ".join(palavras[1:]) if len(palavras) > 1 else query
    payload = {
        "requests": [
            {
                "indexName": "fragrantica_perfumes",
                "query": query,
                "params": "hitsPerPage=50&attributesToRetrieve=id,slug,thumbnail,naslov,dizajner",
            },
            {
                "indexName": "fragrantica_perfumes",
                "query": query_sem_marca,
                "params": "hitsPerPage=50&attributesToRetrieve=id,slug,thumbnail,naslov,dizajner",
            },
        ]
    }
    try:
        resp = requests.post(ALGOLIA_URL, params=_algolia_params(), json=payload, headers=ALGOLIA_HEADERS, timeout=5)
        resp.raise_for_status()
        resultados = resp.json()["results"]
        vistos = set()
        hits = []
        for res in resultados:
            for h in res.get("hits", []):
                oid = h.get("objectID")
                if oid not in vistos:
                    vistos.add(oid)
                    hits.append(h)
        query_lower = query.strip().lower()
        palavras_query = query_lower.split()

        def score_sugestao(h):
            naslov   = h.get("naslov", "").lower()
            dizajner = h.get("dizajner", "").lower()
            texto_completo = f"{naslov} {dizajner}"
            hl = h.get("_highlightResult", {})
            naslov_ml = hl.get("naslov", {}).get("matchLevel", "none")
            score = 0
            if naslov_ml == "full": score = 100
            elif naslov_ml == "partial": score = 50
            else: score = 10
            palavras_match = sum(1 for p in palavras_query if p in texto_completo)
            if len(palavras_query) >= 2 and palavras_match == len(palavras_query):
                score += 30
            if len(palavras_query) >= 2:
                marca_pedida = palavras_query[0]
                if marca_pedida in dizajner:
                    score += 50
            tem_variante = any(v in naslov and v not in query_lower for v in VARIANTES)
            if tem_variante:
                score -= 40
            return -score

        hits.sort(key=score_sugestao)
        sugestoes = []
        for h in hits[:8]:
            naslov   = h.get("naslov", "")
            dizajner = h.get("dizajner", "")
            pid      = str(h.get("id") or h.get("objectID", ""))
            slug     = h.get("slug", "")
            thumb    = h.get("thumbnail", "")
            label    = f"{naslov} — {dizajner}" if dizajner else naslov
            sugestoes.append({"label": label, "naslov": naslov, "dizajner": dizajner,
                               "slug": slug, "thumbnail": thumb, "id": pid})
        return sugestoes
    except Exception as e:
        return []


def buscar_perfume_por_id(pid: str) -> dict | None:
    payload = {
        "requests": [{
            "indexName": "fragrantica_perfumes",
            "query": "",
            "params": f"hitsPerPage=1&filters=objectID:{pid}&attributesToRetrieve=id,slug,thumbnail,naslov,dizajner,spol,godina,rating,rating_rounded,num_reviews",
        }]
    }
    try:
        resp = requests.post(ALGOLIA_URL, params=_algolia_params(), json=payload, headers=ALGOLIA_HEADERS, timeout=8)
        resp.raise_for_status()
        hits = resp.json()["results"][0]["hits"]
        if not hits:
            return None
        return _hit_to_dict(hits[0])
    except Exception as e:
        return None


def _hit_to_dict(hit: dict) -> dict:
    pid    = str(hit.get("id") or hit.get("objectID", ""))
    slug   = hit.get("slug", "")
    thumb  = hit.get("thumbnail", "")
    titulo = hit.get("naslov", "")
    image_url = f"https://fimgs.net/mdimg/perfume-thumbs/375x500.{pid}.jpg" if pid else thumb
    url = f"{FRAGRANTICA_DOMAIN}/perfume/{slug}-{pid}.html" if slug and pid else None
    rating         = hit.get("rating")
    rating_rounded = hit.get("rating_rounded")
    num_reviews    = hit.get("num_reviews") or {}
    godina         = hit.get("godina")
    GENERO_MAP     = {"male": "Masculino", "female": "Feminino", "unisex": "Compartilhável"}
    spol           = GENERO_MAP.get(str(hit.get("spol", "")).lower(), "")
    return {
        "id": pid, "slug": slug, "thumbnail": image_url, "nome": titulo,
        "brand": hit.get("dizajner"),
        "url": url, "rating": rating, "rating_rounded": rating_rounded,
        "num_reviews": num_reviews, "godina": godina, "spol": spol,
    }


def buscar_perfume_algolia(nome: str) -> dict | None:
    palavras = nome.strip().split()
    query_nome = " ".join(palavras[1:]) if len(palavras) > 1 else nome
    payload = {
        "requests": [
            {
                "indexName": "fragrantica_perfumes",
                "query": nome,
                "params": "hitsPerPage=10&attributesToRetrieve=id,slug,thumbnail,naslov,dizajner,spol,godina,rating,rating_rounded,num_reviews",
            },
            {
                "indexName": "fragrantica_perfumes",
                "query": query_nome,
                "params": "hitsPerPage=10&attributesToRetrieve=id,slug,thumbnail,naslov,dizajner,spol,godina,rating,rating_rounded,num_reviews",
            },
        ]
    }
    try:
        resp = requests.post(ALGOLIA_URL, params=_algolia_params(), json=payload, headers=ALGOLIA_HEADERS, timeout=8)
        resp.raise_for_status()
        resultados = resp.json()["results"]
        vistos = set()
        hits = []
        for res in resultados:
            for h in res.get("hits", []):
                oid = h.get("objectID")
                if oid not in vistos:
                    vistos.add(oid)
                    hits.append(h)
        if not hits:
            return None
        nome_lower = nome.lower()
        hits_validos = [
            h for h in hits
            if h.get("_highlightResult", {}).get("naslov", {}).get("matchLevel", "none") != "none"
            or h.get("_highlightResult", {}).get("dizajner", {}).get("matchLevel", "none") != "none"
        ]
        if not hits_validos:
            return None

        def score_hit(h):
            hl = h.get("_highlightResult", {})
            naslov_ml   = hl.get("naslov", {}).get("matchLevel", "none")
            naslov_full = hl.get("naslov", {}).get("fullyHighlighted", False)
            naslov = h.get("naslov", "").lower()
            tem_variante = any(v in naslov and v not in nome_lower for v in VARIANTES)
            score = 0
            if naslov_ml == "full" and naslov_full: score = 100
            elif naslov_ml == "full":               score = 80
            elif naslov_ml == "partial":            score = 50
            else:                                   score = 10
            palavras_busca = nome.strip().split()
            if len(palavras_busca) >= 2 and not tem_variante:
                score += 15
            if tem_variante: score -= 60
            return -score

        hits_validos.sort(key=score_hit)
        return _hit_to_dict(hits_validos[0])
    except Exception as e:
        return None


class FragranticaScraper:
    def __init__(self):
        self.headers = HEADERS_FRAG.copy()

    def get_perfume_data(self, url: str) -> dict | None:
        try:
            self.headers["User-Agent"] = random.choice(USER_AGENTS)
            response = requests.get(url, headers=self.headers, timeout=15)
            if response.status_code != 200:
                return None

            soup = BeautifulSoup(response.text, "html.parser")

            brand = None
            for p_tag in soup.find_all("p"):
                txt = p_tag.get_text()
                if "é um perfume" in txt or "is a fragrance" in txt or "is a perfume" in txt:
                    bold_tags = p_tag.find_all("b")
                    if len(bold_tags) >= 2:
                        brand = bold_tags[1].get_text().strip()
                    break
            if not brand:
                brand_tag = soup.find("span", {"itemprop": "name"})
                brand = brand_tag.get_text().strip() if brand_tag else None

            h1 = soup.find("h1")
            full_title = h1.get_text().strip() if h1 else ""
            name = full_title
            if brand:
                name = name.replace(brand, "").strip()
            name = re.sub(r"\s+(Masculino|Feminino|Unissex|for\s+men|for\s+women|Shared)\s*", "", name, flags=re.I).strip()

            CONCENTRACOES = [
                "Extrait de Parfum", "Eau de Parfum", "Eau de Toilette",
                "Eau de Cologne", "Eau Fraîche", "Parfum", "Deo Parfum",
                "Desodorante Colônia", "Colônia",
            ]
            concentration = None
            title_tag = soup.find("title")
            title_text = title_tag.get_text() if title_tag else ""
            for conc in CONCENTRACOES:
                if conc.lower() in title_text.lower():
                    concentration = conc
                    break
            if not concentration:
                slug_part = url.split("/")[-1].replace("-", " ").replace(".html", "")
                for conc in CONCENTRACOES:
                    if conc.lower() in slug_part.lower():
                        concentration = conc
                        break

            img_tag = soup.find("img", {"itemprop": "image"})
            image_url = img_tag["src"] if img_tag else None

            desc = ""
            desc_div = soup.find("div", id="perfume-description-content")
            if desc_div:
                desc_p = desc_div.find("p")
                if desc_p:
                    desc = desc_p.get_text().strip()
            if not desc:
                og_desc = soup.find("meta", property="og:description")
                if og_desc:
                    desc = og_desc.get("content", "")

            notes = {"top": [], "heart": [], "base": []}
            if desc:
                topo_m  = re.search(r"(?:As? notas? de topo (?:são|é):|Top notes? (?:are|is):)\s*(.*?)\.(?:\s*A(?:s)? notas? de (?:coração|meio)|$)", desc, re.I)
                heart_m = re.search(r"(?:As? notas? de coração (?:são|é):|As? notas? de meio (?:são|é):|Middle notes? (?:are|is):)\s*(.*?)\.(?:\s*A(?:s)? notas? de fundo|$)", desc, re.I)
                base_m  = re.search(r"(?:As? notas? de fundo (?:são|é):|Base notes? (?:are|is):)\s*(.*?)\.", desc, re.I)
                if topo_m:  notes["top"]   = [n.strip() for n in re.split(r",| e | and ", topo_m.group(1))  if n.strip()]
                if heart_m: notes["heart"] = [n.strip() for n in re.split(r",| e | and ", heart_m.group(1)) if n.strip()]
                if base_m:  notes["base"]  = [n.strip() for n in re.split(r",| e | and ", base_m.group(1))  if n.strip()]
                notes = filtrar_acordes_das_notas(notes)

            if not any(notes.values()):
                def extrair_notas_container(container):
                    resultado = []
                    for a in container.find_all("a", class_=re.compile("pyramid-note-link")):
                        span = a.find("span", class_=re.compile("pyramid-note-label"))
                        if span:
                            nome_nota = span.get_text().strip()
                            if nome_nota:
                                resultado.append(nome_nota)
                                continue
                        img = a.find("img")
                        if img and img.get("alt"):
                            resultado.append(img["alt"].strip())
                    return resultado

                containers = soup.find_all("div", class_=re.compile(r"pyramid-level-container"))
                if len(containers) >= 3:
                    notes["top"]   = extrair_notas_container(containers[0])
                    notes["heart"] = extrair_notas_container(containers[1])
                    notes["base"]  = extrair_notas_container(containers[2])
                elif len(containers) == 2:
                    notes["top"]  = extrair_notas_container(containers[0])
                    notes["base"] = extrair_notas_container(containers[1])
                elif len(containers) == 1:
                    notes["heart"] = extrair_notas_container(containers[0])
                notes = filtrar_acordes_das_notas(notes)

            year_m = re.search(r"(?:lançado em|launched in)\s*(\d{4})", response.text, re.I)
            year = year_m.group(1) if year_m else None

            classification = None
            if desc:
                m_desc = re.search(
                    r"é um perfume\s+([\w\s/áéíóúâêîôûãõàèìòùäëïöü]+)\s+(?:Masculino|Feminino|Unissex|Compartilhado|Compartilhável)",
                    desc, re.I
                )
                if not m_desc:
                    m_desc = re.search(
                        r"is a\s+([\w\s/áéíóúâêîôûãõàèìòùäëïöü]+)\s+(?:fragrance|perfume)(?:\s+for\s+(?:men|women))?",
                        desc, re.I
                    )
                if m_desc:
                    classification = m_desc.group(1).strip()
            if not classification:
                regex_pt  = r"é um perfume\s+([\w\s/áéíóúâêîôûãõàèìòùäëïöü]+)\s+(?:Masculino|Feminino|Unissex|Compartilhado|Compartilhável)"
                regex_en1 = r"is a\s+([\w\s/áéíóúâêîôûãõàèìòùäëïöü]+)\s+(?:fragrance|perfume)(?:\s+for\s+(?:men|women))?"
                regex_en2 = r"([\w\s/]+?)\s+fragrance"
                for p in soup.find_all("p"):
                    txt = p.get_text()
                    if "é um perfume" in txt or ("is a" in txt and "fragrance" in txt) or txt.strip().lower().endswith("fragrance"):
                        m = re.search(regex_pt, txt, re.I)
                        if not m: m = re.search(regex_en1, txt, re.I)
                        if not m: m = re.search(regex_en2, txt.strip(), re.I)
                        if m:
                            classification = m.group(1).strip()
                        break

            acordes_com_peso = []
            for span in soup.find_all("span", class_="truncate"):
                acc_text = span.get_text().strip()
                if not acc_text or len(acc_text) > 40:
                    continue
                bar_div = span.find_parent("div")
                if not bar_div:
                    continue
                w = re.search(r"width\s*:\s*([\d.]+)%", bar_div.get("style", ""))
                if not w:
                    continue
                traduzido = DICIONARIO_ACORDES.get(acc_text.lower(), acc_text.title())
                if traduzido not in [a[0] for a in acordes_com_peso]:
                    acordes_com_peso.append((traduzido, float(w.group(1))))

            acordes_com_peso.sort(key=lambda x: x[1], reverse=True)

            perfumers = []
            for a_tag in soup.find_all("a", href=re.compile(r"/noses/")):
                nome_p = a_tag.get_text().strip()
                if nome_p and nome_p not in perfumers and len(nome_p) > 2 and nome_p.lower() != "perfumers":
                    perfumers.append(nome_p)
            if not perfumers:
                padroes_perfumista = [
                    r"foi criado por\s+(.+?)\.",
                    r"esta fragrância é assinada por\s+(.+?)\.",
                    r"o perfumista que assina esta fragrância é\s+(.+?)\.",
                    r"os perfumistas que assinam esta fragrância são\s*:?\s*(.+?)\.",
                    r"the perfumer behind this fragrance is\s+(.+?)\.",
                    r"this fragrance was created by\s+(.+?)\.",
                    r"created by\s+(.+?)\.",
                ]
                for p_tag in soup.find_all("p"):
                    txt = p_tag.get_text()
                    encontrado = None
                    for padrao in padroes_perfumista:
                        m = re.search(padrao, txt, re.I)
                        if m:
                            encontrado = m.group(1)
                            break
                    if encontrado:
                        nomes = [n.strip() for n in re.split(r",| e | and ", encontrado) if n.strip()]
                        perfumers.extend(nomes)
                        break
                if not perfumers:
                    for a_tag in soup.find_all("a", href=re.compile(r"/noses/")):
                        nome_p = a_tag.get_text().strip()
                        if nome_p and nome_p not in perfumers and len(nome_p) > 2 and nome_p.lower() != "perfumers":
                            perfumers.append(nome_p)

            return {
                "notes":          notes,
                "year":           year,
                "accords":        [a[0] for a in acordes_com_peso[:8]],
                "classification": classification,
                "brand":          brand,
                "concentration":  concentration,
                "perfumers":      perfumers,
                "url":            url,
            }
        except Exception as e:
            return None
