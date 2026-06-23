import requests
from bs4 import BeautifulSoup
import re

# ── Constantes ────────────────────────────────────────────────────────────────

HEADERS_FRAG = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://www.google.com/"
}

ALGOLIA_URL = "https://fgvi612dfz-dsn.algolia.net/1/indexes/*/queries"
ALGOLIA_PARAMS = {
    "x-algolia-agent": "Algolia for JavaScript (4.14.2); Browser (lite)",
    "x-algolia-api-key": "ZDMzNDY4ZTZjODA5ZDU2MzkyZjJhYjEzMDk3ZjlhOWUzZDgxOGVhZTc2ZjIxMTRiODNhY2IzOWQ5N2I4MDgyYXZhbGlkVW50aWw9MTc4MzQwNDQ0MA==",
    "x-algolia-application-id": "FGVI612DFZ",
}

DICIONARIO_ACORDES = {
    "amber": "Oriental/Âmbar", "woody": "Amadeirado",
    "warm spicy": "Especiado Quente", "fresh spicy": "Especiado Fresco",
    "citrus": "Cítrico", "aromatic": "Aromático", "powdery": "Atalcado",
    "vanilla": "Baunilha", "leather": "Couro", "balsamic": "Balsâmico",
    "sweet": "Doce", "smoky": "Fumado/Defumado", "animalic": "Animálico",
    "patchouli": "Patchouli", "musky": "Almiscarado", "floral": "Floral",
    "aquatic": "Aquático", "green": "Verde", "fruity": "Frutal", "earthy": "Terroso",
    "âmbar": "Oriental/Âmbar", "amadeirado": "Amadeirado",
    "especiado quente": "Especiado Quente", "especiado fresco": "Especiado Fresco",
    "cítrico": "Cítrico", "atalcado": "Atalcado",
}


# ── Algolia ───────────────────────────────────────────────────────────────────

def autocomplete_algolia(query: str) -> list[dict]:
    """
    Retorna lista de sugestões para o autocomplete.
    Cada item: {"label": "Aventus — Creed", "slug": "Creed/Aventus", "thumbnail": "...", "id": "..."}
    """
    if not query or len(query.strip()) < 2:
        return []

    payload = {
        "requests": [
            {
                "indexName": "fragrantica_perfumes",
                "query": query,
                "params": "hitsPerPage=8&attributesToRetrieve=id,slug,thumbnail,naslov,dizajner",
            }
        ]
    }
    try:
        resp = requests.post(ALGOLIA_URL, params=ALGOLIA_PARAMS, json=payload, timeout=5)
        resp.raise_for_status()
        hits = resp.json()["results"][0]["hits"]
        sugestoes = []
        for h in hits:
            naslov   = h.get("naslov", "")
            dizajner = h.get("dizajner", "")
            pid      = str(h.get("id") or h.get("objectID", ""))
            slug     = h.get("slug", "")
            thumb    = h.get("thumbnail", "")
            label    = f"{naslov} — {dizajner}" if dizajner else naslov
            sugestoes.append({
                "label":     label,
                "naslov":    naslov,
                "dizajner":  dizajner,
                "slug":      slug,
                "thumbnail": thumb,
                "id":        pid,
            })
        return sugestoes
    except Exception as e:
        print(f"[Autocomplete] Erro: {e}")
        return []


