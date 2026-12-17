"""Public response contracts shared by runtime validation and OpenAPI."""
from typing import Literal
from pydantic import BaseModel, ConfigDict


class ResponseModel(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class Movie(ResponseModel):
    id: int
    title: str
    year: str
    director: str
    genres: str
    genres_en: str
    genres_tr: str
    vote_average: float
    vote_count: int
    imdb_id: str | None
    poster: str | None = None
    omdb_rating: str = 'N/A'
    actors: str | None = None
    overview: str | None = None
    overview_en: str | None = None
    overview_tr: str | None = None
    plot: str | None = None
    sbert_score: float | None = None
    svd_score: float | None = None
    similarity: float | None = None
    hybrid_score: float | None = None


class HealthResponse(ResponseModel):
    status: Literal['healthy', 'degraded']
    movies_loaded: int
    sbert_ready: bool
    svd_ready: bool
    model_ready: bool


class SearchResponse(ResponseModel):
    query: str
    results: list[Movie]


class RecommendationMeta(ResponseModel):
    top_n: int
    returned_count: int
    mode: Literal['dengeli', 'konu_odakli', 'izleyici_odakli', 'imdb_odakli', 'sadece_sbert', 'sadece_svd']
    alpha: float
    sbert_weight_pct: float
    svd_weight_pct: float
    imdb_weight_pct: float
    genre_weight_pct: float
    content_weight_pct: float
    min_votes: int


class RecommendationResponse(ResponseModel):
    success: bool
    target: Movie
    recommendations: list[Movie]
    meta: RecommendationMeta


class MovieResponse(ResponseModel):
    movie: Movie


class PopularResponse(ResponseModel):
    results: list[Movie]
    has_more: bool
    total: int
    next_offset: int


class ErrorResponse(ResponseModel):
    detail: str


SERVICE_ERRORS = {
    429: {'model': ErrorResponse, 'description': 'Rate limit reached; retry after Retry-After seconds.'},
    503: {'model': ErrorResponse, 'description': 'Models unavailable or request capacity exhausted; see Retry-After.'},
    414: {'model': ErrorResponse, 'description': 'Query string exceeds the supported length.'},
}
