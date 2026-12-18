"""HTTP API for the local CineMatch application."""
import os
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.openapi.docs import get_swagger_ui_html, get_redoc_html

from recommender import recommender
from omdb_client import enrich_movies_parallel
from security import SecurityMiddleware
from api_models import (HealthResponse, SearchResponse, RecommendationResponse,
                        MovieResponse, PopularResponse, ErrorResponse, SERVICE_ERRORS)

Language = Literal['tr', 'en']
Mode = Literal['dengeli', 'konu_odakli', 'izleyici_odakli', 'imdb_odakli', 'sadece_sbert', 'sadece_svd']

app = FastAPI(docs_url=None, redoc_url=None, swagger_ui_oauth2_redirect_url=None, title='CineMatch | Hibrit Film Öneri Sistemi API', version='3.1.0',
              description='SBERT, SVD, kalite ve tür benzerliği ile film önerileri')
origins = [v.strip() for v in os.environ.get('CINEMATCH_ALLOWED_ORIGINS', '').split(',') if v.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                   allow_methods=['GET'], allow_headers=['Accept', 'Content-Type'])

hosts = [v.strip() for v in os.environ.get('CINEMATCH_ALLOWED_HOSTS', 'localhost,127.0.0.1,[::1],testserver').split(',') if v.strip()]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
app.add_middleware(SecurityMiddleware)

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(CURRENT_DIR, 'static')
TEMPLATES_DIR = os.path.join(CURRENT_DIR, 'templates')
app.mount('/static', StaticFiles(directory=STATIC_DIR), name='static')


def model_state():
    loaded = recommender.df is not None and len(recommender.df) > 0
    sbert = recommender.sbert_embeddings is not None
    svd = recommender.svd_features is not None
    return {'status': 'healthy' if loaded and sbert and svd else 'degraded',
            'movies_loaded': len(recommender.df) if loaded else 0,
            'sbert_ready': sbert, 'svd_ready': svd, 'model_ready': bool(loaded and sbert and svd)}


def require_models():
    if not model_state()['model_ready']:
        raise HTTPException(status_code=503, detail='Recommendation models are unavailable.', headers={'Retry-After': '5'})


@app.get('/docs', include_in_schema=False)
def swagger_docs(request: Request):
    response = get_swagger_ui_html(openapi_url=app.openapi_url, title='CineMatch API')
    html = response.body.decode('utf8').replace('<script>', '<script nonce="' + request.state.csp_nonce + '">')
    return HTMLResponse(html)


@app.get('/redoc', include_in_schema=False)
def redoc_docs(request: Request):
    response = get_redoc_html(openapi_url=app.openapi_url, title='CineMatch API')
    html = response.body.decode('utf8').replace('<script>', '<script nonce="' + request.state.csp_nonce + '">')
    return HTMLResponse(html)


@app.get('/', response_class=HTMLResponse)
def index():
    # The page carries the versioned script and style links, so browsers must not reuse an old copy.
    return FileResponse(os.path.join(TEMPLATES_DIR, 'index.html'), headers={'Cache-Control': 'no-cache'})


@app.get('/api/health', response_model=HealthResponse,
         responses={503: {'model': HealthResponse, 'description': 'Models are unavailable.'}})
def health():
    state = model_state()
    return JSONResponse(state, status_code=200 if state['model_ready'] else 503)


@app.get('/api/search', response_model=SearchResponse, response_model_exclude_unset=True,
         responses=SERVICE_ERRORS)
def search(q: str = Query(..., min_length=1, max_length=200),
           limit: int = Query(15, ge=1, le=50), lang: Language = 'tr'):
    require_models()
    matches = recommender.search_movies(q, limit=limit, lang=lang)
    enriched = enrich_movies_parallel(matches)
    recommender.localize_movies_tr(enriched, translate_plots=False, lang=lang)
    return {'query': q, 'results': enriched}


@app.get('/api/recommend', response_model=RecommendationResponse, response_model_exclude_unset=True,
         responses={**SERVICE_ERRORS, 404: {'model': ErrorResponse, 'description': 'Movie not found.'}})
def recommend(title: str | None = Query(None, min_length=1, max_length=300),
              movie_id: int | None = Query(None, ge=1),
              top_n: int = Query(10, ge=1, le=100), mode: Mode = 'dengeli',
              alpha: float = Query(0.85, ge=0.1, le=0.95, allow_inf_nan=False),
              min_votes: int = Query(50, ge=0), lang: Language = 'tr'):
    require_models()
    if title is None and movie_id is None:
        raise HTTPException(status_code=422, detail='A title or movie_id is required.')
    target, recs = recommender.get_recommendations(title=title or '', movie_id=movie_id,
                        top_n=top_n, alpha=alpha, mode=mode, min_votes=min_votes, lang=lang)
    if not target:
        detail = (f"'{title or movie_id}' was not found in our catalog." if lang == 'en'
                  else f"'{title or movie_id}' kataloğumuzda bulunamadı.")
        raise HTTPException(status_code=404, detail=detail)
    
    weights = target.pop('recommendation_weights')
    enriched = enrich_movies_parallel([target] + recs)
    recommender.localize_movies_tr(enriched, translate_plots=True, lang=lang)
    pct = {key: round(value * 100, 2) for key, value in weights.items()}
    
    return {'success': True, 'target': enriched[0], 'recommendations': enriched[1:],
            'meta': {'top_n': top_n, 'returned_count': len(recs), 'mode': mode, 'alpha': alpha,
                     'sbert_weight_pct': pct['sbert'], 'svd_weight_pct': pct['svd'],
                     'imdb_weight_pct': pct['imdb'], 'genre_weight_pct': pct['genre'],
                     'content_weight_pct': round(pct['sbert'] + pct['svd'], 2),
                     'min_votes': min_votes}}


@app.get('/api/movie', response_model=MovieResponse, response_model_exclude_unset=True,
         responses={**SERVICE_ERRORS, 404: {'model': ErrorResponse, 'description': 'Movie not found.'}})
def movie(movie_id: int = Query(..., ge=1), lang: Language = 'tr'):
    require_models()
    details = recommender.get_movie_by_id(movie_id, lang=lang)
    if details is None:
        raise HTTPException(status_code=404, detail='Movie not found.')
    enriched = enrich_movies_parallel([details])
    recommender.localize_movies_tr(enriched, translate_plots=True, lang=lang)
    return {'movie': enriched[0]}


@app.get('/api/popular', response_model=PopularResponse, response_model_exclude_unset=True,
         responses=SERVICE_ERRORS)
def popular(limit: int = Query(10, ge=4, le=30), offset: int = Query(0, ge=0), lang: Language = 'tr'):
    require_models()
    movies, has_more, total_count = recommender.get_popular_movies(limit=limit, offset=offset)
    enriched = enrich_movies_parallel(movies)
    recommender.localize_movies_tr(enriched, translate_plots=True, lang=lang)
    return {'results': enriched, 'has_more': has_more, 'total': total_count, 'next_offset': offset + len(enriched)}


if __name__ == '__main__':
    import uvicorn
    uvicorn.run('main:app', host='127.0.0.1', port=8000, reload=False, proxy_headers=False)

