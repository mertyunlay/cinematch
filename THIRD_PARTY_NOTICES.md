# Harici kaynaklar ve lisans kapsamı

Depodaki MIT lisansı yalnızca özgün CineMatch kodu ve belgelerine uygulanır. Ham/işlenmiş film ve oy verileri, yerel model ağırlıkları, üretilen vektörler, afişler ve servis önbellekleri kaynak dağıtımına dahil değildir. Bu dosyaları kullanmak veya yeniden dağıtmak için kendi kaynaklarının koşullarını inceleyin.

| Kaynak | Kullanım ve sınır |
| --- | --- |
| [The Movies Dataset — Rounak Banik / Kaggle](https://www.kaggle.com/datasets/rounakbanik/the-movies-dataset) | `movies_metadata.csv`, `credits.csv`, `keywords.csv`, `links.csv`, `ratings.csv` ve küçük sürümlerin adları bu dağıtımla örtüşür. Mevcut yerel kopyaların tam sürümü, indirme tarihi ve dosya kökeni bağımsız olarak doğrulanmış değildir. Dosya adlarının eşleşmesi bir lisans kanıtı değildir; burada veri için lisans iddia edilmez. |
| [MovieLens — GroupLens](https://grouplens.org/datasets/movielens/) | Oy ve bağlantı verileriyle ilgili asıl dağıtımın README/kullanım koşullarını okuyun. Dağıtımlar yeniden dağıtımı sınırlayabilir; MIT bu verileri yeniden lisanslamaz veya kamuya açma izni vermez. MovieLens sürümlerinin film kimlikleri ve kapsamları farklı olabilir. |
| [sentence-transformers/all-MiniLM-L6-v2 — model kartı](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | SBERT vektörleri için kullanılan model. Üst kaynak model kartı Apache-2.0 belirtir. Model dosyaları depoda yoktur; indirdiğiniz sürümün lisans ve bildirimlerini koruyun. |
| [Movie Recommender Systems — Rounak Banik / Kaggle](https://www.kaggle.com/code/rounakbanik/movie-recommender-systems) | Araştırma not defterlerinde ve kalite skorunda kullanılan IMDb tarzı ağırlıklı puan fikrinin kaynağı; referans olarak belirtilir. |
| [OMDb API](https://www.omdbapi.com/) | İsteğe bağlı film ayrıntıları, puan ve afiş bağlantıları. API anahtarı kullanıcıya aittir. API/afiş içeriği MIT kapsamına girmez; sağlayıcının koşulları ve içerik sahiplerinin hakları geçerlidir. |

Bağımlılıklar kendi lisanslarını korur. Sabitlenmiş Python paketleri `requirements.lock` içindedir; dağıtım hazırlarken kurulu paketlerin lisans/bildirim dosyalarını ayrıca inceleyin. Bu belge eksiksiz bir üçüncü taraf lisans envanteri iddiası taşımaz.

Yeni bir veri/model kurulumu için kaynak URL'sini, dağıtım sürümünü/tarihini, lisans/README kopyasını, model revision kimliğini ve ham dosyaların SHA-256 değerlerini yerel olarak kaydedin. Adımlar [veri kurulum belgesindedir](docs/DATA_SETUP.md). Doğrulanmamış yerel dosyaların yeniden dağıtım hakkı olduğu varsayılmaz.
