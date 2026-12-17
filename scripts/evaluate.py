"""Measure recommendation quality offline on held-out MovieLens ratings.

Usage: python -B scripts/evaluate.py [--users 5000] [--seed 42] [--k 10] [--output results.json]

Needs the real dataset and model cache (see docs/OPERATIONS.md). Protocol: docs/EVALUATION.md.
"""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

import evaluation
import scoring

MIN_VOTES = 50  # the API's default min_votes: films the app can recommend
SVD_FACTORS = 50


def _positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def _fraction(value):
    number = float(value)
    if not 0 < number < 1:
        raise argparse.ArgumentTypeError("must be between 0 and 1")
    return number


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Offline evaluation of CineMatch recommendations.")
    parser.add_argument("--users", type=_positive_int, default=5000, help="users to sample (default 5000)")
    parser.add_argument("--seed", type=int, default=42, help="random seed for sampling, SVD and the random baseline")
    parser.add_argument("--k", type=_positive_int, default=10, help="recommendations per user (default 10)")
    parser.add_argument("--test-fraction", type=_fraction, default=0.2, help="latest share of each user's ratings held out")
    parser.add_argument("--output", type=Path, default=None, help="optional JSON file for the results")
    return parser.parse_args(argv)


def _step(message, started):
    print(f"[{time.perf_counter() - started:7.1f}s] {message}", flush=True)


def main(argv=None):
    args = parse_args(argv)
    started = time.perf_counter()

    import recommender as engine  # loads the catalogue and the cached SBERT vectors

    app = engine.recommender
    row_movie_ids = app.df["movieId_int"].to_numpy()
    catalog_ids = set(row_movie_ids[row_movie_ids >= 0].tolist())
    candidate_mask = (app.df["vote_count"].to_numpy() >= MIN_VOTES) & (row_movie_ids >= 0)
    _step(f"Catalogue: {len(row_movie_ids):,} films, {int(candidate_mask.sum()):,} recommendable", started)

    ratings = pd.read_csv(
        engine.RATINGS_PATH,
        usecols=["userId", "movieId", "rating", "timestamp"],
        dtype={"userId": "int32", "movieId": "int32", "rating": "float32", "timestamp": "int64"},
    )
    n_ratings = len(ratings)
    _step(f"Ratings: {n_ratings:,}", started)

    cases, train = evaluation.build_cases(
        ratings, catalog_ids, set(row_movie_ids[candidate_mask].tolist()),
        n_users=args.users, seed=args.seed, test_fraction=args.test_fraction)
    del ratings
    if not cases:
        print("No user qualified for evaluation.", file=sys.stderr)
        return 1
    _step(f"Sampled {len(cases):,} users; {n_ratings - len(train):,} ratings held out", started)

    factors, factor_movie_ids = scoring.train_svd_item_factors(train, catalog_ids, k=SVD_FACTORS, random_state=args.seed)
    factor_row = pd.Series(np.arange(len(factor_movie_ids)), index=factor_movie_ids)
    svd_rows = pd.Series(row_movie_ids).map(factor_row).fillna(-1).astype(int).to_numpy()
    popularity = pd.Series(row_movie_ids).map(train["movieId"].value_counts()).fillna(0).to_numpy()
    del train
    _step(f"SVD retrained without held-out ratings: {len(factor_movie_ids):,} films", started)

    context = evaluation.EvalContext(
        sbert_embeddings=app.sbert_embeddings, svd_features=factors, svd_rows=svd_rows,
        genre_matrix=app.genre_matrix, genre_counts=app.genre_counts, quality=app.df["norm_wr"].to_numpy(),
        row_movie_ids=row_movie_ids, candidate_mask=candidate_mask, popularity=popularity)
    results = evaluation.evaluate(cases, context, k=args.k, seed=args.seed)
    _step("Evaluation finished", started)
    print()
    print(evaluation.format_table(results, args.k))

    if args.output:
        report = {
            "protocol": {
                "users": args.users, "seed": args.seed, "k": args.k, "test_fraction": args.test_fraction,
                "like_threshold": 4.0, "min_user_ratings": 10, "min_votes": MIN_VOTES, "svd_factors": SVD_FACTORS,
                "ui_alphas": evaluation.UI_MODES,
            },
            "data": {
                "ratings": n_ratings, "evaluated_users": len(cases), "catalogue_films": len(row_movie_ids),
                "recommendable_films": int(candidate_mask.sum()), "svd_films": len(factor_movie_ids),
                "mean_relevant_per_user": float(np.mean([len(case.relevant) for case in cases])),
                "seeds_without_svd_factors": int(sum(
                    svd_rows[np.flatnonzero(row_movie_ids == case.seed_movie)[0]] < 0 for case in cases)),
            },
            "results": results,
            "runtime_seconds": round(time.perf_counter() - started, 1),
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nSaved {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
