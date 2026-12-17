"""Offline evaluation of CineMatch recommendations on held-out MovieLens ratings.

Importing this module has no side effects: it loads no data and builds no models.
"""
import math
from dataclasses import dataclass

import numpy as np
from sklearn.metrics import ndcg_score, precision_score, recall_score

import scoring

# The four modes of the web interface with the alpha each one sends (static/js/app.js).
UI_MODES = {"dengeli": 0.85, "konu_odakli": 0.90, "izleyici_odakli": 0.85, "imdb_odakli": 0.60}
METHODS = (*UI_MODES, "sbert_only", "svd_only", "popularity", "random")
METHOD_LABELS = {
    "dengeli": "Balanced (`dengeli`)",
    "konu_odakli": "Story focused (`konu_odakli`)",
    "izleyici_odakli": "Audience focused (`izleyici_odakli`)",
    "imdb_odakli": "Top rated (`imdb_odakli`)",
    "sbert_only": "Plot similarity only (SBERT)",
    "svd_only": "Audience similarity only (SVD)",
    "popularity": "Most rated films (baseline)",
    "random": "Random films (baseline)",
}


def ranking_metrics(relevant_mask, top_k, k):
    """Precision@k, Recall@k, NDCG@k and hit@k for one ranked list, computed with scikit-learn.

    ``relevant_mask`` marks the relevant films among the user's candidates; ``top_k`` holds
    candidate positions in rank order. With at least k candidates precision is hits / k.
    """
    relevant_mask = np.asarray(relevant_mask, dtype=bool)
    top_k = np.asarray(top_k, dtype=int)[:k]
    predicted = np.zeros(len(relevant_mask), dtype=bool)
    predicted[top_k] = True
    hit = float(relevant_mask[top_k].any())
    if len(relevant_mask) > 1:
        # Scores k..1 for the ranked films and 0 elsewhere reproduce our ranking exactly.
        rank_scores = np.zeros(len(relevant_mask))
        rank_scores[top_k] = np.arange(len(top_k), 0, -1)
        ndcg = float(ndcg_score([relevant_mask], [rank_scores], k=k, ignore_ties=True))
    else:
        ndcg = hit  # sklearn needs two documents; one candidate is a perfect or an empty list
    return {
        "precision": float(precision_score(relevant_mask, predicted, zero_division=0)),
        "recall": float(recall_score(relevant_mask, predicted, zero_division=0)),
        "ndcg": ndcg,
        "hit": hit,
    }


@dataclass(frozen=True)
class EvalCase:
    """One sampled user: the film they start from, what they had rated, and what they liked later."""
    user_id: int
    seed_movie: int
    seen: frozenset
    relevant: frozenset


def split_user(user_ratings, test_fraction=0.2):
    """Split one user's ratings in time: the latest ``ceil(test_fraction * n)`` go to the test part.

    Rows are ordered by timestamp, then movieId, so equal timestamps split the same way every run.
    """
    ordered = user_ratings.sort_values(["timestamp", "movieId"], kind="stable")
    n_test = math.ceil(round(test_fraction * len(ordered), 9))  # round: 0.2 * 15 is 3.0000000000000004
    return ordered.iloc[:len(ordered) - n_test], ordered.iloc[len(ordered) - n_test:]


def build_cases(ratings, catalog_movie_ids, candidate_movie_ids, n_users, seed, test_fraction=0.2,
                like_threshold=4.0, min_ratings=10):
    """Sample evaluation users and return ``(cases, training_ratings)``.

    Users with at least ``min_ratings`` ratings are visited in an order shuffled by ``seed``. A user
    is kept when their training part has a liked catalogue film (the latest one becomes the seed)
    and their test part has a liked candidate film. The kept users' test rows are removed from the
    returned training frame; everyone else's ratings stay in it.
    """
    order = np.lexsort((ratings["movieId"].to_numpy(), ratings["timestamp"].to_numpy(), ratings["userId"].to_numpy()))
    ordered = ratings.iloc[order].reset_index(drop=True)
    movies = ordered["movieId"].to_numpy()
    scores = ordered["rating"].to_numpy()
    liked = scores >= like_threshold
    in_catalog = np.isin(movies, np.fromiter(catalog_movie_ids, dtype=movies.dtype))
    is_candidate = np.isin(movies, np.fromiter(candidate_movie_ids, dtype=movies.dtype))

    user_ids, starts, counts = np.unique(ordered["userId"].to_numpy(), return_index=True, return_counts=True)
    eligible = np.flatnonzero(counts >= min_ratings)
    held_out = np.zeros(len(ordered), dtype=bool)
    cases = []
    for i in np.random.default_rng(seed).permutation(eligible):
        if len(cases) >= n_users:
            break
        train, test = split_user(ordered.iloc[starts[i]:starts[i] + counts[i]], test_fraction)
        train_rows, test_rows = train.index.to_numpy(), test.index.to_numpy()
        seeds = train_rows[liked[train_rows] & in_catalog[train_rows]]
        seen = frozenset(movies[train_rows].tolist())
        relevant = frozenset(movies[test_rows[liked[test_rows] & is_candidate[test_rows]]].tolist()) - seen
        if len(seeds) == 0 or not relevant:
            continue
        cases.append(EvalCase(int(user_ids[i]), int(movies[seeds[-1]]), seen, relevant))
        held_out[test_rows] = True
    return cases, ordered[~held_out].reset_index(drop=True)


