"""Offline evaluation of CineMatch recommendations on held-out MovieLens ratings.

Importing this module has no side effects: it loads no data and builds no models.
"""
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
