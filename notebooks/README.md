# Research notebooks · Araştırma not defterleri

**English** · [Türkçe](#türkçe)

These notebooks are the research record behind CineMatch: each one builds and tests one idea, and the application in the repository root turns them into a service. They are kept exactly as they were run, outputs included, so the results can be read on GitHub without the data.

## Reading order

| # | Notebook | What it does | Key result | In the app |
| --- | --- | --- | --- | --- |
| 1 | [preprocessing](preprocessing.ipynb) | Parses the JSON-like columns of *The Movies Dataset*, extracts cast, director and keywords, cleans types, drops duplicates, joins the MovieLens id map. | `cleaned_movies.csv`: 45,346 films × 18 columns | `preprocessing.py` |
| 2 | [puanlamaya_gore_oneri_sistemi](puanlamaya_gore_oneri_sistemi.ipynb) | Baseline: item-based collaborative filtering with cosine similarity on the small ratings file (100,004 ratings, 671 users, films with ≥ 25 ratings). | Works for popular films, but the dense movie × user matrix does not scale to 26M ratings. | Motivates step 4 |
| 3 | [sentence_bert_film_oneri_sistemi](sentence_bert_film_oneri_sistemi.ipynb) | Builds a "cinematic text" per film (title, genres, director, top 3 cast, plot) and embeds it with `all-MiniLM-L6-v2` (mean pooling, L2-normalised). Also shows free-text concept search. | 45,346 × 384 embedding matrix | `recommender.py` SBERT model |
| 4 | [svd_film_oneri_sistemi](svd_film_oneri_sistemi.ipynb) | Truncated SVD on the full sparse rating matrix after filtering (films ≥ 20 ratings, users ≥ 10). Compares k = 10…100 and keeps k = 50 film factors. | 25,669,400 ratings · 233,903 users × 16,685 films | `recommender.py` SVD model |
| 5 | [hibrit_film_oneri_sistemi](hibrit_film_oneri_sistemi.ipynb) | Combines the signals into one score with presets (balanced, plot-, viewer-, rating-focused), a cold-start fallback and a minimum-vote filter. | *Inception* → The Dark Knight, Interstellar, Source Code, The Matrix… | `recommender.py` `get_recommendations` |

Hybrid score (notebook 5 and the API):

```text
score = 0.15 · Jaccard(genres) + 0.85 · ( w_sbert · sim_SBERT + w_svd · sim_SVD + w_quality · weighted_rating )
```

If a film has no SVD vector (too few ratings), its SVD weight moves to SBERT, so every film still gets recommendations.

## Running them

The notebooks read data from an absolute `BASE_PATH` / `BASE_DIR` set in their first cells. To run them on another machine, point that variable at your own `dataset/` folder and follow [docs/DATA_SETUP.md](../docs/DATA_SETUP.md) to obtain the data and the MiniLM model. Notebook 3 needs PyTorch and Transformers (`requirements-models.txt`); a GPU is optional. The notebooks write their own file names (for example `sbert_movie_embeddings.npy`); the application builds its validated cache with `python recommender.py --rebuild` instead.

## Known limitation: the SVD error table

Notebook 4 reports RMSE ≈ 2.62 at k = 50. That number does not measure recommendation quality: the sparse matrix stores missing ratings as zeros and is not mean-centred, so reconstructed ratings are pulled towards 0. Predicting the global mean rating (3.53) would score RMSE ≈ 1.07 on this data. The application does not predict ratings; it compares films through the cosine similarity of their normalised SVD factors, which this bias does not drive. A proper rating evaluation (mean-centred SVD or a ranking metric such as Precision@K on held-out ratings) is future work.

## Credits

- Rounak Banik, [Movie Recommender Systems](https://www.kaggle.com/code/rounakbanik/movie-recommender-systems) (Kaggle): the dataset and the IMDb-style weighted rating idea.
- [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) (Apache-2.0).

---

## Türkçe

Bu not defterleri CineMatch'in araştırma kaydıdır: her biri tek bir fikri kurup dener, depo kökündeki uygulama da bunları bir servise dönüştürür. Çalıştırıldıkları hâliyle, çıktılarıyla birlikte saklanırlar; böylece sonuçlar veri olmadan GitHub'da okunabilir.

### Okuma sırası

| # | Not defteri | Ne yapar | Önemli sonuç | Uygulamadaki karşılığı |
| --- | --- | --- | --- | --- |
| 1 | [preprocessing](preprocessing.ipynb) | *The Movies Dataset*'in JSON benzeri sütunlarını ayrıştırır; oyuncu, yönetmen ve anahtar kelimeleri çıkarır, tipleri temizler, tekrarları atar, MovieLens kimlik eşlemesini ekler. | `cleaned_movies.csv`: 45.346 film × 18 sütun | `preprocessing.py` |
| 2 | [puanlamaya_gore_oneri_sistemi](puanlamaya_gore_oneri_sistemi.ipynb) | Başlangıç modeli: küçük oy dosyasında (100.004 oy, 671 kullanıcı, en az 25 oy alan filmler) kosinüs benzerliğiyle film tabanlı işbirlikçi filtreleme. | Popüler filmlerde çalışır, ama yoğun film × kullanıcı matrisi 26 milyon oya ölçeklenmez. | 4. adımın gerekçesi |
| 3 | [sentence_bert_film_oneri_sistemi](sentence_bert_film_oneri_sistemi.ipynb) | Her film için bir "sinematik metin" (başlık, türler, yönetmen, ilk 3 oyuncu, konu) kurar ve `all-MiniLM-L6-v2` ile vektöre çevirir (mean pooling, L2 normalizasyon). Serbest metinle kavram aramasını da gösterir. | 45.346 × 384 vektör matrisi | `recommender.py` SBERT modeli |
| 4 | [svd_film_oneri_sistemi](svd_film_oneri_sistemi.ipynb) | Filtrelemeden sonra (en az 20 oy alan filmler, en az 10 oy veren kullanıcılar) tam seyrek oy matrisinde kesik SVD. k = 10…100 karşılaştırılır, k = 50 film faktörleri saklanır. | 25.669.400 oy · 233.903 kullanıcı × 16.685 film | `recommender.py` SVD modeli |
| 5 | [hibrit_film_oneri_sistemi](hibrit_film_oneri_sistemi.ipynb) | Sinyalleri hazır modlarla (dengeli, konu, izleyici, puan odaklı), soğuk başlangıç desteğiyle ve en az oy filtresiyle tek skorda birleştirir. | *Inception* → The Dark Knight, Interstellar, Source Code, The Matrix… | `recommender.py` `get_recommendations` |

Hibrit skor (5. not defteri ve API):

```text
skor = 0,15 · Jaccard(türler) + 0,85 · ( w_sbert · benzerlik_SBERT + w_svd · benzerlik_SVD + w_kalite · ağırlıklı_puan )
```

SVD vektörü olmayan (az oy almış) filmlerde SVD payı SBERT'e aktarılır; böylece her film için öneri üretilir.

### Çalıştırma

Not defterleri veriyi ilk hücrelerindeki mutlak `BASE_PATH` / `BASE_DIR` yolundan okur. Başka bir bilgisayarda çalıştırmak için bu değişkeni kendi `dataset/` klasörünüze yöneltin; veri ve MiniLM modeli için [docs/DATA_SETUP.md](../docs/DATA_SETUP.md) adımlarını izleyin. 3. not defteri PyTorch ve Transformers gerektirir (`requirements-models.txt`); GPU isteğe bağlıdır. Not defterleri kendi dosya adlarını yazar (örneğin `sbert_movie_embeddings.npy`); uygulama ise doğrulanmış önbelleğini `python recommender.py --rebuild` ile kurar.

### Bilinen sınır: SVD hata tablosu

4. not defteri k = 50 için RMSE ≈ 2,62 bildirir. Bu sayı öneri kalitesini ölçmez: seyrek matris eksik oyları sıfır olarak tutar ve ortalaması çıkarılmamıştır, bu yüzden yeniden kurulan puanlar 0'a doğru çekilir. Bu veride her oya genel ortalamayı (3,53) tahmin etmek RMSE ≈ 1,07 verir. Uygulama puan tahmini yapmaz; filmleri normalleştirilmiş SVD faktörlerinin kosinüs benzerliğiyle karşılaştırır ve bu sapma o karşılaştırmayı belirlemez. Doğru bir puan değerlendirmesi (ortalaması çıkarılmış SVD ya da ayrılmış oylarla Precision@K gibi bir sıralama ölçütü) ileriki iştir.

### Kaynaklar

- Rounak Banik, [Movie Recommender Systems](https://www.kaggle.com/code/rounakbanik/movie-recommender-systems) (Kaggle): veri seti ve IMDb tarzı ağırlıklı puan fikri.
- [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) (Apache-2.0).
