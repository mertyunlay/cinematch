# CineMatch: Hybrid Movie Recommender

**English** · [Türkçe](README.tr.md)

[![Regression tests](https://github.com/mertyunlay/cinematch/actions/workflows/tests.yml/badge.svg)](https://github.com/mertyunlay/cinematch/actions/workflows/tests.yml)
![Python 3.15](https://img.shields.io/badge/python-3.15-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

Pick a film you like and CineMatch finds films that match it in three ways: what the story is about (Sentence-BERT), what the same audience enjoyed (SVD on 26 million ratings) and how well each film is rated. It runs as a FastAPI service with a bilingual Turkish/English web interface.

![Recommendations for Inception](docs/images/recommendations-en.jpg)

## Highlights

- **Hybrid ranking over 45,346 films:** semantic plot similarity, collaborative filtering, a vote-weighted quality score and genre overlap, combined in one score.
- **No dead ends:** films with too few ratings for SVD fall back to content similarity, so every film in the catalog gets recommendations.
- **Tunable:** six modes and an adjustable similarity/quality balance, available in the UI and through a typed REST API with OpenAPI docs.
- **Built to run safely:** model files are checked against a SHA-256 manifest at startup; the server has rate limiting, a nonce-based Content Security Policy, a trusted-host check, bounded worker pools, and cache files written with cross-process locks and atomic replacement.
- **Tested:** 100+ Python and JavaScript regression tests on synthetic fixtures, run by GitHub Actions on Ubuntu and Windows.
- **Research included:** the [notebooks](notebooks/README.md) show how each model was built and evaluated before it went into the app.

## How it works

```mermaid
flowchart LR
    M["The Movies Dataset<br/>metadata, credits, keywords"] --> P["preprocessing.py<br/>45,346 films"]
    R["MovieLens ratings<br/>26,024,289 ratings"] --> S
    P --> B["Sentence-BERT<br/>all-MiniLM-L6-v2, 384-d"]
    P --> S["Truncated SVD, k = 50<br/>233,903 users × 16,685 films"]
    P --> Q["Weighted rating<br/>and genre sets"]
    B --> H["Hybrid scorer"]
    S --> H
    Q --> H
    H --> A["FastAPI REST API"]
    O["OMDb API (optional)<br/>posters, IMDb rating"] -.-> A
    A --> U["Web UI (TR / EN)"]
```

1. **Content (SBERT):** each film becomes one sentence-like text: title, genres, director, top three cast members and plot. `all-MiniLM-L6-v2` turns it into a 384-dimensional vector; similar stories end up close together.
2. **Audience (SVD):** the user × film rating matrix (films with ≥ 20 ratings, users with ≥ 10) is factorised with truncated SVD. Films liked by the same people get similar factor vectors.
3. **Quality:** an IMDb-style weighted rating, so a 9.0 from 20 votes does not beat an 8.5 from 20,000.
4. **Hybrid score:**

```text
score = 0.15 · Jaccard(genres) + 0.85 · ( w_sbert · sim_SBERT + w_svd · sim_SVD + w_quality · weighted_rating )
```

Effective weights of the modes in the web interface:

| Mode | Plot (SBERT) | Audience (SVD) | Quality | Genre |
| --- | ---: | ---: | ---: | ---: |
| Balanced (`dengeli`) | 42.5% | 29.8% | 12.8% | 15% |
| Story focused (`konu_odakli`) | 63.7% | 12.8% | 8.5% | 15% |
| Audience focused (`izleyici_odakli`) | 21.2% | 51.0% | 12.8% | 15% |
| Top rated (`imdb_odakli`) | 29.8% | 21.2% | 34.0% | 15% |

The API also offers `sadece_sbert` and `sadece_svd`. Each response reports the weights it actually used.

## Screenshots

| Home | Film details |
| --- | --- |
| ![Home page](docs/images/home-en.jpg) | ![Film detail dialog](docs/images/detail-en.jpg) |

## Tech stack

Python 3.15 · FastAPI · Pydantic · Uvicorn · pandas · NumPy · SciPy (sparse SVD) · scikit-learn · PyTorch and Hugging Face Transformers (offline embedding generation only) · vanilla JavaScript, HTML and CSS · unittest and Node's test runner · GitHub Actions.

## Getting started

The repository contains the code, tests and notebooks. The datasets (about 1 GB), the model weights and the generated vectors are **not included**; follow [docs/DATA_SETUP.md](docs/DATA_SETUP.md) (in Turkish) to download the data and build them once.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
# Prepare data and models as described in docs/DATA_SETUP.md, then:
.\.venv\Scripts\python.exe run.py
```

On macOS/Linux use `.venv/bin/python`. Open [127.0.0.1:8000](http://127.0.0.1:8000) for the app and [127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) for the API documentation. Poster and IMDb data are optional: set `OMDB_API_KEY` to your own [OMDb](https://www.omdbapi.com/) key. Without it the app still recommends films.

## API

| Endpoint | Purpose |
| --- | --- |
| `GET /api/recommend?title=Inception&mode=dengeli&top_n=10&lang=en` | Recommendations for a title or `movie_id` |
| `GET /api/search?q=matrix&limit=15` | Title search with autocomplete ranking |
| `GET /api/movie?movie_id=27205` | Details of one film |
| `GET /api/popular?limit=20&offset=0` | Popular, highly rated films (paged) |
| `GET /api/health` | `200 healthy` or `503 degraded` |

Limits, environment variables and caching behaviour are described in [docs/OPERATIONS.md](docs/OPERATIONS.md) (in Turkish).

## Tests

```powershell
.\.venv\Scripts\python.exe -B test_api.py
node --test tests/frontend.test.cjs
```

The default suite builds small synthetic catalogs and vectors, so it needs no real data or API keys. See [docs/TESTING.md](docs/TESTING.md) for the real-catalog check and a local load test.

## Limitations

- The catalog comes from a public dataset collected in 2017; newer films are missing.
- Recommendation quality has not yet been measured offline with ranking metrics such as Precision@K. The SVD error table in the notebooks has a known flaw, explained in [notebooks/README.md](notebooks/README.md#known-limitation-the-svd-error-table).
- Turkish plot summaries are machine-translated on demand and cached; when translation is unavailable the original summary is shown.

## License and data

The original code is [MIT licensed](LICENSE). The license does not cover the datasets, model weights, posters or third-party service content. Sources and their terms are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
