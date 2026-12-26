# ✦ Sillage By Bernas

Busque um perfume e veja a pirâmide olfativa real, a família olfativa e as ocasiões e estações em que ele funciona melhor.

🔗 App no ar: https://sillage-labz.streamlit.app

Projeto pessoal e educacional, feito por prazer. Sem vínculo com o Fragrantica, com a Groq, com o Google ou com qualquer marca de perfume citada.

## O que ele faz

- Você digita o nome de um perfume e recebe sugestões enquanto digita.
- O app busca a página do perfume no Fragrantica e extrai as notas (topo, coração e fundo), os acordes e a classificação oficial.
- Esses dados reais vão para um LLM, que devolve a família olfativa, as ocasiões e as estações.
- O resultado aparece em um card com foto, nota média, ano, perfumista e a pirâmide completa.

## Como funciona por dentro

```
Algolia (autocomplete) → página do Fragrantica (BeautifulSoup)
        → montagem do perfil olfativo → Groq, com Gemini de reserva (LLM, saída em JSON)
        → pós-processamento → card no Streamlit
```

| Arquivo | Responsabilidade |
|---|---|
| `app.py` | Interface, montagem do perfil olfativo e pós-processamento do resultado |
| `scraper.py` | Busca/autocomplete e extração dos dados do Fragrantica |
| `config.py` | Prompts enviados ao LLM |

## Decisões de projeto

O Groq é o principal e o Gemini é a reserva. O prompt foi ajustado no Groq. Quando ele recusa por limite de uso, o app faz uma pausa pelo tempo informado e usa o Gemini nesse intervalo, sem o usuário precisar esperar.

As notas vêm do Fragrantica, não do LLM. Em um teste direto, o modelo sem contexto inventou a pirâmide de um perfume inteiro. Por isso o LLM só interpreta dados reais e não gera notas.

O perfil olfativo é montado em código. A função montar_classification combina a classificação oficial com os acordes de maior peso, seguindo regras como: ignorar Rosa, Mel e Patchouli como acorde complementar, não inferir Baunilha a partir dos acordes e não duplicar "Âmbar" quando o perfil já é Oriental. Essas regras evitam aberrações semânticas como "Amadeirado Rosa". Rosa é um substantivo, e combinado com um adjetivo (como amadeirado) a leitura fica estranha. O mesmo vale para mel, patchouli e outros citados.

O prompt evita ordens e prefere "não presuma". Regras do tipo "perfume com X é sempre noturno" resolviam um caso e quebravam outros. Instruções como "aquático não é automaticamente diurno, avalie o conjunto" deram resultados bem mais consistentes, porque deixam o modelo raciocinar e só barram os atalhos errados. As regras do config.py foram refinadas por tentativa e erro com perfumes reais.

Exceções por nome são explícitas. Casos em que o LLM errou de forma consistente foram tratados direto no app.py, cada um com um comentário explicando o motivo. No config.py também existem exceções para fragrâncias que o LLM teve dificuldade em classificar: coloquei o nome de cada uma e o que o modelo deve obrigatoriamente inferir. O ideal seria o modelo acertar só com regras gerais, sem precisar citar casos específicos, mas fazer assim trouxe uma melhora notável na acurácia das classificações.

Interface em duas telas. A busca e o card do perfume são telas separadas.

## Limitações conhecidas

- Ocasião e estação são inferência, não verdade. O mesmo perfume pode vir um pouco diferente entre duas consultas, e perfumes ambíguos (cítrico com fundo pesado, por exemplo) dividem opiniões até entre pessoas.
- Linhas com muitos flankers parecidos, como a Armani Code, são difíceis de separar pelo nome.
- Depende da estrutura do Fragrantica. Se o site mudar o HTML ou bloquear requisições, a extração das notas falha.
- O tempo da busca depende do Fragrantica e do LLM que responder.
- O plano gratuito dos modelos tem limite de uso. O reserva cobre o limite do Groq, mas a busca falha se os dois estiverem indisponíveis.
- Perfumes com muitas notas geram um card mais alto.

## Como rodar localmente

```bash
git clone https://github.com/HeyBernas/Sillage.git
cd Sillage
pip install -r requirements.txt
```

Crie o arquivo .streamlit/secrets.toml:

```toml
GROQ_API_KEY = "sua_chave_da_groq"
GEMINI_API_KEY = "sua_chave_do_gemini"
ALGOLIA_API_KEY = "chave_de_busca_do_algolia"
```

- `GROQ_API_KEY`: chave gratuita criada em console.groq.com.
- `GEMINI_API_KEY`: opcional, criada em aistudio.google.com/apikey. Usada quando o Groq falha.
- `ALGOLIA_API_KEY`: chave de busca temporária usada pela pesquisa de perfumes. Ela expira em cerca de 20 dias e precisa ser renovada.

Depois:

```bash
streamlit run app.py
```

## Tecnologias

Python · Streamlit · Groq (openai/gpt-oss-120b) · Google Gemini (gemini-3.5-flash-lite) · BeautifulSoup · Requests · Algolia · Pillow
