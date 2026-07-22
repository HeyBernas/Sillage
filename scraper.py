import requests
from bs4 import BeautifulSoup
import re

HEADERS_FRAG = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Referer": "https://www.google.com.br/",
    "Cache-Control": "max-age=0",
}

ALGOLIA_URL = "https://fgvi612dfz-dsn.algolia.net/1/indexes/*/queries"
ALGOLIA_PARAMS = {
    "x-algolia-agent": "Algolia for JavaScript (4.26.0); Browser (lite); autocomplete-core (1.17.4); autocomplete-js (1.17.4)",
    "x-algolia-api-key": "YTZmNDI0NmZmY2IxZTc2NjlkNmYxZTJkYzMwMTBkY2FiODU1YzEwM2Q3YmRmMDc4NmNjZjg4Zjc3OTNhYzNkOXZhbGlkVW50aWw9MTc4NjM5ODcxNw==",
    "x-algolia-application-id": "FGVI612DFZ",
}

ALGOLIA_HEADERS = {
    "Content-Type": "application/json",
    "Origin": "https://www.fragrantica.com",
    "Referer": "https://www.fragrantica.com/",
}

DICIONARIO_ACORDES = {
    "amber": "Oriental/Âmbar", "woody": "Amadeirado",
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
    "âmbar": "Oriental/Âmbar", "amadeirado": "Amadeirado",
    "especiado quente": "Especiado Quente", "especiado fresco": "Especiado Fresco",
    "cítrico": "Cítrico", "aromático": "Aromático", "atalcado": "Atalcado",
    "gourmand": "Gourmand", "caramelo": "Caramelo", "lavanda": "Lavanda",
    "aquático": "Aquático", "marinho": "Marinho", "frutal": "Frutal",
    "floral": "Floral", "verde": "Verde", "doce": "Doce",
}

# Categorias amplas que NUNCA são notas específicas de verdade — apenas
# acordes genéricos. Usado para filtrar "notas" que na verdade são acordes,
# problema comum em perfumes recentes cujo Fragrantica ainda não tem a
# pirâmide de notas completa cadastrada (og:description mistura os dois).
ACORDES_GENERICOS = {
    "aquático", "aquatic", "marinho", "marine", "ozônico", "ozonic",
    "salgado", "salty", "atalcado", "powdery", "amadeirado", "woody",
    "aromático", "aromatic", "floral", "especiado", "spicy",
    "especiado quente", "warm spicy", "especiado fresco", "fresh spicy",
    "especiado suave", "soft spicy", "oriental", "ambarado",
    "doce", "sweet", "verde", "green", "frutal", "frutado", "fruity",
    "terroso", "earthy", "gourmand", "musgoso", "mossy", "resinoso",
    "resinous", "conífera", "conifer", "tropical", "almiscarado", "musky",
    "animálico", "animalic", "fumado/defumado", "smoky", "balsâmico",
    "balsamic", "floral branco", "white floral", "herbal",
}

# Variantes/flankers comuns — usadas pra penalizar hits que não foram
# pedidos explicitamente na busca (ex: "davidoff cool water" deve preferir
# o original "Cool Water" sobre "Cool Water Deep" ou "Cool Water Night").
VARIANTES = [
    "for her", "for women", "pour femme", "for him", "pour homme",
    "intense", "noir", "blue", "bleu", "gold", "sport", "aqua",
    "extrait", "absolu", "privee", "privée", "exclusive", "collector",
    "deep", "night", "summer", "winter", "platinum", "sky",
    "edition", "reef", "geographic", "pristine", "seas", "dive",
    "caribbean", "ice",
]


def filtrar_acordes_das_notas(notes: dict) -> dict:
    """Remove itens que são na verdade acordes genéricos (categorias amplas)
    da lista de notas específicas. Preserva notas legítimas que coincidem
    com nomes de acordes mas são ingredientes reais (ex: Baunilha, Chocolate,
    Café, Rosa) — só remove categorias que nunca são notas de verdade.
    """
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
    # Segunda query sem a primeira palavra (marca): quando a linha de
    # produtos tem muitas edições especiais (ex: Cool Water da Davidoff
    # tem dezenas de "Coral Reef Edition", "Ice Fresh", etc), o Algolia
    # pode não trazer o clássico entre os hits da busca completa. Buscar
    # sem a marca aumenta muito a chance do nome exato aparecer com
    # matchLevel=full.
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
        resp = requests.post(ALGOLIA_URL, params=ALGOLIA_PARAMS, json=payload, headers=ALGOLIA_HEADERS, timeout=5)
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
            texto_completo = f"{naslov} {dizajner}"  # inclui marca no match

            hl = h.get("_highlightResult", {})
            naslov_ml = hl.get("naslov", {}).get("matchLevel", "none")

            score = 0
            if naslov_ml == "full": score = 100
            elif naslov_ml == "partial": score = 50
            else: score = 10

            # Match de palavras considera nome + marca (ex: "davidoff" bate
            # na marca mesmo que não esteja no campo nome do perfume)
            palavras_match = sum(1 for p in palavras_query if p in texto_completo)
            if len(palavras_query) >= 2 and palavras_match == len(palavras_query):
                score += 30

            # Bonus (não penalidade) quando a primeira palavra da busca bate
            # com a marca real do hit — sobe o original sem derrubar outros.
            # Ex: "creed aventus" dá +50 pro Creed Aventus real, sem
            # penalizar "aventus" buscado sozinho.
            if len(palavras_query) >= 2:
                marca_pedida = palavras_query[0]
                if marca_pedida in dizajner:
                    score += 50

            # Penaliza flankers/variantes não pedidas explicitamente
            # (ex: prefere "Cool Water" original sobre "Cool Water Deep")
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
        print(f"[Autocomplete] Erro: {e}")
        return []