@dataclass
class EvalContext:
    """Per-catalogue-row arrays the rankings are computed from."""
    sbert_embeddings: np.ndarray
    svd_features: np.ndarray
    svd_rows: np.ndarray       # SVD factor row of each catalogue row, -1 when it has none
    genre_matrix: np.ndarray
    genre_counts: np.ndarray
    quality: np.ndarray        # the app's normalised weighted rating (norm_wr)
    row_movie_ids: np.ndarray  # MovieLens id of each catalogue row
    candidate_mask: np.ndarray # rows the app may recommend (vote_count >= min_votes)
    popularity: np.ndarray     # training ratings per row


def _top_k(scores, k):
    """Positions of the k highest scores; ties keep the lower position first."""
    return np.argsort(-scores, kind="stable")[:k]


def _row_index(context):
    row_of = {}
    for row, movie in enumerate(context.row_movie_ids.tolist()):
        row_of.setdefault(movie, row)
    return row_of


def rank_case(case, context, k, rng, row_of=None):
    """Rank one case's candidates with every method.

    Returns ``(rows, relevant, rankings)``: the candidate catalogue rows, which of them are
    relevant, and for each method the positions in ``rows`` of its top ``k``.
    """
    row_of = _row_index(context) if row_of is None else row_of
    seed_row = row_of[case.seed_movie]
    allowed = context.candidate_mask & ~np.isin(context.row_movie_ids, list(case.seen))
    allowed[seed_row] = False
    rows = np.flatnonzero(allowed)
    relevant = np.isin(context.row_movie_ids[rows], list(case.relevant))

    parts = scoring.similarity_components(context.sbert_embeddings, seed_row, context.svd_features, context.svd_rows)
    genre = scoring.genre_jaccard(context.genre_matrix, context.genre_counts, seed_row)
    rankings = {}
    for mode, alpha in UI_MODES.items():
        weights = scoring.compute_weights(mode, alpha, parts["has_svd"])
        rankings[mode] = _top_k(scoring.combine_scores(parts, genre, context.quality, weights)[rows], k)
    rankings["sbert_only"] = _top_k(parts["sbert"][rows], k)
    has_factors = context.svd_rows[rows] >= 0
    rankings["svd_only"] = _top_k(np.where(has_factors, parts["svd"][rows], -np.inf), k)
    rankings["popularity"] = _top_k(context.popularity[rows].astype(float), k)
    rankings["random"] = rng.permutation(len(rows))[:k]
    return rows, relevant, rankings


def evaluate(cases, context, k=10, seed=42):
    """Average ranking metrics of every method over ``cases``, plus catalogue coverage."""
    row_of = _row_index(context)
    rng = np.random.default_rng(seed)
    totals = {method: {"precision": 0.0, "recall": 0.0, "ndcg": 0.0, "hit": 0.0} for method in METHODS}
    shown = {method: set() for method in METHODS}

    for case in cases:
        rows, relevant, rankings = rank_case(case, context, k, rng, row_of)
        for method, top in rankings.items():
            for name, value in ranking_metrics(relevant, top, k).items():
                totals[method][name] += value
            shown[method].update(rows[top].tolist())

    n_cases, n_candidates = len(cases), int(context.candidate_mask.sum())
    return {
        method: {
            "precision": totals[method]["precision"] / n_cases,
            "recall": totals[method]["recall"] / n_cases,
            "ndcg": totals[method]["ndcg"] / n_cases,
            "hit_rate": totals[method]["hit"] / n_cases,
            "coverage": len(shown[method]) / n_candidates,
            "users": n_cases,
        }
        for method in METHODS
    }


def format_table(results, k):
    """Markdown table of the results, one row per method in ``METHODS`` order."""
    lines = [
        f"| Method | Precision@{k} | Recall@{k} | NDCG@{k} | Hit rate@{k} | Coverage |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for method in METHODS:
        m = results[method]
        lines.append(
            f"| {METHOD_LABELS[method]} | {m['precision']:.3f} | {m['recall']:.3f} | {m['ndcg']:.3f} "
            f"| {m['hit_rate']:.3f} | {m['coverage'] * 100:.1f}% |"
        )
    return "\n".join(lines)
