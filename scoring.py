"""Hybrid scoring maths shared by the web app and the offline evaluation.

Importing this module has no side effects: it loads no data and builds no models.
"""
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import svds

# Base (SBERT, SVD, quality) shares before alpha rescaling.
MODE_PRESETS = {
    "dengeli": (0.50, 0.35, 0.15),
    "konu_odakli": (0.75, 0.15, 0.10),
    "izleyici_odakli": (0.25, 0.60, 0.15),
    "imdb_odakli": (0.35, 0.25, 0.40),
    "sadece_sbert": (0.85, 0.00, 0.15),
    "sadece_svd": (0.00, 0.85, 0.15),
}


def compute_weights(mode="dengeli", alpha=0.85, has_svd=True):
    """Return the effective SBERT, SVD, quality and genre weights for a mode."""
    if mode not in MODE_PRESETS:
        raise ValueError("Unknown recommendation mode")
    sbert, svd, imdb = MODE_PRESETS[mode]
    if alpha is not None:
        if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not np.isfinite(alpha) or not 0 <= alpha <= 1:
            raise ValueError("alpha must be between 0 and 1")
        similarity = sbert + svd
        sbert, svd, imdb = alpha * sbert / similarity, alpha * svd / similarity, 1.0 - alpha
    if not has_svd:
        sbert, svd = sbert + svd, 0.0
    return {"sbert": .85 * sbert, "svd": .85 * svd, "imdb": .85 * imdb, "genre": .15}


def similarity_components(sbert_embeddings, target_idx, svd_features, svd_rows):
    """SBERT and SVD cosine similarities of every catalogue row to the target, scaled to [0, 1].

    ``svd_rows`` holds each catalogue row's SVD factor index, or -1 when the film has none.
    Rows without factors, or every row when the target has none, get an SVD similarity of 0.
    """
    sbert = (np.dot(sbert_embeddings, sbert_embeddings[target_idx]) + 1.0) / 2.0
    svd = np.zeros(len(svd_rows), dtype=np.float32)
    target_row = int(svd_rows[target_idx])
    has_svd = target_row >= 0
    if has_svd:
        raw = np.dot(svd_features, svd_features[target_row])
        valid = svd_rows >= 0
        svd[valid] = (raw[svd_rows[valid]] + 1.0) / 2.0
    return {"sbert": sbert, "svd": svd, "has_svd": has_svd}


def genre_jaccard(genre_matrix, genre_counts, target_idx):
    """Jaccard overlap |A ∩ B| / |A ∪ B| of each row's genres with the target's; 0 when both are empty."""
    intersection = genre_matrix @ genre_matrix[target_idx]
    union = genre_counts + genre_counts[target_idx] - intersection
    return np.divide(intersection, union, out=np.zeros_like(intersection), where=union > 0)


def combine_scores(components, genre, quality, weights):
    """Weighted hybrid score for every catalogue row."""
    return (
        weights["sbert"] * components["sbert"] + weights["svd"] * components["svd"]
        + weights["imdb"] * quality + weights["genre"] * genre
    )


def train_svd_item_factors(ratings, catalog_movie_ids, k=50, min_movie_ratings=20, min_user_ratings=10,
                           random_state=None):
    """Truncated SVD of the user × film rating matrix; returns unit-norm film factors.

    Films with fewer than ``min_movie_ratings`` and users with fewer than ``min_user_ratings``
    ratings (both counted on ``ratings``) are dropped, then films outside the catalogue.
    Returns ``(factors, movie_ids)``: a float32 ``(n_films, k)`` array and the MovieLens id of
    each factor row.
    """
    movie_counts = ratings["movieId"].value_counts()
    valid_movies = movie_counts[movie_counts >= min_movie_ratings].index
    user_counts = ratings["userId"].value_counts()
    valid_users = user_counts[user_counts >= min_user_ratings].index
    clean = ratings[ratings["movieId"].isin(valid_movies) & ratings["userId"].isin(valid_users)].copy()
    clean = clean[clean["movieId"].isin(set(catalog_movie_ids))]

    unique_users = clean["userId"].unique()
    unique_movies = clean["movieId"].unique()
    user_to_idx = {uid: i for i, uid in enumerate(unique_users)}
    movie_to_idx = {mid: i for i, mid in enumerate(unique_movies)}
    matrix = csr_matrix(
        (clean["rating"].values, (clean["userId"].map(user_to_idx).values, clean["movieId"].map(movie_to_idx).values)),
        shape=(len(unique_users), len(unique_movies)),
        dtype=np.float32,
    )
    _, _, vt = svds(matrix, k=k, random_state=random_state)
    features = vt.T
    norms = np.linalg.norm(features, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (features / norms).astype(np.float32), np.asarray(unique_movies)
