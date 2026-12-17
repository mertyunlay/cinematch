# CineMatch — Hibrit Film Öneri Sistemi

FastAPI ve Türkçe/İngilizce web arayüzüyle film önerileri. Sistem; Sentence-BERT konu benzerliğini, SVD izleyici benzerliğini, oy sayısıyla ağırlıklandırılmış katalog puanını ve tür kesişimini birleştirir. Katalog puanı gerçek zamanlı IMDb puanı değildir; OMDb puanı ayrıca gösterilir.

Kaynak kodu, araştırma not defterleri ve testler paylaşılabilir. Harici film/oy verileri, model ağırlıkları, üretilen vektörler, afişler ve yerel önbellekler depoya dahil değildir. **Yeni bir kopyanın gerçek film önerileri sunması için önce [veri ve model kurulumu](docs/DATA_SETUP.md) tamamlanmalıdır.**

## Kurulum

Komutları proje kökünde çalıştırın. Python uygulama için, Node.js yalnızca arayüz testleri için gereklidir. Doğrudan bağımlılıklar `requirements.txt`, sabitlenmiş çalışma ortamı `requirements.lock` içindedir. Temiz bağımlılık kurulumu Windows/Python 3.15 üzerinde kontrol edilmiştir; arayüz testlerinde Node.js 24 kullanılır.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
# Veri/model dosyalarını docs/DATA_SETUP.md uyarınca hazırlayın.
.\.venv\Scripts\python.exe run.py
```

macOS/Linux üzerinde Python yolu `.venv/bin/python` olur. Arayüz: [localhost:8000](http://127.0.0.1:8000); API belgesi: [localhost:8000/docs](http://127.0.0.1:8000/docs). Sunucu kendiliğinden veri indirmez veya büyük model üretimi başlatmaz. Gerekli model dosyaları eksik/uyumsuzsa sunucu açık bir başlangıç hatasıyla durur; çalışan süreçte model hazır değilse sağlık kontrolü `503/degraded` döner.

İsteğe bağlı OMDb erişimi için anahtarı ortam değişkeni olarak verin:

```powershell
$env:OMDB_API_KEY = '<kendi OMDb anahtarınız>'
.\.venv\Scripts\python.exe run.py
```

Anahtar yoksa yeni OMDb çağrısı yapılmaz. `.env.example` otomatik yüklenmez. Anahtar ve kişisel dosya yollarını depoya eklemeyin. Geçmişte paylaşılmış anahtarlar sağlayıcı tarafında yenilenmelidir.

## Dosyalar ve ayarlar

| Konum / değişken | Amaç |
| --- | --- |
| `main.py`, `run.py` | HTTP API ve yerel sunucu |
| `recommender.py` | Model doğrulama, öneri ve açıkça başlatılan model üretimi |
| `preprocessing.py` | Ham CSV'lerden katalog oluşturma |
| `static/`, `templates/` | Web arayüzü |
| `notebooks/` | Çıktıları temizlenmiş [araştırma örnekleri](notebooks/README.md) |
| `tests/` | Python ve JavaScript regresyon testleri |
| `CINEMATCH_DATA_DIR` | Veri dizini; varsayılan proje içindeki `dataset/` |
| `CINEMATCH_CACHE_DIR` | Model/JSON önbelleği; varsayılan proje içindeki `cache/` |
| `CINEMATCH_MODEL_DIR` | Yerel MiniLM dizini; varsayılan veri dizinindeki `models/all-MiniLM-L6-v2/` |
| `CINEMATCH_ALLOWED_ORIGINS` | Virgülle ayrılmış tam istemci origin'leri; varsayılan CORS kapalı |
| `CINEMATCH_ALLOWED_HOSTS` | Virgülle ayrılmış izin verilen host'lar |

Harici veri, model ve önbellek konumlarını mutlak yol olarak belirtin.

## API ve öneri davranışı

- `GET /api/search?q=matrix&limit=15&lang=tr`: sorgu en fazla 200 karakter, en fazla 50 sonuç.
- `GET /api/recommend?title=The%20Godfather&top_n=10&lang=tr`: başlıkla öneri. `movie_id`, seçilen katalog kimliğini sabitler ve tek başına da kullanılabilir.
- Modlar: `dengeli`, `konu_odakli`, `izleyici_odakli`, `imdb_odakli`, `sadece_sbert`, `sadece_svd`. `alpha` benzerlik/kalite dengesini belirler.
- Skorun %15'i Jaccard tür benzerliğidir; diğer %85 seçilen SBERT/SVD/kalite dengesidir. SVD bulunmayan hedefte payı SBERT'e aktarılır. Yanıttaki meta alanları gerçek ağırlıkları gösterir.
- `min_votes` kesin filtredir; yeterli aday yoksa az veya boş sonuç döner. `meta.returned_count` gerçek sayıdır.
- `GET /api/movie?movie_id=9320&lang=en`: seçilen filmin ayrıntıları.
- `GET /api/popular?limit=20&offset=0&lang=tr`: 4–30 kayıtlık sayfalama.
- `GET /api/health`: model hazırsa `200/healthy`, hazır değilse `503/degraded`.

`lang` yalnızca `tr` veya `en` kabul eder. İngilizce yanıt çeviri servisini beklemez. Türkçe çeviri hizmetine erişilemezse katalog özeti kullanılır. Katalog kapsamı, eksik özet/türler ve SVD kapsamı veri sınırlarıdır. Testlerin geçmesi öneri kalitesinin ölçüldüğü anlamına gelmez; ayrılmış oylarla Precision@K/Recall@K değerlendirmesi ayrıca gerekir.

## Testler

Python testleri standart kütüphanenin `unittest` çalıştırıcısını kullanır. Varsayılan testler gerçek veriye ihtiyaç duymayan özgün sentetik dosyalarla çalışır. [Test belgesi](docs/TESTING.md) gerçek katalog kontrolünü ve CI kapsamını açıklar.

```powershell
.\.venv\Scripts\python.exe -B test_api.py
node --test tests/frontend.test.cjs
node --check static/js/app.js
```

Gerçek katalogla yerel HTTP yük testi: `python -B tests/benchmark.py`. Dış servisler bu ölçümde kontrollü hata olarak taklit edilir; sonuçlar canlı dış servis performansını veya öneri kalitesini ölçmez.

## Çalıştırma sınırları

Sunucu varsayılan olarak `127.0.0.1` üzerinde dinler. Her worker, istemci IP'si başına 60 saniyede 120 API isteği ve aynı anda en fazla 16 pahalı API isteği kabul eder. Sınırda `429` veya `503` ve `Retry-After` döner; sağlık kontrolü bu sınırlara tabi değildir. İnternete açık kurulum için TLS, proxy ve worker'lar arasında ortak hız sınırı ayrıca yapılandırılmalıdır. Uvicorn proxy başlıklarına varsayılan olarak güvenmez.

OMDb ve çeviri işlemleri sınırlı iş havuzları ve ağ bekleme bütçeleriyle çalışır; başarılı OMDb verisi 7 gün tazedir. JSON önbellekleri süreçler arası kilit ve atomik değiştirme kullanır. CSP ve host izinleri uygulanır; katalog metinleri HTML olarak yorumlanmaz.

Çeviri servisi `429` veya `5xx` döndürürse worker yeni çeviri isteklerini geçici olarak durdurur. `Retry-After` saniye veya HTTP tarihi olarak okunur; bekleme 1 saniye–1 saat aralığında tutulur. Başlık yoksa kota hatasında 60, servis hatasında 15 saniye beklenir. Süre sonunda yalnızca bir toparlanma isteği denenir; başarısız deneme 15 saniye daha bekler. Başarılı önbellek kayıtları kullanılmaya devam eder. Çeviri bulunmadığında özgün özet gösterilir ve Türkçe arayüzde bu belirtilir. Servis kotası veya OMDb anahtarının eksikliği uygulamanın öneri üretmesini engellemez.

Arama başlangıçta oluşturulan bir sözcük indeksiyle adayları daraltır; tam başlık önceliği, noktalama varyasyonları ve oy/popülerlik sırası korunur. `/docs` ve `/redoc` başarı nesnelerini, hata yanıtlarını ve HTML ana sayfasını tanımlayan şemaları gösterir.

Konu/yönetmen/tür bilgisi bulunmayan kayıtlar arayüzde boş bilgi uydurulmadan gösterilir. Eski katalog yeni filmleri içermez; güncelleme için kaynağından uygun veri edinip [veri/model kurulumundaki](docs/DATA_SETUP.md) açık yeniden hazırlama adımlarını uygulayın. Katalog sırasını veya içeriğini mevcut vektörlerden bağımsız değiştirmeyin.

## Lisans ve kaynaklar

Özgün uygulama kodu [MIT lisanslıdır](LICENSE). Bu lisans harici veri setlerini, önceden eğitilmiş model ağırlıklarını, afişleri veya harici servis içeriğini kapsamaz. Kaynaklar, bilinen lisans sınırları ve doğrulanmamış veri kökeni bilgileri [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) içindedir. Verileri kendi kullanım koşullarına göre kaynağından edinin.

## Yerel paylaşım paketi

Kaynak dosyalarını, notebook çıktılarını, kişisel yolları ve temel gizli bilgi desenlerini yükleme yapmadan kontrol edin:

```powershell
python -B scripts/prepare_release.py
python -B scripts/prepare_release.py --output dist/cinematch-source.zip
```

ZIP yalnızca izin verilen kaynak dosyalarını içerir; veri/model, `.env`, sanal ortam ve yerel ölçüm çıktıları dahil edilmez. Komut mevcut bir arşivin üzerine yazmaz. Bu temel tarama tüm gizli bilgi türlerini bulacağı garantisi değildir. GitHub'a otomatik bağlantı/commit/push/yükleme yapmaz.

İsteğe bağlı paket güvenlik taraması için `python -m pip install -r requirements-dev.txt`, ardından `python -B tests/audit_dependencies.py` kullanın. Bu son komut OSV'ye yalnızca paket adı/sürüm bilgisi gönderir. GitHub Actions yapılandırması Windows ve Linux'u hedefler; gerçek uzak CI sonucu ancak depo yüklendikten sonra oluşur.
