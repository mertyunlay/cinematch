"""Offline evaluation of CineMatch recommendations on held-out MovieLens ratings.

Importing this module has no side effects: it loads no data and builds no models.
"""
import math
from dataclasses import dataclass

import numpy as np
from sklearn.metrics import ndcg_score, precision_score, recall_score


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