def buscar_perfume_algolia(nome: str) -> dict | None:
    """
    Busca o perfume na API Algolia interna do Fragrantica.
    Retorna dict com: id, slug, thumbnail, nome, url — ou None se não achar.

    A chave e o app ID são públicos (expostos no JS do Fragrantica).
    URL construída como: fragrantica.com/perfume/{slug}-{id}.html
    Imagem:              fimgs.net/mdimg/perfume/m.{id}.jpg  (thumbnail Algolia)
                      ou fimgs.net/mdimg/perfume-thumbs/375x500/{id}.jpg (alta res)
    """
    # Faz duas queries em paralelo:
    # 1. Query original (ex: "creed aventus")
    # 2. Query só com a última palavra(s) — o nome sem a marca (ex: "aventus")
    # Isso resolve casos onde a marca não está no naslov do Fragrantica
    palavras = nome.strip().split()
    query_nome = " ".join(palavras[1:]) if len(palavras) > 1 else nome

    payload = {
        "requests": [
            {
                "indexName": "fragrantica_perfumes",
                "query": nome,
                "params": "hitsPerPage=10&attributesToRetrieve=id,slug,thumbnail,naslov,dizajner,sexo,designerName,topNotes,middleNotes,baseNotes,mainAccords,family,year,rating,rating_rounded,num_reviews",
            },
            {
                "indexName": "fragrantica_perfumes",
                "query": query_nome,
                "params": "hitsPerPage=10&attributesToRetrieve=id,slug,thumbnail,naslov,dizajner,sexo,designerName,topNotes,middleNotes,baseNotes,mainAccords,family,year,rating,rating_rounded,num_reviews",
            },
        ]
    }
    try:
        resp = requests.post(
            ALGOLIA_URL,
            params=ALGOLIA_PARAMS,
            json=payload,
            timeout=8,
        )
        resp.raise_for_status()
        resultados = resp.json()["results"]
        # Junta hits das duas queries, removendo duplicatas por objectID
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

        # Seleção do hit: qualidade de match + desambiguação de variantes
        # 1. Descarta hits com matchLevel "none" — nenhuma palavra do usuário bateu
        # 2. Dentre os válidos, evita variantes não pedidas (for her, intense, noir, etc.)
        VARIANTES = [
            "for her", "for women", "pour femme", "for him", "pour homme",
            "intense", "noir", "blue", "bleu", "gold", "sport", "aqua",
            "extrait", "absolu", "privee", "privée", "exclusive", "collector",
        ]
        nome_lower = nome.lower()

        for i, h in enumerate(hits):
            ml = h.get("_highlightResult", {}).get("naslov", {}).get("matchLevel", "none")
            print(f"[Algolia] hit[{i}] matchLevel={ml} naslov={h.get('naslov')} slug={h.get('slug')}")

        # Filtra hits com pelo menos partial match no naslov OU no dizajner
        hits_validos = [
            h for h in hits
            if h.get("_highlightResult", {}).get("naslov", {}).get("matchLevel", "none") != "none"
            or h.get("_highlightResult", {}).get("dizajner", {}).get("matchLevel", "none") != "none"
        ]

        if not hits_validos:
            print(f"[Algolia] Nenhum hit relevante para '{nome}' — todos com matchLevel none")
            return None

        # Ordena: full match no naslov > partial > sem match no naslov mas marca bateu
        def score_hit(h):
            hl = h.get("_highlightResult", {})
            naslov_ml = hl.get("naslov", {}).get("matchLevel", "none")
            naslov_full = hl.get("naslov", {}).get("fullyHighlighted", False)
            # Penaliza variantes indesejadas
            naslov = h.get("naslov", "").lower()
            tem_variante = any(v in naslov and v not in nome_lower for v in VARIANTES)
            score = 0
            if naslov_ml == "full" and naslov_full:
                score = 100
            elif naslov_ml == "full":
                score = 80
            elif naslov_ml == "partial":
                score = 50
            else:
                score = 10
            if tem_variante:
                score -= 60
            return -score  # negativo pra sorted() colocar maior score primeiro

        hits_validos.sort(key=score_hit)
        hit = hits_validos[0]

        print(f"[Algolia] Hit completo: {hit}")
        pid    = str(hit.get("id") or hit.get("objectID", ""))
        slug   = hit.get("slug", "")
        thumb  = hit.get("thumbnail", "")
        titulo = hit.get("naslov", nome)

        # Imagem: thumbnail da Algolia é menor (m.{id}.jpg)
        # Preferimos a versão 375x500 que o Fragrantica usa na página
        image_url = f"https://fimgs.net/mdimg/perfume-thumbs/375x500.{pid}.jpg" if pid else thumb

        # URL da página: fragrantica.com/perfume/{slug}-{id}.html
        url = f"https://www.fragrantica.com/perfume/{slug}-{pid}.html" if slug and pid else None

        rating         = hit.get("rating")
        rating_rounded = hit.get("rating_rounded")
        num_reviews    = hit.get("num_reviews") or {}

        print(f"[Algolia] id={pid} slug={slug} url={url} img={image_url} rating={rating}")
        return {
            "id":             pid,
            "slug":           slug,
            "thumbnail":      image_url,
            "nome":           titulo,
            "url":            url,
            "rating":         rating,
            "rating_rounded": rating_rounded,
            "num_reviews":    num_reviews,
        }
    except Exception as e:
        print(f"[Algolia] Erro: {e}")
        return None


# ── Scraper da página ─────────────────────────────────────────────────────────

