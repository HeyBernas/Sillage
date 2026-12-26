# Sillage by Bernas

Assistente de perfumes feito em Python com Streamlit. Você pesquisa um perfume e recebe um card com notas, perfil olfativo, ocasiões de uso, estações e período do dia.

## Como funciona

1. A busca encontra o perfume no Fragrantica por meio do Algolia.
2. O scraper coleta notas, acordes e marca.
3. Um modelo de linguagem interpreta os dados e devolve um JSON.
4. Regras em código ajustam o resultado antes de montar o card.

## Modelos

| Papel | Provedor | Modelo |
|---|---|---|
| Principal | Groq | `openai/gpt-oss-120b` |
| Reserva | Google Gemini | `gemini-3.5-flash-lite` |

O Gemini assume quando a chamada ao Groq falha. Se o Groq recusar por limite de uso (erro 429), o app faz uma pausa pelo tempo informado por ele e usa o Gemini nesse intervalo.

Ocasiões, estações e período são inferidos pelo modelo e podem variar ou conter erros.

## Rodando localmente

Instale as dependências:

```bash
pip install streamlit groq requests beautifulsoup4 pillow
```

Crie o arquivo `.streamlit/secrets.toml`:

```toml
GROQ_API_KEY = "sua-chave-groq"
GEMINI_API_KEY = "sua-chave-gemini"
```

A chave do Gemini é opcional. Sem ela, o app usa só o Groq.

Inicie o app:

```bash
streamlit run app.py
```

Nunca envie o `secrets.toml` para o GitHub: adicione-o ao `.gitignore`.

## Arquivos principais

- `app.py`: interface, chamada aos modelos e regras de ajuste
- `config.py`: prompts
- `scraper.py`: coleta de dados do Fragrantica

## Manutenção

As chaves do Algolia expiram aproximadamente a cada 20 dias e precisam ser renovadas.
