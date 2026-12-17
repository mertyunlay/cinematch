# Testler

Komutları proje kökünde, `requirements.lock` kurulmuş sanal ortamda çalıştırın:

```powershell
python -B test_api.py
node --test tests/frontend.test.cjs
node --check static/js/app.js
```

Python çalıştırıcısı `unittest` kullanır; pytest gerekmez. Varsayılan test kurulumu özgün, küçük ve sentetik katalog/vektör dosyaları oluşturur. Bunlar harici film/oy verilerinden kopyalanmaz ve bir ürün demo modu değildir. API testleri için açılan geçici klasörler test bitince temizlenir. Model/API tutarlılığı, doğrulama hataları, dış servis hata durumları, önbellek ve eşzamanlılık testleri gerçek model kalitesinden ayrı değerlendirilir.

## Gerçek katalogla yerel kontrol

Önce [veri/model kurulumunu](DATA_SETUP.md) tamamlayın. Sonra:

```powershell
$env:CINEMATCH_TEST_REAL_DATA = '1'
python -B test_api.py
Remove-Item Env:CINEMATCH_TEST_REAL_DATA
```

Gerekirse `CINEMATCH_DATA_DIR` ve `CINEMATCH_CACHE_DIR` ile aynı üretim setini gösterin. Bu kontrol özel veri dosyalarına ihtiyaç duyduğu için genel CI'ın parçası değildir. Öneri kalitesi ayrılmış kullanıcı oyları üzerinde `python -B scripts/evaluate.py` ile ayrıca ölçülür; yöntem ve sonuçlar [EVALUATION.tr.md](EVALUATION.tr.md) belgesindedir.

## CI ve ek kontroller

GitHub Actions iş akışı temiz bağımlılık kurulumunu, sentetik Python testlerini ve JavaScript kontrollerini çalıştırır. Gerçek veri, model ağırlığı veya harici API anahtarı gerektirmez. Notebook'ların tamamı CI'da çalıştırılmaz; araştırma ve model üretimi yüksek kaynak gerektirebilir.

Gerçek katalogla yerel yük testi `python -B tests/benchmark.py` komutudur. Yerel HTTP sunucusu açar ve dış servisleri kontrollü hata olarak taklit eder. Windows sandbox ortamında loopback/socketpair izni kısıtlanmışsa HTTP testleri uygun yerel ağ izni olan ortamda çalıştırılmalıdır.