class FragranticaScraper:
    def __init__(self):
        self.headers = HEADERS_FRAG

    def get_perfume_data(self, url: str) -> dict | None:
        try:
            print(f"[Scraper] Tentando: {url}")
            response = requests.get(url, headers=self.headers, timeout=15)
            print(f"[Scraper] Status: {response.status_code}")
            if response.status_code != 200:
                print(f"[Scraper] Bloqueado: {response.status_code} para {url}")
                return None

            soup = BeautifulSoup(response.text, "html.parser")

            # Marca — extraída do briefing: div#perfume-description-content > p
            # Estrutura: <b>NomePerfume</b> " de " <b>Marca</b> " é um perfume..."
            brand = None
            desc_div = soup.find("div", {"id": "perfume-description-content"})
            if desc_div:
                p = desc_div.find("p")
                if p:
                    bold_tags = p.find_all("b")
                    if len(bold_tags) >= 2:
                        brand = bold_tags[1].get_text().strip()

            # Fallback: span[itemprop="name"] (método antigo)
            if not brand:
                brand_tag = soup.find("span", {"itemprop": "name"})
                brand = brand_tag.get_text().strip() if brand_tag else None

            # Nome
            h1 = soup.find("h1")
            full_title = h1.get_text().strip() if h1 else ""
            name = full_title
            if brand:
                name = name.replace(brand, "").strip()
            name = re.sub(
                r"\s+(Masculino|Feminino|Unissex|for\s+men|for\s+women|Shared)\s*",
                "", name, flags=re.I
            ).strip()

            # Concentração — extraída do <title> da página e do slug da URL
            # O Fragrantica inclui a concentração no title quando faz parte do nome oficial
            # Ex: "Sauvage Eau de Parfum Dior" → EDP; "Sauvage Dior" → sem info
            CONCENTRACOES = [
                "Extrait de Parfum", "Eau de Parfum", "Eau de Toilette",
                "Eau de Cologne", "Eau Fraîche", "Parfum", "Deo Parfum",
                "Desodorante Colônia", "Colônia",
            ]
            concentration = None

            # 1. Tenta no <title>
            title_tag = soup.find("title")
            title_text = title_tag.get_text() if title_tag else ""
            for conc in CONCENTRACOES:
                if conc.lower() in title_text.lower():
                    concentration = conc
                    break

            # 2. Tenta no slug da URL (ex: .../Sauvage-Eau-de-Parfum-12345.html)
            if not concentration:
                slug_part = url.split("/")[-1].replace("-", " ").replace(".html", "")
                for conc in CONCENTRACOES:
                    if conc.lower() in slug_part.lower():
                        concentration = conc
                        break

            print(f"[Scraper] Concentração extraída: {concentration}")

            # Concentração — extraída do <title> e do slug da URL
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

            # Imagem (fallback — o app já tem via Algolia)
            img_tag = soup.find("img", {"itemprop": "image"})
            image_url = img_tag["src"] if img_tag else None

            # Notas via og:description
            notes = {"top": [], "heart": [], "base": []}
            og_desc = soup.find("meta", property="og:description")
            print(f"[Scraper] og:desc: {og_desc.get('content', '')[:300] if og_desc else 'NAO ENCONTRADO'}")
            if og_desc:
                desc = og_desc.get("content", "")
                topo_m  = re.search(r"(?:As notas de topo são:|Top notes are:)\s*(.*?)\.(?:\s*As notas de (?:coração|meio)|$)", desc, re.I)
                heart_m = re.search(r"(?:As notas de coração são:|As notas de meio são:|Middle notes are:)\s*(.*?)\.(?:\s*As notas de fundo|$)", desc, re.I)
                base_m  = re.search(r"(?:As notas de fundo são:|Base notes are:)\s*(.*?)\.", desc, re.I)
                if topo_m:  notes["top"]   = [n.strip() for n in re.split(r",| e | and ", topo_m.group(1))  if n.strip()]
                if heart_m: notes["heart"] = [n.strip() for n in re.split(r",| e | and ", heart_m.group(1)) if n.strip()]
                if base_m:  notes["base"]  = [n.strip() for n in re.split(r",| e | and ", base_m.group(1))  if n.strip()]

            # Fallback: extração de notas via HTML da pirâmide
            # Cobre dois layouts:
            # 1. Pirâmide clássica (3 containers) → topo / coração / fundo
            # 2. Layout flat (1 container, ex: Natura) → tudo no heart, IA distribui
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
                print(f"[Scraper] Notas via HTML: {notes}")

            # Ano
            year_m = re.search(r"lançado em (\d{4})", response.text)
            year = year_m.group(1) if year_m else None

            # Classificação
            classification = None
            for p in soup.find_all("p"):
                txt = p.get_text()
                if "é um perfume" in txt or ("is a" in txt and "fragrance" in txt):
                    m = re.search(
                        r"(?:é um perfume|is a)\s+(.*?)\s+(?:Masculino|Feminino|Unissex|for\s+men|for\s+women|Shared)",
                        txt, re.I
                    )
                    if m:
                        classification = m.group(1).strip()
                    break

            # Acordes com peso
            acordes_com_peso = []
            for span in soup.find_all("span", class_=re.compile(r"truncate", re.I)):
                acc_text = span.get_text().strip()
                if not acc_text or len(acc_text) > 40:
                    continue
                bar_div = span.find_parent("div")
                if not bar_div:
                    continue
                w = re.search(r"width\s*:\s*([\d.]+)%", bar_div.get("style", ""))
                if not w:
                    continue
                traduzido = DICIONARIO_ACORDES.get(acc_text.lower(), acc_text)
                if traduzido not in [a[0] for a in acordes_com_peso]:
                    acordes_com_peso.append((traduzido, float(w.group(1))))

            acordes_com_peso.sort(key=lambda x: x[1], reverse=True)

            # ── Seção "Este Perfume me Lembra do" (div#similar) ──────────────
            similares = []
            similar_div = soup.find("div", {"id": "similar"})
            if similar_div:
                for a in similar_div.find_all("a", href=re.compile(r"/perfume/")):
                    href = a.get("href", "")
                    m = re.search(r"/perfume/(.+)-(\d+)\.html", href)
                    if not m:
                        continue
                    slug_sim = m.group(1)
                    pid_sim  = m.group(2)
                    img_tag  = a.find("img")
                    nome_sim = img_tag.get("alt", "").replace(" perfume", "").strip() if img_tag else ""
                    # Marca = primeira parte do slug antes do nome
                    partes = slug_sim.split("/")
                    marca_sim = partes[0].replace("-", " ") if len(partes) > 1 else ""
                    thumb_sim = f"https://fimgs.net/mdimg/perfume-thumbs/t.{pid_sim}.jpg"
                    url_sim   = f"https://www.fragrantica.com{href}"
                    if nome_sim and pid_sim not in [s["id"] for s in similares]:
                        similares.append({
                            "id": pid_sim, "nome": nome_sim,
                            "marca": marca_sim, "thumbnail": thumb_sim, "url": url_sim
                        })
                similares = similares[:8]
            print(f"[Scraper] Similares (lembra do): {len(similares)}")

            # ── Seção "Quem gosta deste, também gosta de" (h3 com texto) ─────
            tambem_gosta = []
            for h3 in soup.find_all("h3"):
                if "gosta deste" in h3.get_text().lower() or "também gosta" in h3.get_text().lower():
                    container = h3.find_next("div", class_=re.compile(r"perfume-carousel-scroll|carousel"))
                    if container:
                        for a in container.find_all("a", href=re.compile(r"/perfume/")):
                            href = a.get("href", "")
                            m = re.search(r"/perfume/(.+)-(\d+)\.html", href)
                            if not m:
                                continue
                            slug_tg = m.group(1)
                            pid_tg  = m.group(2)
                            img_tag = a.find("img")
                            nome_tg = img_tag.get("alt", "").replace(" perfume", "").strip() if img_tag else ""
                            partes  = slug_tg.split("/")
                            marca_tg = partes[0].replace("-", " ") if len(partes) > 1 else ""
                            thumb_tg = f"https://fimgs.net/mdimg/perfume-thumbs/s.{pid_tg}.jpg"
                            url_tg   = f"https://www.fragrantica.com{href}"
                            if nome_tg and pid_tg not in [s["id"] for s in tambem_gosta]:
                                tambem_gosta.append({
                                    "id": pid_tg, "nome": nome_tg,
                                    "marca": marca_tg, "thumbnail": thumb_tg, "url": url_tg
                                })
                    break
            tambem_gosta = tambem_gosta[:8]
            print(f"[Scraper] Também gosta: {len(tambem_gosta)}")

            print(f"[Scraper] Notas extraídas: {notes}")
            print(f"[Scraper] Marca extraída: {brand}")
            return {
                "notes":          notes,
                "year":           year,
                "accords":        [a[0] for a in acordes_com_peso[:6]],
                "classification": classification,
                "brand":          brand,
                "concentration":  concentration,
                "url":            url,
                "similares":      similares,
                "tambem_gosta":   tambem_gosta,
            }
        except Exception as e:
            print(f"[Scraper] Erro: {e}")
            return None