def buscar_perfume_por_id(pid: str) -> dict | None:
    """Busca um perfume específico pelo ID do Algolia (objectID).
    Usado quando o usuário já selecionou um item exato no autocomplete,
    evitando re-buscar por texto e cair num hit diferente (ex: masc/fem com mesmo nome)."""
    payload = {
        "requests": [{
            "indexName": "fragrantica_perfumes",
            "query": "",
            "params": f"hitsPerPage=1&filters=objectID:{pid}&attributesToRetrieve=id,slug,thumbnail,naslov,dizajner,spol,godina,rating,rating_rounded,num_reviews",
        }]
    }
    try:
        resp = requests.post(ALGOLIA_URL, params=ALGOLIA_PARAMS, json=payload, headers=ALGOLIA_HEADERS, timeout=8)
        resp.raise_for_status()
        hits = resp.json()["results"][0]["hits"]
        if not hits:
            print(f"[Algolia] ID {pid} não encontrado")
            return None
        hit = hits[0]
        return _hit_to_dict(hit)
    except Exception as e:
        print(f"[Algolia] Erro busca por ID: {e}")
        return None


def _hit_to_dict(hit: dict) -> dict:
    """Converte um hit do Algolia no dict padronizado do app."""
    pid    = str(hit.get("id") or hit.get("objectID", ""))
    slug   = hit.get("slug", "")
    thumb  = hit.get("thumbnail", "")
    titulo = hit.get("naslov", "")
    image_url = f"https://fimgs.net/mdimg/perfume-thumbs/375x500.{pid}.jpg" if pid else thumb
    url = f"https://www.fragrantica.com/perfume/{slug}-{pid}.html" if slug and pid else None

    rating         = hit.get("rating")
    rating_rounded = hit.get("rating_rounded")
    num_reviews    = hit.get("num_reviews") or {}
    godina         = hit.get("godina")
    GENERO_MAP     = {"male": "Masculino", "female": "Feminino", "unisex": "Unissex"}
    spol           = GENERO_MAP.get(str(hit.get("spol", "")).lower(), "")

    return {
        "id": pid, "slug": slug, "thumbnail": image_url, "nome": titulo,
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
        resp = requests.post(ALGOLIA_URL, params=ALGOLIA_PARAMS, json=payload, headers=ALGOLIA_HEADERS, timeout=8)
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
            print(f"[Algolia] Nenhum resultado para '{nome}'")
            return None

        nome_lower = nome.lower()

        for i, h in enumerate(hits):
            ml = h.get("_highlightResult", {}).get("naslov", {}).get("matchLevel", "none")
            print(f"[Algolia] hit[{i}] matchLevel={ml} naslov={h.get('naslov')} slug={h.get('slug')}")

        hits_validos = [
            h for h in hits
            if h.get("_highlightResult", {}).get("naslov", {}).get("matchLevel", "none") != "none"
            or h.get("_highlightResult", {}).get("dizajner", {}).get("matchLevel", "none") != "none"
        ]

        if not hits_validos:
            print(f"[Algolia] Nenhum hit relevante para '{nome}'")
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
        hit = hits_validos[0]

        print(f"[Algolia] Hit completo: {hit}")
        return _hit_to_dict(hit)
    except Exception as e:
        print(f"[Algolia] Erro: {e}")
        return None


class FragranticaScraper:
    def __init__(self):
        self.headers = HEADERS_FRAG

    def get_perfume_data(self, url: str) -> dict | None:
        try:
            print(f"[Scraper] Tentando: {url}")
            response = requests.get(url, headers=self.headers, timeout=15)
            print(f"[Scraper] Status: {response.status_code}")
            if response.status_code != 200:
                print(f"[Scraper] Bloqueado: {response.status_code}")
                return None

            soup = BeautifulSoup(response.text, "html.parser")

            # Descrição principal — nova estrutura do Fragrantica
            # <p itemprop="description">"Nome" de "Marca" é um perfume X Masculino. "Nome" foi lançado...
            # As notas de topo são: X, Y. As notas de coração são: A, B. As notas de fundo são: C, D.
            desc_p = soup.find("p", {"itemprop": "description"})
            desc_text = desc_p.get_text(" ", strip=True) if desc_p else ""
            print(f"[Scraper] itemprop=description: {desc_text[:300]}")

            # Marca — 2º <b> dentro do itemprop=description
            brand = None
            if desc_p:
                bold_tags = desc_p.find_all("b")
                if len(bold_tags) >= 2:
                    brand = bold_tags[1].get_text().strip()
            # Fallback: div antigo
            if not brand:
                desc_div = soup.find("div", {"id": "perfume-description-content"})
                if desc_div:
                    p = desc_div.find("p")
                    if p:
                        bold_tags = p.find_all("b")
                        if len(bold_tags) >= 2:
                            brand = bold_tags[1].get_text().strip()
            if not brand:
                brand_tag = soup.find("span", {"itemprop": "name"})
                brand = brand_tag.get_text().strip() if brand_tag else None

            # Nome
            h1 = soup.find("h1")
            full_title = h1.get_text().strip() if h1 else ""
            name = full_title
            if brand:
                name = name.replace(brand, "").strip()
            name = re.sub(r"\s+(Masculino|Feminino|Unissex|for\s+men|for\s+women|Shared)\s*", "", name, flags=re.I).strip()

            # Concentração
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
            print(f"[Scraper] Concentração extraída: {concentration}")

            # Imagem
            img_tag = soup.find("img", {"itemprop": "image"})
            image_url = img_tag["src"] if img_tag else None

            # Notas via itemprop=description (nova estrutura) ou og:description (fallback)
            notes = {"top": [], "heart": [], "base": []}

            # Tenta itemprop=description primeiro
            desc_para_notas = desc_text if desc_text else ""
            # Fallback: og:description
            if not desc_para_notas:
                og_desc = soup.find("meta", property="og:description")
                desc_para_notas = og_desc.get("content", "") if og_desc else ""
                print(f"[Scraper] og:desc fallback: {desc_para_notas[:300]}")

            if desc_para_notas:
                topo_m  = re.search(r"(?:As notas de topo são:|Top notes are:)\s*(.*?)\.(?:\s*As notas de (?:coração|meio)|$)", desc_para_notas, re.I)
                heart_m = re.search(r"(?:As notas de coração são:|As notas de meio são:|Middle notes are:)\s*(.*?)\.(?:\s*As notas de fundo|$)", desc_para_notas, re.I)
                base_m  = re.search(r"(?:As notas de fundo são:|Base notes are:)\s*(.*?)\.", desc_para_notas, re.I)
                if topo_m:  notes["top"]   = [n.strip() for n in re.split(r",| e | and ", topo_m.group(1))  if n.strip()]
                if heart_m: notes["heart"] = [n.strip() for n in re.split(r",| e | and ", heart_m.group(1)) if n.strip()]
                if base_m:  notes["base"]  = [n.strip() for n in re.split(r",| e | and ", base_m.group(1))  if n.strip()]
                notes = filtrar_acordes_das_notas(notes)

            # Fallback HTML pirâmide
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
                print(f"[Scraper] Notas via HTML: {notes}")

            # Ano
            year_m = re.search(r"lançado em (\d{4})", response.text)
            year = year_m.group(1) if year_m else None

            # Classificação — lê do itemprop=description ou fallback nos <p>
            classification = None
            regex_pt  = r"é um perfume\s+([\w\s/áéíóúâêîôûãõàèìòùäëïöü]+?)\s+(?:Masculino|Feminino|Unissex|Compartilhado)"
            regex_en1 = r"is a\s+([\w\s/]+?)\s+(?:fragrance|perfume)(?:\s+for\s+(?:men|women))?"
            regex_en2 = r"([\w\s/]+?)\s+fragrance"

            # Tenta primeiro no itemprop=description
            if desc_text:
                m = re.search(regex_pt, desc_text, re.I)
                if not m: m = re.search(regex_en1, desc_text, re.I)
                if m:
                    classification = m.group(1).strip()

            # Fallback: varre todos os <p>
            if not classification:
                for p in soup.find_all("p"):
                    txt = p.get_text()
                    if "é um perfume" in txt or ("is a" in txt and "fragrance" in txt) or txt.strip().lower().endswith("fragrance"):
                        m = re.search(regex_pt, txt, re.I)
                        if not m: m = re.search(regex_en1, txt, re.I)
                        if not m: m = re.search(regex_en2, txt.strip(), re.I)
                        if m:
                            classification = m.group(1).strip()
                        break
            print(f"[Scraper] Classification: {classification}")

            # Acordes com peso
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

            # Perfumistas
            perfumers = []
            for a_tag in soup.find_all("a", href=re.compile(r"/noses/")):
                nome_p = a_tag.get_text().strip()
                if nome_p and nome_p not in perfumers and len(nome_p) > 2 and nome_p.lower() != "perfumers":
                    perfumers.append(nome_p)

            print(f"[Scraper] Notas extraídas: {notes}")
            print(f"[Scraper] Marca extraída: {brand}")
            print(f"[Scraper] Acordes: {acordes_com_peso}")
            print(f"[Scraper] Perfumistas: {perfumers}")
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
            print(f"[Scraper] Erro: {e}")
            return None
