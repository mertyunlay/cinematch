import os
import re
import sys
import time
import json
import hashlib
import copy
import threading
from bisect import bisect_left
from email.utils import parsedate_to_datetime
from cache_store import AtomicJSONCache
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import requests
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import svds

current_dir = os.path.dirname(os.path.abspath(__file__))
BASE_DATA_DIR = os.path.abspath(os.environ.get("CINEMATCH_DATA_DIR", os.path.join(current_dir, "dataset")))

MOVIES_PATH = os.path.join(BASE_DATA_DIR, "cleaned_movies.csv")
RATINGS_PATH = os.path.join(BASE_DATA_DIR, "ratings.csv")
LINKS_PATH = os.path.join(BASE_DATA_DIR, "links.csv")
LOCAL_MODEL_DIR = os.path.abspath(os.environ.get("CINEMATCH_MODEL_DIR", os.path.join(BASE_DATA_DIR, "models", "all-MiniLM-L6-v2")))

CACHE_DIR = os.environ.get("CINEMATCH_CACHE_DIR", os.path.join(current_dir, "cache"))
MATRIX_CACHE_PATH = os.path.join(CACHE_DIR, "count_matrix.npz")
SBERT_CACHE_PATH = os.path.join(CACHE_DIR, "sbert_embeddings.npy")
SVD_CACHE_PATH = os.path.join(CACHE_DIR, "svd_features.npy")
SVD_INDEX_CACHE_PATH = os.path.join(CACHE_DIR, "svd_movie_index.csv")
TR_CACHE_PATH = os.path.join(CACHE_DIR, "tr_localization.json")
SBERT_METADATA_PATH = os.path.join(BASE_DATA_DIR, "sbert_movies_metadata.csv")
SVD_METADATA_PATH = os.path.join(BASE_DATA_DIR, "svd_movie_index.csv")
MODEL_MANIFEST_PATH = os.path.join(CACHE_DIR, "model_manifest.json")

# A single process-wide pool limits translation work across simultaneous requests.
_TRANSLATION_EXECUTOR = ThreadPoolExecutor(max_workers=5, thread_name_prefix="translate")
_TRANSLATION_SLOTS = threading.BoundedSemaphore(5)
TRANSLATION_BUDGET_SECONDS = 3.25


GENRE_TR_MAP = {
    "Action": "Aksiyon",
    "Adventure": "Macera",
    "Animation": "Animasyon",
    "Comedy": "Komedi",
    "Crime": "Suç",
    "Documentary": "Belgesel",
    "Drama": "Dram",
    "Family": "Aile",
    "Fantasy": "Fantastik",
    "Foreign": "Yabancı",
    "History": "Tarih",
    "Horror": "Korku",
    "Music": "Müzik",
    "Mystery": "Gizem",
    "Romance": "Romantik",
    "Science Fiction": "Bilim Kurgu",
    "Sci-Fi": "Bilim Kurgu",
    "TV Movie": "TV Filmi",
    "Thriller": "Gerilim",
    "War": "Savaş",
    "Western": "Vahşi Batı"
}

TR_MOVIE_TITLES = {
    "Esaretin Bedeli": "The Shawshank Redemption",
    "Başlangıç": "Inception",
    "Baba": "The Godfather",
    "Baba 2": "The Godfather: Part II",
    "Baba II": "The Godfather: Part II",
    "Baba 3": "The Godfather: Part III",
    "Baba III": "The Godfather: Part III",
    "Kara Şövalye": "The Dark Knight",
    "Kara Şövalye Yükseliyor": "The Dark Knight Rises",
    "Batman Başlıyor": "Batman Begins",
    "Yıldızlararası": "Interstellar",
    "Dövüş Kulübü": "Fight Club",
    "Ucuz Roman": "Pulp Fiction",
    "Zindan Adası": "Shutter Island",
    "Yeşil Yol": "The Green Mile",
    "Prestij": "The Prestige",
    "Akıl Defteri": "Memento",
    "Köstebek": "The Departed",
    "Sıkı Dostlar": "GoodFellas",
    "Yaralı Yüz": "Scarface",
    "Yüzüklerin Efendisi": "The Lord of the Rings: The Fellowship of the Ring",
    "Yüzüklerin Efendisi: Yüzük Kardeşliği": "The Lord of the Rings: The Fellowship of the Ring",
    "Yüzüklerin Efendisi: İki Kule": "The Lord of the Rings: The Two Towers",
    "Yüzüklerin Efendisi: Kralın Dönüşü": "The Lord of the Rings: The Return of the King",
    "İyi, Kötü ve Çirkin": "The Good, the Bad and the Ugly",
    "Kuzuların Sessizliği": "The Silence of the Lambs",
    "Gladyatör": "Gladiator",
    "Aslan Kral": "The Lion King",
    "Geleceğe Dönüş": "Back to the Future",
    "Piyanist": "The Pianist",
    "Hayat Güzeldir": "Life Is Beautiful",
    "Sevginin Gücü": "Leon: The Professional",
    "Olağan Şüpheliler": "The Usual Suspects",
    "Yedi": "Se7en",
    "Can Dostum": "The Intouchables",
    "Dokunulmazlar": "The Intouchables",
    "Can Dostum (Good Will Hunting)": "Good Will Hunting",
    "Yukarı Bak": "Up",
    "Ruhların Kaçışı": "Spirited Away",
    "Ters Yüz": "Inside Out",
    "Oyuncak Hikayesi": "Toy Story",
    "Kayıp Balık Nemo": "Finding Nemo",
    "Buz Devri": "Ice Age",
    "Karayip Korsanları": "Pirates of the Caribbean: The Curse of the Black Pearl",
    "Yıldız Savaşları": "Star Wars",
    "Örümcek Adam": "Spider-Man",
    "Demir Adam": "Iron Man",
    "Yenilmezler": "The Avengers",
    "Soysuzlar Çetesi": "Inglourious Basterds",
    "Zincirsiz": "Django Unchained",
    "Para Avcısı": "The Wolf of Wall Street",
    "İhtiyarlara Yer Yok": "No Country for Old Men",
    "Guguk Kuşu": "One Flew Over the Cuckoo's Nest",
    "Cinnet": "The Shining",
    "Otomatik Portakal": "A Clockwork Orange",
    "Er Ryan'ı Kurtarmak": "Saving Private Ryan",
    "Cesur Yürek": "Braveheart",
    "Akıl Oyunları": "A Beautiful Mind",
    "Ölü Ozanlar Derneği": "Dead Poets Society",
    "Canavarlar Şirketi": "Monsters, Inc.",
    "İnanılmaz Aile": "The Incredibles",
    "Bıçak Sırtı": "Blade Runner",
    "Yaratık": "Alien",
    "Terminatör": "The Terminator",
    "Zor Ölüm": "Die Hard",
    "Kanlı Elmas": "Blood Diamond",
    "Başkalarının Hayatı": "The Lives of Others",
    "Diriliş": "The Revenant",
    "Marslı": "The Martian",
    "Geliş": "Arrival",
    "Azınlık Raporu": "Minority Report",
    "Sıkıysa Yakala": "Catch Me If You Can",
    "Kelebek Etkisi": "The Butterfly Effect",
    " Sihirbazlar Çetesi": "Now You See Me",
    "Ben Efsaneyim": "I Am Legend",
    "Büyük Budapeşte Oteli": "The Grand Budapest Hotel",
    "Enigma": "The Imitation Game",
    "Yapay Zeka": "A.I. Artificial Intelligence"
}


