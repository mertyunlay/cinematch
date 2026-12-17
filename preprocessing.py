"""Build the movie catalog from locally supplied Movies Dataset CSV files."""

import argparse
import ast
import json
import os
from pathlib import Path

import pandas as pd


def _parse_items(value):
    if not isinstance(value, str):
        return []
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        # The original Movies Dataset stores Python literals rather than JSON.
        return ast.literal_eval(value)


def _names(value):
    return ", ".join(item["name"] for item in _parse_items(value))


def _director(value):
    for member in _parse_items(value):
        if member.get("job") == "Director":
            return member["name"]
    return ""


def preprocess(data_dir, output_path=None):
    """Clean and merge raw CSVs, write the catalog, and return its DataFrame.

    Movie order and first-occurrence duplicate selection match the original
    pipeline because model embedding rows rely on that catalog identity.
    """
    data_dir = Path(data_dir).expanduser().resolve()
    required = ["movies_metadata.csv", "credits.csv", "keywords.csv", "links.csv"]
    missing = [name for name in required if not (data_dir / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing required raw data files in {data_dir}: {', '.join(missing)}")

    movies = pd.read_csv(data_dir / "movies_metadata.csv")
    movies = movies[pd.to_numeric(movies["id"], errors="coerce").notna()].copy()
    movies["id"] = movies["id"].astype(int)
    for column in ["budget", "revenue", "vote_count"]:
        movies[column] = pd.to_numeric(movies[column], errors="coerce").fillna(0).astype(int)
    movies["vote_average"] = pd.to_numeric(movies["vote_average"], errors="coerce").fillna(0.0)
    movies["runtime"] = pd.to_numeric(movies["runtime"], errors="coerce")
    movies["runtime"] = movies["runtime"].fillna(movies["runtime"].median())
    movies["popularity"] = pd.to_numeric(movies["popularity"], errors="coerce").fillna(0.0)
    movies = movies.drop(columns=[
        "adult", "belongs_to_collection", "homepage", "poster_path", "video",
        "imdb_id", "status", "tagline", "production_countries", "spoken_languages",
    ], errors="ignore")
    movies["genres"] = movies["genres"].apply(_names)
    movies["production_companies"] = movies["production_companies"].apply(_names)
    movies["overview"] = movies["overview"].fillna("")
    movies["release_date"] = pd.to_datetime(movies["release_date"], errors="coerce")
    movies = movies.dropna(subset=["release_date", "title"])
    movies = movies.drop_duplicates(subset=["id"], keep="first")

    credits = pd.read_csv(data_dir / "credits.csv")
    credits["cast"] = credits["cast"].apply(_names)
    credits["director"] = credits["crew"].apply(_director)
    credits = credits.drop(columns=["crew"]).drop_duplicates(subset=["id"], keep="first")

    keywords = pd.read_csv(data_dir / "keywords.csv")
    keywords["keywords"] = keywords["keywords"].apply(_names)
    keywords = keywords.drop_duplicates(subset=["id"], keep="first")

    links = pd.read_csv(data_dir / "links.csv").dropna(subset=["tmdbId"])
    links["tmdbId"] = links["tmdbId"].astype(int)
    links = links[["movieId", "tmdbId"]].rename(columns={"tmdbId": "id"})
    links = links.drop_duplicates(subset=["id"], keep="first")

    df = movies.merge(credits, on="id", how="left", sort=False)
    df = df.merge(keywords, on="id", how="left", sort=False)
    df = df.merge(links, on="id", how="left", sort=False)
    df = df.drop_duplicates(subset=["id"], keep="first")
    for column in ["cast", "director", "keywords", "genres", "production_companies", "overview"]:
        df[column] = df[column].fillna("")
    final_columns = [
        "id", "movieId", "title", "original_title", "original_language",
        "overview", "genres", "keywords", "cast", "director",
        "production_companies", "release_date", "runtime", "budget", "revenue",
        "popularity", "vote_average", "vote_count",
    ]
    df = df[[column for column in final_columns if column in df.columns]]
    output_path = Path(output_path) if output_path is not None else data_dir / "cleaned_movies.csv"
    df.to_csv(output_path, index=False)
    return df


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", type=Path,
        default=os.environ.get("CINEMATCH_DATA_DIR") or Path(__file__).resolve().parent / "dataset",
        help="Raw CSV directory (default: CINEMATCH_DATA_DIR or the project dataset directory)",
    )
    parser.add_argument("--output", type=Path, help="Output CSV (default: DATA_DIR/cleaned_movies.csv)")
    args = parser.parse_args(argv)
    try:
        result = preprocess(args.data_dir, args.output)
    except FileNotFoundError as error:
        parser.error(str(error))
    print(f"Catalog written: {len(result)} rows, {len(result.columns)} columns")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
