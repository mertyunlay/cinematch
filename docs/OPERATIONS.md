# Çalıştırma ve yapılandırma ayrıntıları

Bu belge eski README'deki işletim ayrıntılarını toplar. Genel bakış için [README.tr.md](../README.tr.md) veya [README.md](../README.md) dosyasına bakın.

## Dosyalar ve ayarlar

| Konum / değişken | Amaç |
| --- | --- |
| `main.py`, `run.py` | HTTP API ve yerel sunucu |
| `recommender.py` | Model doğrulama, öneri ve açıkça başlatılan model üretimi |
| `preprocessing.py` | Ham CSV'lerden katalog oluşturma |
| `static/`, `templates/` | Web arayüzü |
| `notebooks/` | Çalıştırıldıkları hâliyle saklanan [araştırma not defterleri](../notebooks/README.md) |
| `scripts/prepare_release.py` | Yerel kaynak paketi ve gizli bilgi kontrolü |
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
- Modlar: `dengeli`, `konu_odakli`, `izleyici_odakli`, `imdb_odakli`, `sadece_sbert`, `sadece_svd`. `alpha` benzerlik/kalite dengesini belirler (varsayılan 0,85). Web arayüzü her modu kendi `alpha` değeriyle gönderir: dengeli 0,85, konu 0,90, izleyici 0,85, IMDb 0,60. API'yi `alpha` vermeden çağırırsanız kalite payı her modda aynı kalır; `imdb_odakli` için `alpha=0.6` gönderin.
- Skorun %15'i Jaccard tür benzerliğidir; diğer %85 seçilen SBERT/SVD/kalite dengesidir. SVD bulunmayan hedefte payı SBERT'e aktarılır. Yanıttaki meta alanları gerçek ağırlıkları gösterir.
- `min_votes` kesin filtredir; yeterli aday yoksa az veya boş sonuç döner. `meta.returned_count` gerçek sayıdır.
- `GET /api/movie?movie_id=9320&lang=en`: seçilen filmin ayrıntıları.
- `GET /api/popular?limit=20&offset=0&lang=tr`: 4–30 kayıtlık sayfalama.
- `GET /api/health`: model hazırsa `200/healthy`, hazır değilse `503/degraded`.

`lang` yalnızca `tr` veya `en` kabul eder. İngilizce yanıt çeviri servisini beklemez. Türkçe çeviri hizmetine erişilemezse katalog özeti kullanılır. Katalog kapsamı, eksik özet/türler ve SVD kapsamı veri sınırlarıdır. Testlerin geçmesi öneri kalitesinin ölçüldüğü anlamına gelmez; ayrılmış oylarla Precision@K/Recall@K değerlendirmesi ayrıca gerekir.

## Çalıştırma sınırları

Sunucu varsayılan olarak `127.0.0.1` üzerinde dinler. Her worker, istemci IP'si başına 60 saniyede 120 API isteği ve aynı anda en fazla 16 pahalı API isteği kabul eder. Sınırda `429` veya `503` ve `Retry-After` döner; sağlık kontrolü bu sınırlara tabi değildir. İnternete açık kurulum için TLS, proxy ve worker'lar arasında ortak hız sınırı ayrıca yapılandırılmalıdır. Uvicorn proxy başlıklarına varsayılan olarak güvenmez.

OMDb ve çeviri işlemleri sınırlı iş havuzları ve ağ bekleme bütçeleriyle çalışır; başarılı OMDb verisi 7 gün tazedir. JSON önbellekleri süreçler arası kilit ve atomik değiştirme kullanır. CSP ve host izinleri uygulanır; katalog metinleri HTML olarak yorumlanmaz.

Çeviri servisi `429` veya `5xx` döndürürse worker yeni çeviri isteklerini geçici olarak durdurur. `Retry-After` saniye veya HTTP tarihi olarak okunur; bekleme 1 saniye–1 saat aralığında tutulur. Başlık yoksa kota hatasında 60, servis hatasında 15 saniye beklenir. Süre sonunda yalnızca bir toparlanma isteği denenir; başarısız deneme 15 saniye daha bekler. Başarılı önbellek kayıtları kullanılmaya devam eder. Çeviri bulunmadığında özgün özet gösterilir ve Türkçe arayüzde bu belirtilir. Servis kotası veya OMDb anahtarının eksikliği uygulamanın öneri üretmesini engellemez.

Arama başlangıçta oluşturulan bir sözcük indeksiyle adayları daraltır; tam başlık önceliği, noktalama varyasyonları ve oy/popülerlik sırası korunur. `/docs` ve `/redoc` başarı nesnelerini, hata yanıtlarını ve HTML ana sayfasını tanımlayan şemaları gösterir.

Konu/yönetmen/tür bilgisi bulunmayan kayıtlar arayüzde boş bilgi uydurulmadan gösterilir. Eski katalog yeni filmleri içermez; güncelleme için kaynağından uygun veri edinip [veri/model kurulumundaki](DATA_SETUP.md) açık yeniden hazırlama adımlarını uygulayın. Katalog sırasını veya içeriğini mevcut vektörlerden bağımsız değiştirmeyin.

## Yerel paylaşım paketi

Kaynak dosyalarını, kişisel yolları ve temel gizli bilgi desenlerini yükleme yapmadan kontrol edin. `notebooks/` altındaki araştırma not defterleri çıktıları ve yazarın yerel veri yollarıyla birlikte, değiştirilmeden yayımlanır; gizli bilgi taraması onların hücre içeriklerini de okur.

```powershell
python -B scripts/prepare_release.py
python -B scripts/prepare_release.py --output dist/cinematch-source.zip
```

ZIP yalnızca izin verilen kaynak dosyalarını içerir; veri/model, `.env`, sanal ortam ve yerel ölçüm çıktıları dahil edilmez. Komut mevcut bir arşivin üzerine yazmaz. Bu temel tarama tüm gizli bilgi türlerini bulacağı garantisi değildir. GitHub'a otomatik bağlantı/commit/push/yükleme yapmaz.

İsteğe bağlı paket güvenlik taraması için `python -m pip install -r requirements-dev.txt`, ardından `python -B tests/audit_dependencies.py` kullanın. Bu son komut OSV'ye yalnızca paket adı/sürüm bilgisi gönderir. GitHub Actions yapılandırması Windows ve Linux'u hedefler; gerçek uzak CI sonucu ancak depo yüklendikten sonra oluşur.
