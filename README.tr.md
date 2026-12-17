# CineMatch: Hibrit Film Öneri Sistemi

[English](README.md) · **Türkçe**

[![Regresyon testleri](https://github.com/mertyunlay/cinematch/actions/workflows/tests.yml/badge.svg)](https://github.com/mertyunlay/cinematch/actions/workflows/tests.yml)
![Python 3.15](https://img.shields.io/badge/python-3.15-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Lisans: MIT](https://img.shields.io/badge/lisans-MIT-green)

Sevdiğiniz bir filmi seçin; CineMatch ona üç açıdan benzeyen filmleri bulur: hikâyenin ne anlattığı (Sentence-BERT), aynı izleyicilerin neleri beğendiği (26 milyon oy üzerinde SVD) ve her filmin ne kadar iyi puanlandığı. Türkçe/İngilizce web arayüzüne sahip bir FastAPI servisi olarak çalışır.

![Inception için öneriler](docs/images/recommendations-tr.jpg)

## Öne çıkanlar

- **45.346 film üzerinde hibrit sıralama:** anlamsal konu benzerliği, işbirlikçi filtreleme, oy sayısıyla ağırlıklandırılmış kalite puanı ve tür kesişimi tek skorda birleşir.
- **Önerisiz film kalmaz:** SVD için yeterli oyu olmayan filmlerde içerik benzerliği devreye girer; katalogdaki her film için öneri üretilir.
- **Çevrimdışı ölçüldü:** ayrılmış oylarla 5.000 MovieLens kullanıcısında varsayılan mod, kullanıcıların %19'una sonradan beğendikleri bir filmi öneriyor; bu, rastgele önerinin 14 katı. [Sonuçlar ve ödünleşimler](docs/EVALUATION.tr.md).
- **Ayarlanabilir:** altı öneri modu ve benzerlik/kalite dengesi; hem arayüzde hem de OpenAPI belgeli, tipli REST API'de.
- **Güvenli çalışacak şekilde kurulu:** model dosyaları başlangıçta SHA-256 manifestiyle doğrulanır; sunucuda hız sınırı, nonce tabanlı içerik güvenliği politikası (CSP), izinli host denetimi ve sınırlı iş havuzları vardır. Önbellek dosyaları süreçler arası kilit ve atomik değiştirmeyle yazılır.
- **Testli:** sentetik verilerle çalışan 100'den fazla Python ve JavaScript regresyon testi; GitHub Actions ile Ubuntu ve Windows'ta çalışır.
- **Araştırma dahil:** [not defterleri](notebooks/README.md#türkçe) her modelin uygulamaya girmeden önce nasıl kurulup denendiğini gösterir.

## Nasıl çalışır?

```mermaid
flowchart LR
    M["The Movies Dataset<br/>künye, oyuncu, anahtar kelime"] --> P["preprocessing.py<br/>45.346 film"]
    R["MovieLens oyları<br/>26.024.289 oy"] --> S
    P --> B["Sentence-BERT<br/>all-MiniLM-L6-v2, 384 boyut"]
    P --> S["Kesik SVD, k = 50<br/>233.903 kullanıcı × 16.685 film"]
    P --> Q["Ağırlıklı puan<br/>ve tür kümeleri"]
    B --> H["Hibrit skorlayıcı"]
    S --> H
    Q --> H
    H --> A["FastAPI REST API"]
    O["OMDb API (isteğe bağlı)<br/>afiş, IMDb puanı"] -.-> A
    A --> U["Web arayüzü (TR / EN)"]
```

1. **İçerik (SBERT):** her film tek bir metne dönüşür: başlık, türler, yönetmen, ilk üç oyuncu ve konu. `all-MiniLM-L6-v2` bunu 384 boyutlu bir vektöre çevirir; benzer hikâyeler birbirine yakın düşer.
2. **İzleyici (SVD):** kullanıcı × film oy matrisi (en az 20 oy alan filmler, en az 10 oy veren kullanıcılar) kesik SVD ile ayrıştırılır. Aynı kişilerin beğendiği filmler benzer faktör vektörleri alır.
3. **Kalite:** IMDb tarzı ağırlıklı puan; 20 oyla 9,0 alan bir film, 20.000 oyla 8,5 alan filmi geçemez.
4. **Hibrit skor:**

```text
skor = 0,15 · Jaccard(türler) + 0,85 · ( w_sbert · benzerlik_SBERT + w_svd · benzerlik_SVD + w_kalite · ağırlıklı_puan )
```

Web arayüzündeki modların gerçek ağırlıkları:

| Mod | Konu (SBERT) | İzleyici (SVD) | Kalite | Tür |
| --- | ---: | ---: | ---: | ---: |
| Dengeli (`dengeli`) | %42,5 | %29,8 | %12,8 | %15 |
| Hikâye odaklı (`konu_odakli`) | %63,7 | %12,8 | %8,5 | %15 |
| İzleyici odaklı (`izleyici_odakli`) | %21,2 | %51,0 | %12,8 | %15 |
| Yüksek IMDb puanlı (`imdb_odakli`) | %29,8 | %21,2 | %34,0 | %15 |

API ayrıca `sadece_sbert` ve `sadece_svd` modlarını sunar. Her yanıt gerçekte kullandığı ağırlıkları bildirir.

## Değerlendirme

5.000 MovieLens kullanıcısı üzerinde çevrimdışı test: her kullanıcının en son %20'lik oyları ayrılır, SVD bu oylar olmadan yeniden eğitilir ve her yöntem kullanıcının son beğendiği filmden başlayarak 10 film önerir.

| Yöntem | İsabet oranı@10 | NDCG@10 | Kapsama |
| --- | ---: | ---: | ---: |
| Dengeli (`dengeli`, varsayılan) | 0,192 | 0,041 | %58,1 |
| Hikâye odaklı (`konu_odakli`) | 0,127 | 0,026 | %63,7 |
| Yüksek IMDb puanlı (`imdb_odakli`) | 0,214 | 0,044 | %28,8 |
| İzleyici odaklı (`izleyici_odakli`) | 0,234 | 0,053 | %56,8 |
| Yalnızca konu benzerliği (SBERT) | 0,048 | 0,010 | %72,7 |
| Yalnızca izleyici benzerliği (SVD) | 0,260 | 0,062 | %57,4 |
| En çok oy alan filmler (karşılaştırma) | 0,290 | 0,069 | %1,5 |
| Rastgele filmler (karşılaştırma) | 0,014 | 0,002 | %99,6 |

İsabet oranı@10, önerilen 10 filmden en az birine sonradan 4 ve üzeri puan veren kullanıcıların oranıdır; kapsama, önerilebilen filmlerden herhangi bir kullanıcıya önerilenlerin oranıdır. Her mod rastgele önerinin çok üstünde; SVD'ye en çok ağırlık veren İzleyici odaklı mod en yüksek, Hikâye odaklı mod en düşük puanı alıyor. Herkese en çok oy alan filmleri önermek en yüksek puanı alıyor ama kataloğun yalnızca %1,5'ini kullanıyor. Yöntem, tüm ölçütler ve sınırlar: [docs/EVALUATION.tr.md](docs/EVALUATION.tr.md).

## Ekran görüntüleri

| Ana sayfa | Film ayrıntısı |
| --- | --- |
| ![Ana sayfa](docs/images/home-tr.jpg) | ![Film ayrıntı penceresi](docs/images/detail-tr.jpg) |

## Kullanılan teknolojiler

Python 3.15 · FastAPI · Pydantic · Uvicorn · pandas · NumPy · SciPy (seyrek SVD) · scikit-learn · PyTorch ve Hugging Face Transformers (yalnızca çevrimdışı vektör üretimi) · saf JavaScript, HTML ve CSS · unittest ve Node test çalıştırıcısı · GitHub Actions.

## Kurulum

Depoda kod, testler ve not defterleri vardır. Veri setleri (yaklaşık 1 GB), model ağırlıkları ve üretilen vektörler **depoya dahil değildir**; veriyi indirip bunları bir kez üretmek için [docs/DATA_SETUP.md](docs/DATA_SETUP.md) adımlarını izleyin.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
# docs/DATA_SETUP.md uyarınca veri ve modelleri hazırlayın, sonra:
.\.venv\Scripts\python.exe run.py
```

macOS/Linux'ta Python yolu `.venv/bin/python` olur. Uygulama [127.0.0.1:8000](http://127.0.0.1:8000), API belgesi [127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) adresindedir. Afiş ve IMDb verisi isteğe bağlıdır: kendi [OMDb](https://www.omdbapi.com/) anahtarınızı `OMDB_API_KEY` ortam değişkenine verin. Anahtar olmadan da öneriler çalışır.

## API

| Uç nokta | Amaç |
| --- | --- |
| `GET /api/recommend?title=Inception&mode=dengeli&top_n=10&lang=tr` | Başlık veya `movie_id` ile öneri |
| `GET /api/search?q=matrix&limit=15` | Otomatik tamamlama sıralamalı başlık araması |
| `GET /api/movie?movie_id=27205` | Tek filmin ayrıntıları |
| `GET /api/popular?limit=20&offset=0` | Popüler ve yüksek puanlı filmler (sayfalı) |
| `GET /api/health` | `200 healthy` veya `503 degraded` |

Sınırlar, ortam değişkenleri ve önbellek davranışı [docs/OPERATIONS.md](docs/OPERATIONS.md) belgesindedir.

## Testler

```powershell
.\.venv\Scripts\python.exe -B test_api.py
node --test tests/frontend.test.cjs
```

Varsayılan test kurulumu küçük sentetik katalog ve vektörler üretir; gerçek veri veya API anahtarı gerekmez. Gerçek katalog kontrolü ve yerel yük testi için [docs/TESTING.md](docs/TESTING.md) belgesine bakın.

## Sınırlar

- Katalog 2017'de derlenmiş açık bir veri setinden gelir; daha yeni filmler yoktur.
- [Çevrimdışı değerlendirme](docs/EVALUATION.tr.md) MovieLens'teki geçmiş oyları kullanır: kullanıcıların sonradan hangi filmlere oy verdiğini ölçer, önerilerin seçilen filme ne kadar benzediğini ölçmez ve gerçek kullanıcılarla yapılmış bir test değildir. Not defterlerindeki SVD hata tablosunun bilinen bir sorunu var; [notebooks/README.md](notebooks/README.md#bilinen-sınır-svd-hata-tablosu) içinde açıklanıyor.
- Türkçe film özetleri ihtiyaç anında makine çevirisiyle üretilip önbelleğe alınır; çeviri alınamazsa özgün özet gösterilir.

## Lisans ve veri

Özgün kod [MIT lisanslıdır](LICENSE). Lisans veri setlerini, model ağırlıklarını, afişleri veya üçüncü taraf servis içeriğini kapsamaz. Kaynaklar ve koşulları [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) dosyasındadır.