class HybridRecommender:
    def __init__(self, force_retrain=False):
        self.df = None
        self.count_matrix = None
        self.sbert_embeddings = None
        self.svd_features = None
        self.movie_to_svd = {}
        self.title_to_idx = {}
        self.exact_title_to_idx = {}
        self.id_to_idx = {}
        self._tr_lock = threading.RLock()
        self._translation_retry_at = 0.0
        self._translation_probe_running = False
        self.tr_title_to_idx = {}
        self.imdb_to_idx = {}
        self.tr_cache = {"plots": {}, "queries": {}}
        self.C = 5.62  # Genel katalog ortalama puanı
        self.m = 100   # Asgari oy barajı
        self._initialize(force_retrain=force_retrain)

    def _clean_names(self, x):
        if isinstance(x, str):
            return [i.strip().lower().replace(" ", "") for i in x.split(",") if i.strip()]
        return []

    def _clean_words(self, x):
        if isinstance(x, str):
            words = re.findall(r"\b\w+\b", x.lower())
            return [w for w in words if len(w) > 2]
        return []

    @staticmethod
    def _normalize_text(text):
        """Türkçe klavye uyumu için ı/i, ö/o, ü/u gibi harfleri normalize eder"""
        if not isinstance(text, str):
            return ""
        tr_map = str.maketrans({
            'I': 'i', 'İ': 'i', 'ı': 'i',
            'Ş': 's', 'ş': 's',
            'Ğ': 'g', 'ğ': 'g',
            'Ü': 'u', 'ü': 'u',
            'Ö': 'o', 'ö': 'o',
            'Ç': 'c', 'ç': 'c'
        })
        return text.translate(tr_map).lower().strip()

    @staticmethod
    def _normalize_spaced(text):
        """Tire, iki nokta, nokta vb. noktalama işaretlerini boşluğa çevirerek normalize eder ('X-Men' -> 'x men')"""
        base = HybridRecommender._normalize_text(text)
        if not base:
            return ""
        spaced = re.sub(r"[-–—·/:.,!?'’\"()&+]+", " ", base)
        return re.sub(r"\s+", " ", spaced).strip()

      

    @staticmethod
    def _normalize_compact(text):
        """Tire, kesme işareti ve noktaları birleştirerek normalize eder ('X-Men: Days' -> 'xmen days', 'Spider-Man' -> 'spiderman')"""
        base = HybridRecommender._normalize_text(text)
        if not base:
            return ""
        compact = re.sub(r"[-–—·.'’]+", "", base)
        compact = re.sub(r"[:/,!?\"()&+]+", " ", compact)
        return re.sub(r"\s+", " ", compact).strip()

    def _create_soup(self, row):
        cast = self._clean_names(row["cast"])[:7]
        director = self._clean_names(row["director"]) * 3
        genres = self._clean_names(row["genres"]) * 2
        keywords = self._clean_names(row["keywords"])[:15]
        overview = self._clean_words(row["overview"])[:20]
        return " ".join(genres + keywords + cast + director + overview)

    @staticmethod
    def _build_cinematic_soup(row):
        """Sentence-BERT için doğal dilde zengin sinematik paragraf oluşturur"""
        title = str(row["title"]).strip() if pd.notna(row["title"]) else "Unknown"
        genres = str(row["genres"]).strip() if pd.notna(row["genres"]) else ""
        director = str(row["director"]).strip() if pd.notna(row["director"]) else ""
        cast_list = str(row["cast"]).split(",")[:3] if pd.notna(row["cast"]) else []
        cast = ", ".join([c.strip() for c in cast_list if c.strip()])
        overview = str(row["overview"]).strip() if pd.notna(row["overview"]) else ""

        soup = f"{title}. "
        if genres:
            soup += f"Genres: {genres}. "
        if director:
            soup += f"Directed by {director}. "
        if cast:
            soup += f"Starring {cast}. "
        if overview:
            soup += f"Plot: {overview}"
        return soup

    def _weighted_rating(self, x):
        v = x["vote_count"]
        R = x["vote_average"]
        if v >= self.m:
            return (v / (v + self.m) * R) + (self.m / (v + self.m) * self.C)
        return self.C

    def _train_svd_model(self):
        """
        26 milyonluk ratings.csv verisinden sıfırdan SVD (k=50) modelini eğitir
        ve film gizli faktör matrisini cache dizinine kaydeder.
        """
        print("[*] SVD Modeli sıfırdan eğitiliyor (ratings.csv okunuyor)...")
        t_svd = time.time()

        dtypes = {"userId": "int32", "movieId": "int32", "rating": "float32"}
        ratings = pd.read_csv(
            RATINGS_PATH,
            usecols=["userId", "movieId", "rating"],
            dtype=dtypes
        )

        # Altın denge filtreleri: En az 20 film oyu, en az 10 kullanıcı oyu
        MIN_MOVIE_RATINGS = 20
        MIN_USER_RATINGS = 10

        movie_counts = ratings["movieId"].value_counts()
        valid_movies = movie_counts[movie_counts >= MIN_MOVIE_RATINGS].index

        user_counts = ratings["userId"].value_counts()
        valid_users = user_counts[user_counts >= MIN_USER_RATINGS].index

        ratings_clean = ratings[
            ratings["movieId"].isin(valid_movies) &
            ratings["userId"].isin(valid_users)
        ].copy()

        valid_catalog_mids = set(self.df["movieId_int"].unique())
        ratings_clean = ratings_clean[ratings_clean["movieId"].isin(valid_catalog_mids)]

        unique_users = ratings_clean["userId"].unique()
        unique_movies = ratings_clean["movieId"].unique()

        user_to_idx = {uid: i for i, uid in enumerate(unique_users)}
        movie_to_idx = {mid: i for i, mid in enumerate(unique_movies)}

        row_indices = ratings_clean["userId"].map(user_to_idx).values
        col_indices = ratings_clean["movieId"].map(movie_to_idx).values
        rating_values = ratings_clean["rating"].values

        user_movie_matrix = csr_matrix(
            (rating_values, (row_indices, col_indices)),
            shape=(len(unique_users), len(unique_movies)),
            dtype=np.float32
        )

        # Optimum k=50 Gizli Faktör Ayrıştırması
        OPTIMAL_K = 50
        print(f"    -> Seyrek matris kuruldu: {user_movie_matrix.shape}. SVD (k={OPTIMAL_K}) hesaplanıyor...")
        _, _, vt = svds(user_movie_matrix, k=OPTIMAL_K)

        movie_features = vt.T
        norms = np.linalg.norm(movie_features, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        movie_features_norm = (movie_features / norms).astype(np.float32)

        # Önbelleğe kaydet
        np.save(SVD_CACHE_PATH, movie_features_norm)
        svd_mapping_df = pd.DataFrame({
            "movieId": unique_movies,
            "svd_idx": [movie_to_idx[mid] for mid in unique_movies]
        }).sort_values(by="svd_idx").reset_index(drop=True)
        svd_mapping_df.to_csv(SVD_INDEX_CACHE_PATH, index=False)

        self.svd_features = movie_features_norm
        self.movie_to_svd = dict(zip(svd_mapping_df["movieId"].astype(int), svd_mapping_df["svd_idx"].astype(int)))
        print(f"[+] SVD eğitimi tamamlandı ve kaydedildi! ({round(time.time() - t_svd, 2)} sn, {movie_features_norm.shape[0]:,} film)")

    def _train_sbert_model(self):
        """
        Yerel all-MiniLM-L6-v2 modelini PyTorch CUDA (GPU) ile çalıştırarak
        45.346 filmin tamamı için 384 boyutlu semantik vektörleri sıfırdan üretir.
        """
        print("[*] Sentence-BERT Modeli sıfırdan eğitiliyor / vektörler çıkarılıyor...")
        t_sbert = time.time()

        # Mevcut Python ortamında torch ve transformers var mı kontrol et
        can_run_in_process = False
        try:
            import torch
            import torch.nn.functional as F
            from transformers import AutoTokenizer, AutoModel
            can_run_in_process = True
        except ImportError:
            can_run_in_process = False

        if can_run_in_process:
            device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
            print(f"    -> Aktif Cihaz: {device} ({torch.cuda.get_device_name(0) if device.type == 'cuda' else 'CPU'})")

            tokenizer = AutoTokenizer.from_pretrained(LOCAL_MODEL_DIR)
            model = AutoModel.from_pretrained(LOCAL_MODEL_DIR).to(device)
            model.eval()

            def mean_pooling(model_output, attention_mask):
                token_embeddings = model_output[0]
                input_mask_expanded = attention_mask.unsqueeze(-1).expand(token_embeddings.size()).float()
                return torch.sum(token_embeddings * input_mask_expanded, 1) / torch.clamp(input_mask_expanded.sum(1), min=1e-9)

            rich_texts = self.df.apply(self._build_cinematic_soup, axis=1).tolist()
            total_movies = len(rich_texts)
            BATCH_SIZE = 256
            all_embeddings = []

            for i in range(0, total_movies, BATCH_SIZE):
                batch_texts = rich_texts[i : i + BATCH_SIZE]
                encoded_input = tokenizer(
                    batch_texts,
                    padding=True,
                    truncation=True,
                    max_length=128,
                    return_tensors="pt"
                ).to(device)

                with torch.no_grad():
                    model_output = model(**encoded_input)
                    batch_vecs = mean_pooling(model_output, encoded_input["attention_mask"])
                    batch_vecs = F.normalize(batch_vecs, p=2, dim=1)
                    all_embeddings.append(batch_vecs.cpu().numpy())

                if (i // BATCH_SIZE) % 25 == 0 or (i + len(batch_texts)) == total_movies:
                    pct = min(100, round((i + len(batch_texts)) / total_movies * 100))
                    print(f"    -> SBERT İlerleme: %{pct} ({i + len(batch_texts):,} / {total_movies:,} film)")

            embeddings = np.vstack(all_embeddings).astype(np.float32)
            np.save(SBERT_CACHE_PATH, embeddings)
            self.sbert_embeddings = embeddings
            print(f"[+] Sentence-BERT eğitimi tamamlandı! ({round(time.time() - t_sbert, 2)} sn, Boyut: {embeddings.shape})")

        else:
            raise RuntimeError(
                "Model rebuild requires torch and transformers in the current Python environment. "
                "Install requirements-models.txt in a supported training environment; "
                "see docs/DATA_SETUP.md. No other interpreter is launched automatically."
            )

    def _initialize(self, force_retrain=False):
        t0 = time.time()
        print("[*] Film veri seti yükleniyor...")
        self.df = pd.read_csv(MOVIES_PATH, low_memory=False)

        # links.csv ile imdbId eşleştirmesi
        if os.path.exists(LINKS_PATH):
            try:
                links_df = pd.read_csv(LINKS_PATH)
                links_df = links_df.dropna(subset=["imdbId"])
                links_df["imdb_id"] = links_df["imdbId"].apply(lambda x: f"tt{int(x):07d}")

                self.df = self.df.merge(links_df[["movieId", "imdb_id"]], on="movieId", how="left")
                self.df = self.df.drop_duplicates(subset=["id"], keep="first").reset_index(drop=True)
            except Exception as e:
                print(f"[!] links.csv birleştirme uyarısı: {e}")

        if "imdb_id" not in self.df.columns:
            self.df["imdb_id"] = None
        else:
            self.df["imdb_id"] = self.df["imdb_id"].astype(object).where(pd.notna(self.df["imdb_id"]), None)

        self.df["title"] = self.df["title"].fillna("Unknown")
        self.df["overview"] = self.df["overview"].fillna("")
        self.df["movieId_int"] = self.df["movieId"].fillna(-1).astype(int)

        # IMDb Bayes Ağırlıklı Puanı hesapla
        self.C = self.df["vote_average"].mean()
        self.df["weighted_score"] = self.df.apply(self._weighted_rating, axis=1)
        self.df["norm_score"] = self.df["weighted_score"] / 10.0

        wr_min = self.df["weighted_score"].min()
        wr_max = self.df["weighted_score"].max()
        self.df["norm_wr"] = (self.df["weighted_score"] - wr_min) / (wr_max - wr_min) if wr_max > wr_min else 0.0
        self.df["clean_title"] = self.df["title"].astype(str).apply(self._normalize_text)
        self.df["spaced_title"] = self.df["title"].astype(str).apply(self._normalize_spaced)
        self.df["compact_title"] = self.df["title"].astype(str).apply(self._normalize_compact)
        self.df["search_titles"] = (
            self.df["clean_title"] + " | " + self.df["spaced_title"] + " | " + self.df["compact_title"]
        )
        self._build_search_index()

        # Başlık -> İndeks ve IMDb ID -> İndeks eşleşmesi (Yüksek oylu olanı önceliklendir)
        for idx, row in self.df.sort_values(by="vote_count", ascending=False).iterrows():
            self.exact_title_to_idx.setdefault(row["clean_title"], idx)
            self.id_to_idx.setdefault(int(row["id"]), idx)
            for col in ("clean_title", "spaced_title", "compact_title"):
                ct = row[col]
                if ct and ct not in self.title_to_idx:
                    self.title_to_idx[ct] = idx
            imid = row.get("imdb_id")
            if pd.notna(imid) and str(imid).startswith("tt") and imid not in self.imdb_to_idx:
                self.imdb_to_idx[str(imid)] = idx

        # Türkçe popüler film başlıklarını indekslere bağla (tireli, boşluklu ve bitişik varyasyonlarıyla)
        for tr_title, en_title in TR_MOVIE_TITLES.items():
            norm_en = self._normalize_text(en_title)
            if norm_en in self.title_to_idx:
                target_en_idx = self.title_to_idx[norm_en]
                for tr_var in (
                    self._normalize_text(tr_title),
                    self._normalize_spaced(tr_title),
                    self._normalize_compact(tr_title)
                ):
                    if tr_var and tr_var not in self.tr_title_to_idx:
                        self.tr_title_to_idx[tr_var] = target_en_idx

        # Matematiksel Tür Kesişimi (Jaccard Benzerliği) için tür kümelerini önceden hazırla
        self.genre_sets = [
            set([g.strip().lower() for g in str(g_str).split(",") if g.strip()])
            for g_str in self.df["genres"].fillna("")
        ]

        genre_names = sorted(set().union(*self.genre_sets))
        genre_columns = {name: i for i, name in enumerate(genre_names)}
        self.genre_matrix = np.zeros((len(self.df), len(genre_names)), dtype=np.float32)
        for i, genres in enumerate(self.genre_sets):
            for genre in genres:
                self.genre_matrix[i, genre_columns[genre]] = 1.0
        self.genre_counts = self.genre_matrix.sum(axis=1)

        self._popular_pool = self.df[self.df["vote_count"] >= 500].copy()
        votes = self._popular_pool["vote_count"].astype(float)
        ratings = self._popular_pool["vote_average"].astype(float)
        self._popular_pool["popular_rank_score"] = (votes * ratings + 3000.0 * self.C) / (votes + 3000.0)
        self._popular_pool = self._popular_pool.sort_values("popular_rank_score", ascending=False)

        os.makedirs(CACHE_DIR, exist_ok=True)
        self._load_tr_cache()
        if force_retrain:
            self._train_sbert_model()
            self._train_svd_model()
            # Preserve row identity for future explicit training runs.
            self.df[["id", "movieId"]].to_csv(os.path.join(CACHE_DIR, "sbert_movie_index.csv"), index=False)
        else:
            required = (SBERT_CACHE_PATH, SVD_CACHE_PATH, SVD_INDEX_CACHE_PATH)
            missing = [path for path in required if not os.path.isfile(path)]
            if missing:
                raise RuntimeError("Model cache missing: " + ", ".join(missing) + ". Restore the model files or explicitly use force_retrain=True.")
            try:
                self.sbert_embeddings = np.load(SBERT_CACHE_PATH, allow_pickle=False)
                self.svd_features = np.load(SVD_CACHE_PATH, allow_pickle=False)
            except (OSError, ValueError) as exc:
                raise RuntimeError("Model cache cannot be loaded; restore valid SBERT/SVD files.") from exc
        self._validate_model_cache(force_retrain=force_retrain)
        self.df["svd_idx"] = self.df["movieId_int"].map(self.movie_to_svd)


    @staticmethod
    def _validate_language(lang):
        if lang not in ("tr", "en"):
            raise ValueError("lang must be tr or en")

    @staticmethod
    def compute_weights(mode="dengeli", alpha=0.85, has_svd=True):
        presets = {
            "dengeli": (0.50, 0.35, 0.15),
            "konu_odakli": (0.75, 0.15, 0.10),
            "izleyici_odakli": (0.25, 0.60, 0.15),
            "imdb_odakli": (0.35, 0.25, 0.40),
            "sadece_sbert": (0.85, 0.00, 0.15),
            "sadece_svd": (0.00, 0.85, 0.15),
        }
        if mode not in presets:
            raise ValueError("Unknown recommendation mode")
        sbert, svd, imdb = presets[mode]
        if alpha is not None:
            if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not np.isfinite(alpha) or not 0 <= alpha <= 1:
                raise ValueError("alpha must be between 0 and 1")
            similarity = sbert + svd
            sbert, svd, imdb = alpha * sbert / similarity, alpha * svd / similarity, 1.0 - alpha
        if not has_svd:
            sbert, svd = sbert + svd, 0.0
        return {"sbert": .85 * sbert, "svd": .85 * svd, "imdb": .85 * imdb, "genre": .15}

    @staticmethod
    def _file_fingerprint(path):
        digest = hashlib.sha256()
        with open(path, "rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _validate_model_cache(self, force_retrain=False):
        """Bind matrix rows to catalog identities before accepting legacy caches."""
        if (self.sbert_embeddings.ndim != 2 or self.sbert_embeddings.shape != (len(self.df), 384)
                or not np.issubdtype(self.sbert_embeddings.dtype, np.floating)
                or not np.isfinite(self.sbert_embeddings).all()):
            raise RuntimeError("SBERT cache shape or finite values invalid; restore matching model files.")
        if (self.svd_features.ndim != 2 or self.svd_features.shape[1] != 50
                or not np.issubdtype(self.svd_features.dtype, np.floating)
                or not np.isfinite(self.svd_features).all()):
            raise RuntimeError("SVD cache shape or finite values invalid; restore matching model files.")
        try:
            mapping = pd.read_csv(SVD_INDEX_CACHE_PATH, usecols=["movieId", "svd_idx"])
            ids = mapping["movieId"].to_numpy()
            indices = mapping["svd_idx"].to_numpy()
            if (len(mapping) != len(self.svd_features) or mapping["movieId"].duplicated().any()
                    or not np.isfinite(ids).all() or not np.isfinite(indices).all()
                    or not np.equal(ids, np.floor(ids)).all()
                    or not np.array_equal(np.sort(indices), np.arange(len(mapping)))
                    or not set(ids).issubset(set(self.df["movieId_int"]))):
                raise ValueError("SVD index is not a unique contiguous catalog mapping")
            self.movie_to_svd = dict(zip(ids.astype(int), indices.astype(int)))
            trained_metadata = os.path.join(CACHE_DIR, "sbert_movie_index.csv")
            sbert_metadata = trained_metadata if os.path.isfile(trained_metadata) else SBERT_METADATA_PATH
            svd_reference = SVD_INDEX_CACHE_PATH if os.path.isfile(trained_metadata) else SVD_METADATA_PATH
            paths = {
                "catalog": MOVIES_PATH, "sbert": SBERT_CACHE_PATH, "svd": SVD_CACHE_PATH,
                "svd_index": SVD_INDEX_CACHE_PATH, "sbert_metadata": sbert_metadata,
                "svd_reference": svd_reference,
            }
            if os.path.isfile(LINKS_PATH):
                paths["links"] = LINKS_PATH
            fingerprints = {name: self._file_fingerprint(path) for name, path in paths.items()}
            manifest = AtomicJSONCache(MODEL_MANIFEST_PATH)
            validated_files = manifest.snapshot().get("validated_files")
            if validated_files == fingerprints:
                return
            if validated_files and not force_retrain:
                raise RuntimeError("SBERT/SVD model fingerprint changed; restore the validated catalog/model files or explicitly rebuild models.")
            metadata = pd.read_csv(sbert_metadata, usecols=["id", "movieId"])
            for column in ("id", "movieId"):
                left = pd.to_numeric(metadata[column], errors="raise").fillna(-1).to_numpy()
                right = pd.to_numeric(self.df[column], errors="raise").fillna(-1).to_numpy()
                if not np.array_equal(left, right):
                    raise RuntimeError("SBERT catalog identity/order mismatch; restore matching catalog and embeddings.")
            if not force_retrain:
                reference = pd.read_csv(svd_reference, usecols=["movieId", "svd_idx"])
                if not mapping.sort_values("svd_idx").reset_index(drop=True).equals(reference.sort_values("svd_idx").reset_index(drop=True)):
                    raise RuntimeError("SVD index identity/order mismatch with model metadata.")
            manifest.update("validated_files", fingerprints)
            manifest.flush()
        except RuntimeError:
            raise
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise RuntimeError("SBERT/SVD model metadata invalid or unavailable; restore matching model files.") from exc

    def get_movie_by_id(self, movie_id, lang="tr"):
        self._validate_language(lang)
        idx = self.id_to_idx.get(movie_id)
        if idx is None:
            return None
        row = self.df.loc[idx]
        genres = row["genres"] if pd.notna(row["genres"]) else ""
        translated_genres = self._translate_genres(genres)
        overview = row["overview"] if pd.notna(row["overview"]) else ""
        return {
            "id": int(row["id"]), "title": row["title"],
            "year": str(row["release_date"])[:4] if pd.notna(row["release_date"]) else "",
            "director": row["director"] if pd.notna(row["director"]) else "",
            "genres": genres if lang == "en" else translated_genres,
            "genres_en": genres, "genres_tr": translated_genres,
            "vote_average": round(float(row["vote_average"]), 1), "vote_count": int(row["vote_count"]),
            "overview": overview, "overview_en": overview,
            "imdb_id": self._safe_imdb_id(row.get("imdb_id")),
        }

    @staticmethod
    def _safe_imdb_id(val):
        if isinstance(val, str) and val.startswith("tt"):
            return val
        return None

    @staticmethod
    def _is_still_english(text):
        """Metnin içinde çevrilmemiş İngilizce cümle kalıp kalmadığını kontrol eder"""
        if not text or not isinstance(text, str):
            return False
        low = f" {text.lower()} "
        en_markers = [
            " the ", " and ", " with ", " his ", " her ", " from ", " into ",
            " when ", " who ", " their ", " across ", " must ", " after ",
            " during ", " while ", " against ", " between ", " through ",
            " without ", " before ", " fights ", " battle ", " future "
        ]
        hits = sum(1 for w in en_markers if w in low)
        return hits >= 2

    def _load_tr_cache(self):
        self._tr_store = AtomicJSONCache(TR_CACHE_PATH)
        data = self._tr_store.snapshot()
        plots = data.get("plots", {})
        queries = data.get("queries", {})
        self.tr_cache = {
            "plots": {key: value for key, value in plots.items()
                      if isinstance(value, str) and value.strip() and not self._is_still_english(value)} if isinstance(plots, dict) else {},
            "queries": queries if isinstance(queries, dict) else {},
        }
        self._tr_cache_snapshot = copy.deepcopy(self.tr_cache)
        # Invalid legacy entries are ignored in memory; read-only startup does not rewrite disk.

    def _save_tr_cache(self):
        with self._tr_lock:
            if self.tr_cache != self._tr_cache_snapshot:
                self._tr_store.replace(self.tr_cache)
            written = self._tr_store.flush()
            # A successful merge can include another process's entries. Retain
            # those leaves before comparing the next local snapshot.
            merged = self._tr_store.snapshot()
            plots = merged.get("plots", {})
            queries = merged.get("queries", {})
            self.tr_cache = {
                "plots": {key: value for key, value in plots.items()
                          if isinstance(value, str) and value.strip() and not self._is_still_english(value)} if isinstance(plots, dict) else {},
                "queries": queries if isinstance(queries, dict) else {},
            }
            self._tr_cache_snapshot = copy.deepcopy(self.tr_cache)
            return written

    def _cache_translation(self, namespace, key, value):
        with self._tr_lock:
            self.tr_cache[namespace][key] = value
            self._tr_store.update_path((namespace, key), value)

    @staticmethod
    def _translate_genres(genres_str):
        """Film türlerini (Action, Science Fiction vb.) Türkçeye çevirir"""
        if not genres_str or not isinstance(genres_str, str):
            return ""
        parts = [p.strip() for p in genres_str.split(",") if p.strip()]
        tr_parts = [GENRE_TR_MAP.get(p, p) for p in parts]
        return ", ".join(tr_parts)

    def _resolve_turkish_query_imdb(self, query):
        """
        Kullanıcının yazdığı Türkçe film adını (Örn: 'Esaretin Bedeli', 'Zindan Adası', 'Kelebek Etkisi')
        IMDb'nin resmi öneri servisi üzerinden IMDb ID'sine (tt...) çevirip veri setimizdeki indeksini bulur.
        """
        if not query or len(query.strip()) < 2:
            return []
        q_norm = self._normalize_text(query)

        if q_norm in self.tr_cache["queries"]:
            cached_tt_list = self.tr_cache["queries"][q_norm]
            return [self.imdb_to_idx[tt] for tt in cached_tt_list if tt in self.imdb_to_idx]

        try:
            url = f"https://v3.sg.media-imdb.com/suggestion/x/{requests.utils.quote(query.strip())}.json"
            headers = {
                "User-Agent": "Mozilla/5.0",
                "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"
            }
            resp = requests.get(url, headers=headers, timeout=2.0)
            if resp.status_code == 200:
                data = resp.json()
                tt_list = [
                    str(item.get("id"))
                    for item in data.get("d", [])
                    if str(item.get("id", "")).startswith("tt")
                ]
                if tt_list:
                    self._cache_translation("queries", q_norm, tt_list)
                    self._save_tr_cache()
                    return [self.imdb_to_idx[tt] for tt in tt_list if tt in self.imdb_to_idx]
        except Exception:
            pass
        return []

    def _translation_key(self, text, cache_key):
        return str(cache_key).strip() if cache_key and str(cache_key).strip().lower() not in ("none", "nan", "") else text[:80]

    def _defer_translation(self, response):
        """Honor provider backoff without persisting failed translations."""
        default = 60.0 if response.status_code == 429 else 15.0
        retry_after = getattr(response, 'headers', {}).get('Retry-After', '')
        try:
            delay = float(retry_after)
            if not np.isfinite(delay):
                delay = default
        except (ValueError, TypeError):
            try:
                delay = parsedate_to_datetime(retry_after).timestamp() - time.time()
            except (ValueError, TypeError, OverflowError):
                delay = default
        delay = max(1.0, min(delay, 3600.0))
        with self._tr_lock:
            self._translation_retry_at = max(self._translation_retry_at, time.monotonic() + delay)

    def _translate_text_tr_network(self, text, clean_key):
        with self._tr_lock:
            if time.monotonic() < self._translation_retry_at:
                return ""
            is_probe = bool(self._translation_retry_at)
            probe_deadline = self._translation_retry_at
            if is_probe:
                if self._translation_probe_running:
                    return ""
                self._translation_probe_running = True
        try:
            resp = requests.get(
                "https://translate.googleapis.com/translate_a/single",
                params={"client": "gtx", "sl": "en", "tl": "tr", "dt": "t", "q": text},
                headers={"User-Agent": "Mozilla/5.0"}, timeout=(0.8, 2.0)
            )
            if resp.status_code == 429 or 500 <= resp.status_code < 600:
                self._defer_translation(resp)
                return ""
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list) and data and isinstance(data[0], list) and data[0]:
                    segments = data[0]
                    # Reject incomplete/malformed translations rather than cache
                    # a partial plot or index into an unexpected provider object.
                    if not all(isinstance(part, list) and part and isinstance(part[0], str)
                               and part[0].strip() for part in segments):
                        return ""
                    translated = "".join(part[0] for part in segments).strip()
                    if translated and not self._is_still_english(translated):
                        self._cache_translation("plots", clean_key, translated)
                        with self._tr_lock:
                            if is_probe and self._translation_retry_at == probe_deadline:
                                self._translation_retry_at = 0.0
                        return translated
        except (requests.RequestException, ValueError, TypeError, IndexError):
            pass
        finally:
            with self._tr_lock:
                if is_probe:
                    if self._translation_retry_at == probe_deadline:
                        self._translation_retry_at = time.monotonic() + 15.0
                    self._translation_probe_running = False
        return ""

    def _run_admitted_translation(self, text, clean_key):
        try:
            return self._translate_text_tr_network(text, clean_key)
        finally:
            _TRANSLATION_SLOTS.release()

    def translate_text_tr(self, text, cache_key=None):
        """Translate within global admission limits; return English on failure."""
        if not text or not isinstance(text, str) or not text.strip() or text.strip() == "N/A":
            return ""
        clean_key = self._translation_key(text, cache_key)
        cached = self.tr_cache["plots"].get(clean_key)
        if cached and not self._is_still_english(cached):
            return cached
        if not _TRANSLATION_SLOTS.acquire(blocking=False):
            return text
        return self._run_admitted_translation(text, clean_key) or text

    def localize_movies_tr(self, movies_list, translate_plots=True, lang="tr"):
        """Localize in input order with one deadline and process-wide admission.

        Late translation work only warms the cache; returned movie dictionaries
        are never modified after this method returns.
        """
        self._validate_language(lang)
        if not movies_list:
            return movies_list
        deadline = time.monotonic() + TRANSLATION_BUDGET_SECONDS
        movies = list(movies_list)
        is_en = lang == "en"
        pending = []
        for index, movie in enumerate(movies):
            genres_en = movie.get("genres_en") or movie.get("genres") or ""
            genres_tr = movie.get("genres_tr") or self._translate_genres(genres_en)
            movie.update(genres_en=genres_en, genres_tr=genres_tr, genres=genres_en if is_en else genres_tr)
            # OMDb may supply a fuller English plot than the catalog overview.
            candidates = [movie.get("overview_en")]
            if movie.get("plot") != movie.get("overview_tr"):
                candidates.append(movie.get("plot"))
            if not movie.get("overview_en"):
                candidates.append(movie.get("overview"))
            english = max((value for value in candidates if isinstance(value, str) and value != "N/A"), key=len, default="")
            safe_tt = self._safe_imdb_id(movie.get("imdb_id"))
            key = self._translation_key(english, safe_tt or movie.get("id") or movie.get("title"))
            translated = movie.get("overview_tr") or self.tr_cache["plots"].get(key, "")
            if translated == english or self._is_still_english(translated):
                translated = ""
            movie["overview_en"] = english
            movie["overview_tr"] = translated
            movie["overview"] = english if is_en else translated or english
            movie["plot"] = movie["overview"]
            if not is_en and translate_plots and english and not translated:
                pending.append((index, english, key))

        active = {}
        cursor = 0
        while cursor < len(pending) or active:
            if time.monotonic() >= deadline:
                break
            while cursor < len(pending) and time.monotonic() < deadline:
                if not _TRANSLATION_SLOTS.acquire(blocking=False):
                    break
                index, english, key = pending[cursor]
                cursor += 1
                try:
                    future = _TRANSLATION_EXECUTOR.submit(self._run_admitted_translation, english, key)
                except RuntimeError:
                    _TRANSLATION_SLOTS.release()
                    break
                active[future] = index
            if not active:
                break
            done, _ = wait(active, timeout=max(0, deadline - time.monotonic()), return_when=FIRST_COMPLETED)
            if not done:
                break
            for future in done:
                index = active.pop(future)
                try:
                    translated = future.result()
                except (requests.RequestException, ValueError, TypeError):
                    translated = ""
                if translated:
                    movies[index]["overview_tr"] = translated
                    movies[index]["overview"] = translated
                    movies[index]["plot"] = translated
        if not is_en:
            self._save_tr_cache()
        return movies

    def _build_search_index(self):
        """Index token starts once; keep the original regex as the final matcher."""
        self._search_postings = {}
        self._search_texts = self.df['search_titles'].tolist()
        for idx, text in enumerate(self._search_texts):
            for token in set(text.split()):
                self._search_postings.setdefault(token, set()).add(idx)
        self._search_words = sorted(self._search_postings)
        ranked = self.df.sort_values(['vote_count', 'popularity'], ascending=[False, False], kind='stable').index
        self._search_rank = {int(idx): rank for rank, idx in enumerate(ranked)}

    def _search_candidates(self, variants):
        candidates = set()
        for variant in variants:
            parts = variant.split(maxsplit=1)
            first = parts[0]
            if len(parts) > 1 or len(variant) < 3:
                candidates.update(self._search_postings.get(first, ()))
            else:
                cursor = bisect_left(self._search_words, first)
                while cursor < len(self._search_words) and self._search_words[cursor].startswith(first):
                    candidates.update(self._search_postings[self._search_words[cursor]])
                    cursor += 1
        return candidates

    def search_movies(self, query, limit=15, lang="tr"):
        """Arama kutusu için hızlı başlık oto-tamamlama (Tire/noktalama duyarsız; seçilen dile göre TR veya sadece EN destekler)"""
        self._validate_language(lang)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
            raise ValueError("limit must be between 1 and 50")
        if not query or len(query.strip()) < 2:
            return []
        q_raw = self._normalize_text(query)
        q_spaced = self._normalize_spaced(query)
        q_compact = self._normalize_compact(query)
        q_variants = list(dict.fromkeys([v for v in (q_raw, q_spaced, q_compact) if len(v) >= 2]))
        if not q_variants:
            return []
        is_tr = str(lang).lower() != "en"

        exact_idx = self.exact_title_to_idx.get(q_raw)
        matched_indices = [exact_idx] if exact_idx is not None else []

        # 1. Sadece TR dil modundaysa yerel Türkçe film adı sözlüğünde kelime başlangıcı eşleşenleri getir
        if is_tr:
            for qv in q_variants:
                if qv in self.tr_title_to_idx and self.tr_title_to_idx[qv] not in matched_indices:
                    matched_indices.append(self.tr_title_to_idx[qv])
            tr_patterns = [r"(?:^|\s)" + re.escape(qv) for qv in q_variants]
            word_prefix_re = re.compile("|".join(tr_patterns))
            for tr_norm, idx in self.tr_title_to_idx.items():
                if word_prefix_re.search(tr_norm) and idx not in matched_indices:
                    matched_indices.append(idx)

        # 2. İngilizce / Orijinal film adlarında tam ve kelime başlangıcı eşleşenler (x-men, x men, xmen dahil)
        for qv in q_variants:
            if qv in self.title_to_idx and self.title_to_idx[qv] not in matched_indices:
                matched_indices.append(self.title_to_idx[qv])

        regex_parts = [
            (r"(?:^|\s)" + re.escape(qv) if len(qv) >= 3 else r"(?:^|\s)" + re.escape(qv) + r"(?:\s|$)")
            for qv in q_variants
        ]
        combined_pattern = "|".join(regex_parts)
        pattern = re.compile(combined_pattern)
        en_indices = []
        for idx in sorted(self._search_candidates(q_variants), key=self._search_rank.__getitem__):
            if pattern.search(self._search_texts[idx]):
                en_indices.append(idx)
                if len(en_indices) >= limit:
                    break
        for idx in en_indices:
            if idx not in matched_indices:
                matched_indices.append(idx)

        if not matched_indices:
            return []

        final_rows = self.df.loc[matched_indices[:limit]]

        results = []
        for _, row in final_rows.iterrows():
            g_en = row["genres"] if pd.notna(row["genres"]) else ""
            g_tr = self._translate_genres(g_en)
            results.append({
                "id": int(row["id"]),
                "title": row["title"],
                "year": str(row["release_date"])[:4] if pd.notna(row["release_date"]) else "",
                "director": row["director"] if pd.notna(row["director"]) else "",
                "genres": g_tr,
                "genres_en": g_en,
                "genres_tr": g_tr,
                "vote_average": round(float(row["vote_average"]), 1),
                "vote_count": int(row["vote_count"]),
                "imdb_id": self._safe_imdb_id(row.get("imdb_id"))
            })
        return results

    def get_recommendations(self, title, top_n=10, alpha=0.85, mode="dengeli", min_votes=50, lang="tr", movie_id=None):
        """
        Sentence-BERT + SVD + IMDb Kalite Puanı ile hibrit öneri üretir.
        TR dilinde hem Türkçe hem İngilizce, EN dilinde yalnızca İngilizce/orijinal film isimleriyle arama yapılır.
        Tire/noktalama işaretlerine (x-men / xmen / x men) esnek, rastgele harf dizilerine (asdf) karşı korumalıdır.
        """
        self._validate_language(lang)
        self.compute_weights(mode, alpha, has_svd=True)
        if not isinstance(top_n, int) or isinstance(top_n, bool) or not 1 <= top_n <= 100:
            raise ValueError("top_n must be between 1 and 100")
        if not isinstance(min_votes, int) or isinstance(min_votes, bool) or min_votes < 0:
            raise ValueError("min_votes must be a nonnegative integer")
        q_raw = self._normalize_text(title)
        q_spaced = self._normalize_spaced(title)
        q_compact = self._normalize_compact(title)
        q_variants = list(dict.fromkeys([v for v in (q_raw, q_spaced, q_compact) if len(v) >= 2]))
        if not q_variants and movie_id is None:
            return None, None

        is_tr = str(lang).lower() != "en"
        if movie_id is not None:
            target_idx = self.id_to_idx.get(movie_id)
            if target_idx is None:
                return None, None
        else:
            target_idx = self.exact_title_to_idx.get(q_raw)
            if target_idx is None:
                for qv in q_variants:
                    if qv in self.title_to_idx:
                        target_idx = self.title_to_idx[qv]
                        break

        if is_tr and target_idx is None:
            for qv in q_variants:
                if qv in self.tr_title_to_idx:
                    target_idx = self.tr_title_to_idx[qv]
                    break

        if is_tr and target_idx is None and max(len(v) for v in q_variants) >= 4:
            # Türkçe başlık sözlüğünde sadece kelime başlangıcı eşleşmesi kontrolü
            tr_patterns = [r"(?:^|\s)" + re.escape(qv) for qv in q_variants if len(qv) >= 4]
            if tr_patterns:
                word_prefix_re = re.compile("|".join(tr_patterns))
                for tr_norm, idx in self.tr_title_to_idx.items():
                    if word_prefix_re.search(tr_norm):
                        target_idx = idx
                        break

        if target_idx is None:
            # 3 harf ve altındaki aramalarda tam kelime eşleşmesi, 4+ harfte kelime başlangıcı + en az 20 oy şartı
            regex_parts = [
                (r"(?:^|\s)" + re.escape(qv) + r"(?:\s|$)" if len(qv) <= 3 else r"(?:^|\s)" + re.escape(qv))
                for qv in q_variants
            ]
            combined_pattern = "|".join(regex_parts)
            match = self.df[
                (self.df["search_titles"].str.contains(combined_pattern, na=False, regex=True))
                & (self.df["vote_count"] >= 20)
            ]
            if match.empty:
                return None, None
            match = match.sort_values(by="vote_count", ascending=False)
            target_idx = match.index[0]

        target_row = self.df.loc[target_idx]
        target_svd_idx = target_row["svd_idx"]

        t_genres_en = target_row["genres"] if pd.notna(target_row["genres"]) else ""
        t_genres_tr = self._translate_genres(t_genres_en)
        target_info = {
            "id": int(target_row["id"]),
            "title": target_row["title"],
            "year": str(target_row["release_date"])[:4] if pd.notna(target_row["release_date"]) else "",
            "director": target_row["director"] if pd.notna(target_row["director"]) else "",
            "genres": t_genres_tr,
            "genres_en": t_genres_en,
            "genres_tr": t_genres_tr,
            "vote_average": round(float(target_row["vote_average"]), 1),
            "vote_count": int(target_row["vote_count"]),
            "overview": target_row["overview"] if pd.notna(target_row["overview"]) else "",
            "overview_en": target_row["overview"] if pd.notna(target_row["overview"]) else "",
            "imdb_id": self._safe_imdb_id(target_row.get("imdb_id"))
        }

        has_svd = pd.notna(target_svd_idx)
        weights = self.compute_weights(mode, alpha, has_svd)
        target_info["recommendation_weights"] = weights

        # 3. Sentence-BERT Kosinüs Benzerliği (Tüm 45.346 Film)
        sbert_sim_raw = np.dot(self.sbert_embeddings, self.sbert_embeddings[target_idx])
        sbert_norm = (sbert_sim_raw + 1.0) / 2.0

        # 4. SVD Kosinüs Benzerliği (16.685 Film + Soğuk Başlangıç Koruması)
        has_svd = pd.notna(target_svd_idx)
        svd_sim_arr = np.zeros(len(self.df), dtype=np.float32)

        if has_svd:
            t_sidx = int(target_svd_idx)
            svd_sim_raw = np.dot(self.svd_features, self.svd_features[t_sidx])
            valid_svd_mask = self.df["svd_idx"].notna()
            svd_indices = self.df.loc[valid_svd_mask, "svd_idx"].astype(int).values
            svd_sim_arr[valid_svd_mask] = (svd_sim_raw[svd_indices] + 1.0) / 2.0

        # 5. IMDb Normalize Kalite Skoru
        imdb_norm = self.df["norm_wr"].values

        # 6. Matematiksel Tür Kesişimi (Jaccard Benzerliği: |A ∩ B| / |A ∪ B|)
        intersection = self.genre_matrix @ self.genre_matrix[target_idx]
        union = self.genre_counts + self.genre_counts[target_idx] - intersection
        jaccard_arr = np.divide(intersection, union, out=np.zeros_like(intersection), where=union > 0)
        hybrid_scores = (
            weights["sbert"] * sbert_norm + weights["svd"] * svd_sim_arr
            + weights["imdb"] * imdb_norm + weights["genre"] * jaccard_arr
        )
        eligible = self.df["vote_count"].to_numpy() >= min_votes
        eligible[target_idx] = False
        candidates = np.flatnonzero(eligible)
        top_indices = candidates[np.argsort(-hybrid_scores[candidates], kind="stable")[:top_n]]

        results = []
        for idx in top_indices:
            row = self.df.iloc[idx]
            c_has_svd = bool(has_svd and pd.notna(row["svd_idx"]))
            sbert_pct = round(float(sbert_norm[idx]) * 100, 1)
            svd_pct = round(float(svd_sim_arr[idx]) * 100, 1) if c_has_svd else None
            hyb_pct = round(float(hybrid_scores[idx]) * 100, 1)

            r_genres_en = row["genres"] if pd.notna(row["genres"]) else ""
            r_genres_tr = self._translate_genres(r_genres_en)
            results.append({
                "id": int(row["id"]),
                "title": row["title"],
                "year": str(row["release_date"])[:4] if pd.notna(row["release_date"]) else "",
                "director": row["director"] if pd.notna(row["director"]) else "",
                "genres": r_genres_tr,
                "genres_en": r_genres_en,
                "genres_tr": r_genres_tr,
                "vote_average": round(float(row["vote_average"]), 1),
                "vote_count": int(row["vote_count"]),
                "overview": row["overview"] if pd.notna(row["overview"]) else "",
                "overview_en": row["overview"] if pd.notna(row["overview"]) else "",
                "sbert_score": sbert_pct,
                "svd_score": svd_pct,
                "similarity": sbert_pct,
                "hybrid_score": hyb_pct,
                "imdb_id": self._safe_imdb_id(row.get("imdb_id"))
            })

        return target_info, results

    def get_popular_movies(self, limit=10, offset=0):
        """Ana sayfa için en beğenilen popüler filmler (İlk 100 otomatik kaydırma, 100 sonrası butonlu)"""
        popular_pool = self._popular_pool
        total_count = len(popular_pool)
        top_movies = popular_pool.iloc[offset : offset + limit]
        results = []
        for _, row in top_movies.iterrows():
            p_genres_en = row["genres"] if pd.notna(row["genres"]) else ""
            p_genres_tr = self._translate_genres(p_genres_en)
            results.append({
                "id": int(row["id"]),
                "title": row["title"],
                "year": str(row["release_date"])[:4] if pd.notna(row["release_date"]) else "",
                "director": row["director"] if pd.notna(row["director"]) else "",
                "genres": p_genres_tr,
                "genres_en": p_genres_en,
                "genres_tr": p_genres_tr,
                "vote_average": round(float(row["vote_average"]), 1),
                "vote_count": int(row["vote_count"]),
                "overview": row["overview"] if pd.notna(row["overview"]) else "",
                "overview_en": row["overview"] if pd.notna(row["overview"]) else "",
                "imdb_id": self._safe_imdb_id(row.get("imdb_id"))
            })
        has_more = (offset + len(results)) < total_count
        return results, has_more, total_count


def main(argv=None):
    """Explicit offline model preparation; importing the app never trains models."""
    import argparse
    parser = argparse.ArgumentParser(description="CineMatch explicit model preparation")
    parser.add_argument('--rebuild', action='store_true',
                        help='Regenerate SBERT/SVD from local data and model files (resource intensive).')
    args = parser.parse_args(argv)
    if not args.rebuild:
        parser.error('Use --rebuild to prepare models; use run.py to start the web application.')
    try:
        HybridRecommender(force_retrain=True)
    except (RuntimeError, OSError, ValueError) as exc:
        parser.exit(1, f'Model preparation failed: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())


# Singleton instance (auto-loaded with TR/EN localization cache)
recommender = HybridRecommender()
