# Offline evaluation

[Türkçe](EVALUATION.tr.md)

How well do CineMatch's recommendations predict what people go on to like? This page measures it on held-out MovieLens ratings and compares the app's modes with simple baselines.

```powershell
python -B scripts/evaluate.py --output evaluation.json
```

The command needs the dataset and model cache from [DATA_SETUP.md](DATA_SETUP.md) and took about 4 minutes here. The numbers below come from its defaults: 5,000 users, seed 42, 10 recommendations per user.

## The question

The app answers "I liked this film; what should I watch next?" The evaluation puts the same question to past MovieLens users: start from a film a user liked, recommend 10 films, and count how many of them the user later rated 4 stars or more.

## Protocol

1. Users with at least 10 ratings are shuffled with seed 42. The first 5,000 who have a seed film and at least one relevant film (both defined below) are evaluated. Users without them are skipped, not scored as zero.
2. Each user's ratings are ordered by time, with ties ordered by film id. The latest 20% (rounded up) are held out as the user's "future"; the rest is their "past".
3. **Seed film:** the user's most recent past rating of 4.0 or more on a film in the catalogue.
4. **Candidates:** films the app can recommend (at least 50 TMDB votes: 9,141 films), minus the seed and every film the user rated in the past.
5. **Relevant films:** held-out ratings of 4.0 or more on candidate films, 10.5 per user on average.
6. **No leakage into SVD:** the audience model is retrained from scratch on all 26,024,289 ratings minus the 118,284 held out, with the app's filters and k = 50. The shipped SVD cache is not used. Sentence-BERT vectors come from film text, not from ratings.
7. Every method ranks the same candidates for the same users and returns its top 10.

| Method | Ranks candidates by |
| --- | --- |
| The four web modes | The app's own hybrid score (`scoring.py`), with the weights and alpha each mode uses in the interface |
| Plot similarity only (SBERT) | Sentence-BERT cosine similarity to the seed |
| Audience similarity only (SVD) | SVD cosine similarity to the seed; films without SVD factors come last |
| Most rated films (baseline) | Number of training ratings, so every user gets nearly the same list |
| Random films (baseline) | A seeded random order |

Metrics are computed with scikit-learn and averaged over users:

- **Precision@10:** relevant films among the 10 recommendations, divided by 10.
- **Recall@10:** relevant films among the 10, divided by all of the user's relevant films.
- **NDCG@10:** like recall, but a relevant film at rank 1 counts more than one at rank 10.
- **Hit rate@10:** share of users with at least one relevant film among their 10.
- **Coverage:** distinct films recommended to any of the 5,000 users, divided by the 9,141 recommendable films.

## Results

| Method | Precision@10 | Recall@10 | NDCG@10 | Hit rate@10 | Coverage |
| --- | ---: | ---: | ---: | ---: | ---: |
| Balanced (`dengeli`) | 0.025 | 0.036 | 0.041 | 0.192 | 58.1% |
| Story focused (`konu_odakli`) | 0.015 | 0.022 | 0.026 | 0.127 | 63.7% |
| Audience focused (`izleyici_odakli`) | 0.032 | 0.049 | 0.053 | 0.234 | 56.8% |
| Top rated (`imdb_odakli`) | 0.029 | 0.038 | 0.044 | 0.214 | 28.8% |
| Plot similarity only (SBERT) | 0.005 | 0.009 | 0.010 | 0.048 | 72.7% |
| Audience similarity only (SVD) | 0.037 | 0.061 | 0.062 | 0.260 | 57.4% |
| Most rated films (baseline) | 0.048 | 0.063 | 0.069 | 0.290 | 1.5% |
| Random films (baseline) | 0.001 | 0.002 | 0.002 | 0.014 | 99.6% |

With 5,000 users, the 95% margin for the difference between two hit rates near 0.2 is about ±0.016, and smaller in practice because every method is scored on the same users. The smallest gap between two modes is 0.019, so the order of the modes is unlikely to be sampling noise.

## What the numbers say

- **Every personalised method beats chance by far.** The default Balanced mode puts a film the user later liked in the top 10 for 19.2% of users, against 1.4% for random films: 14 times as often. Its NDCG is 23 times higher.
- **The audience signal drives accuracy.** Audience focused, the mode with the most SVD weight, is the best mode (hit rate 23.4%), and SVD alone scores higher still (26.0%). Story focused, the mode with the least SVD weight (12.7%), and plot similarity alone (4.8%) score lowest. Top rated beats Balanced (21.4% against 19.2%) although it gives SVD less weight, likely because its larger quality share favours well-known, highly rated films that users are more likely to have rated. A similar story rarely predicts what a person rates next. This test measures what users went on to rate, not how closely the recommendations resemble the seed, which is what story similarity is for.
- **The most-rated films win on accuracy, not as recommendations.** Recommending the most-rated films to everyone gives the highest hit rate (29.0%) but uses only 1.5% of the catalogue. MovieLens users mostly rate films they chose to watch, and popular films are rated most often, so this baseline is known to score well in offline tests. The app's modes draw on 29% to 64% of the catalogue for the same users.
- **Top rated mode narrows the range.** Giving 34% of the weight to the quality score raises accuracy over Balanced (hit rate 21.4%) but halves coverage (28.8%).

## Limits of this test

- A recommendation the user never rated counts as a miss, even if they would have liked it. Absolute numbers are therefore low for every method: compare methods with each other, not with 100%.
- Each user is split in time, but other users' later ratings stay in training, and the quality score and the 50-vote filter use TMDB figures collected in 2017. Both can favour films that became popular later.
- The seed is a film the user liked on MovieLens. People using the app choose a film themselves and judge the results themselves; this is not a test with real users.
- One split and one seed. Ratings of 4.0 or more count as liked, and all liked films count equally.

## Reproduce

```powershell
python -B scripts/evaluate.py --users 5000 --seed 42 --k 10 --output evaluation.json
```

`--output` saves the protocol, data counts and results as JSON. The code is in `evaluation.py` (sampling, rankings, metrics) and `scoring.py` (the scoring shared with the app). Their unit tests run in CI on synthetic data.
