# Veri ve model kurulumu

Kaynak dağıtımı gerçek katalog, oylar ve model dosyaları içermez. Uygulama bunları otomatik indirmez veya başlarken yeniden üretmez. Aşağıdaki işlemleri proje kökünde ve etkin sanal ortamda çalıştırın.

## 1. Kaynak veriyi edinin

[The Movies Dataset](https://www.kaggle.com/datasets/rounakbanik/the-movies-dataset) sayfasını ve indirdiğiniz dağıtımın kullanım koşullarını inceleyin. Gerekirse Kaggle hesabınızla kendiniz indirin; kimlik bilgilerini depoya eklemeyin. Yerel mevcut dosyaların tam upstream sürümü doğrulanmamıştır. [GroupLens/MovieLens](https://grouplens.org/datasets/movielens/) dağıtımlarının da kendi README ve yeniden dağıtım koşulları vardır. Farklı sürümleri kimlik ve şema doğrulaması yapmadan birleştirmeyin.

Şu dosyaları tek bir uyumlu dağıtımdan `dataset/` içine yerleştirin:

```text
dataset/
  movies_metadata.csv
  credits.csv
  keywords.csv
  links.csv
  ratings.csv
```

Ön işleme ilk dört dosyayı kullanır; SVD üretimi `ratings.csv` gerektirir. `ratings_small.csv` araştırma not defterlerinden biri içindir ve tam model üretiminde kendiliğinden onun yerine kullanılmaz. Temel şemalar: metadata için film `id` ve künyeler; credits için `id`, `cast`, `crew`; keywords için `id`, `keywords`; links için `movieId`, `tmdbId`, `imdbId`; ratings için `userId`, `movieId`, `rating`.

Kaynak URL'sini, indirme tarihini/sürümünü ve beraberindeki lisans/README dosyasını yerel olarak saklayın. Ham dosyaların SHA-256 değerlerini kaydedin:

```powershell
Get-FileHash dataset/movies_metadata.csv,dataset/credits.csv,dataset/keywords.csv,dataset/links.csv,dataset/ratings.csv -Algorithm SHA256
```

## 2. Temiz katalog üretin

```powershell
python preprocessing.py --data-dir dataset
```

Çıktı `dataset/cleaned_movies.csv` olur. Kimlik eşlemesi için `links.csv` dosyasını da saklayın. Veri dizinini değiştirmek için `--data-dir` veya `CINEMATCH_DATA_DIR` kullanın; açık CLI yolu önceliklidir.

## 3. Yerel MiniLM modelini hazırlayın

Hazır, eşleşen model önbelleğini kullanacaksanız bu adıma ve PyTorch/Transformers kurulumuna gerek yoktur. Yeni vektör üretimi için çalışma ortamınızla uyumlu PyTorch ve Transformers gerekir. PyTorch/CUDA seçimi donanımınıza ve Python sürümünüze bağlıdır; [resmî PyTorch yönergelerini](https://pytorch.org/get-started/locally/) ve [Transformers kurulum belgesini](https://huggingface.co/docs/transformers/installation) izleyin. Bunlar normal sunucu bağımlılıklarına dahil değildir. İsteğe bağlı üretim paketleri `requirements-models.txt` içinde listelenmiştir (`python -m pip install -r requirements-models.txt`); PyTorch/CUDA için önce resmî platform seçicisini kontrol edin. Bu isteğe bağlı küme runtime lock dosyası gibi bu hazırlıkta kurulup doğrulanmış değildir. Gerekirse model üretimi için ayrı, desteklenen Python sürümüne sahip bir ortam kullanın.

[all-MiniLM-L6-v2 model deposundaki](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) tokenizer, config ve PyTorch/safetensors ağırlıklarını içeren tam snapshot'ı edinin; tek başına ağırlık dosyası yeterli değildir. [Hugging Face indirme yönergelerindeki](https://huggingface.co/docs/huggingface_hub/guides/download) `huggingface_hub` kurulu bir model üretim ortamında örnek indirme:

```powershell
python -c "from huggingface_hub import snapshot_download; snapshot_download(repo_id='sentence-transformers/all-MiniLM-L6-v2', local_dir='dataset/models/all-MiniLM-L6-v2')"
```

Bu komut internet kullanır ve modeli yalnızca açıkça çalıştırıldığında indirir. Tekrarlanabilir kurulumda model revision/commit kimliğini kaydedin ve çağrıya `revision='<commit>'` ekleyin. Üst kaynak model lisansı Apache-2.0'dır; indirilen lisans ve bildirimleri koruyun. Farklı model konumu için `CINEMATCH_MODEL_DIR` kullanın.

## 4. Üretim önbelleğini açıkça oluşturun

```powershell
python recommender.py --rebuild
```

Bu işlem mevcut Python ortamını kullanır; `cleaned_movies.csv` ve `ratings.csv` üzerinden SBERT/SVD dosyalarını üretir. Tam oy dosyası büyük olabilir; yeterli disk/bellek ve uzun çalışma süresi planlayın. GPU isteğe bağlıdır; CPU üzerinde daha uzun sürebilir. İşlem mevcut model önbelleğini değiştirir; kullandığınız eşleşen seti gerekiyorsa önceden yedekleyin. Bu belge, tam katalog üzerinde model üretiminin bu hazırlık sırasında çalıştırıldığı iddiasında bulunmaz.

Üretilen çalışma seti:

```text
dataset/cleaned_movies.csv
dataset/links.csv
cache/sbert_embeddings.npy
cache/sbert_movie_index.csv
cache/svd_features.npy
cache/svd_movie_index.csv
cache/model_manifest.json
```

`CINEMATCH_DATA_DIR` ve `CINEMATCH_CACHE_DIR` farklı dizinleri gösterebilir; üretim ve sunucu için aynı değerleri kullanın. Dosyalar aynı katalog/model üretimine ait olmalıdır. Satır sırası, kimlik eşlemesi, boyutlar, sonlu değerler ve SHA-256 parmak izleri doğrulanır. Katalog veya vektörleri tek tek değiştirmeyin; uyumlu seti geri yükleyin ya da açıkça yeniden üretin. Manifesti silmek uyumsuz vektörleri düzeltmez.

Mevcut eski önbelleğin ilk doğrulaması `dataset/sbert_movies_metadata.csv` ve `dataset/svd_movie_index.csv` referanslarını kullanabilir. Bunlar eski dosyaların sırasını kanıtlayan referanslardır; rastgele CSV ile değiştirilmemelidir. Yeni CLI üretimi kendi `cache/sbert_movie_index.csv` eşlemesini oluşturur. Araştırma not defterleri farklı dosya adları ve metin temsilleri kullanabilir; çıktılarını doğrudan üretim önbelleğine kopyalamayın.

## 5. Başlatın ve kontrol edin

```powershell
python run.py
```

Başka bir terminalde:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

`status: healthy` ve `model_ready: true` beklenir. Gerekli dosyalar eksik veya uyumsuzsa sunucu başlamadan açık hata verir. `degraded`, zaten çalışan süreçte modelin hazır olmadığı durumu bildirir. Gerçek katalog olmadan [sentetik test kurulumu](TESTING.md) kullanılabilir; bu dosyalar üretim öneri modeli değildir.
