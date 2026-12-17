// ============================================================
// CineMatch AI - Frontend Application Logic (TR / EN Multi-Language)
// ============================================================

let currentTargetTitle = null;
let currentTargetId = null;
let modalReturnFocus = null;
let autocompleteIndex = -1;
let autocompleteMovies = [];
// Abort saves work; sequence checks also protect against already resolved responses.
const requests = {
  recommendation: { sequence: 0, controller: null },
  autocomplete: { sequence: 0, controller: null },
  popular: { sequence: 0, controller: null },
  modal: { sequence: 0, controller: null }
};
function cancelRequest(name) {
  const request = requests[name];
  request.sequence++;
  if (request.controller) request.controller.abort();
  request.controller = null;
}
function startRequest(name) {
  cancelRequest(name);
  const request = requests[name];
  request.controller = new AbortController();
  return { sequence: request.sequence, signal: request.controller.signal };
}
function isCurrentRequest(name, request) {
  return requests[name].sequence === request.sequence && !request.signal.aborted;
}
function movieId(movie) { return movie.id ?? movie.movie_id ?? null; }

let currentModalMovie = null;
let autocompleteTimeout = null;
let currentTopN = 10;
let currentMode = 'dengeli';
let countDebounce = null;
let currentLang = localStorage.getItem('cinematch_lang') || 'tr';

// Son yüklenen verileri dil değişiminde anında güncellemek için bellekte tutuyoruz
let lastTargetData = null;
let lastRecsData = null;
let lastRecsMeta = null;
let popularMoviesList = [];

// Popüler Filmler Sonsuz Kaydırma (İlk 100 Otomatik, Sonrası Butonlu) Değişkenleri
let popularOffset = 0;
let popularHasMore = true;
let popularLoading = false;
const POPULAR_BATCH_SIZE = 20;
const AUTO_SCROLL_LIMIT = 100;

// Çoklu Dil (TR / EN) Sözlüğü
const I18N = {
  tr: {
    navRecommend: 'Film Keşfet',
    navPopular: 'Popüler Filmler',
    heroTitle: 'Sıradaki Favori Filminizi <span class="gradient-text">Keşfedin</span>',
    heroSubtitle: 'Sevdiğiniz bir filmi yazın; konusuna, atmosferine ve izleyici beğenilerine göre size en uygun filmleri anında bulalım.',
    searchPlaceholder: 'Bir film adı yazın... (Örn: Inception, The Godfather)',
    searchBtn: 'Öneri Getir',
    loadingBtn: 'Yükleniyor...',
    quickTry: 'Hızlı Dene:',
    modeTitle: 'Öneri Tercihi:',
    countTitle: 'Önerilecek Film Sayısı:',
    countUnit: 'Film',
    customLabel: 'Özel:',
    searchedMovieBadge: 'Aranan Film',
    loadingText: 'Size en uygun filmler hazırlanıyor...',
    resultsSectionTitle: 'Sizin İçin Önerilen Filmler',
    popularSectionTitle: 'En Popüler ve Yüksek Puanlı Filmler',
    popularSubtitle: 'İzleyicilerden en yüksek puanı alan efsane yapımlar',
    popularLoadingMore: 'Daha fazla popüler film yükleniyor...',
    loadMorePopular: `Daha Fazla Göster (+${POPULAR_BATCH_SIZE} Film)`,
    directorLabel: 'Yönetmen:',
    genresLabel: 'Türler:',
    actorsLabel: 'Oyuncular:',
    modalRecommendBtn: 'Bu Filme Benzer Öner',
    modalCloseBtn: 'Kapat',
    cardRecommendBtn: 'Benzer Öner',
    unknown: 'Bilinmiyor',
    generalGenre: 'Genel',
    noOverview: 'Bu film için konu açıklaması bulunmamaktadır.',
    translationFallback: 'Türkçe çeviri bulunmadığından özgün özet gösteriliyor.',
    notFoundTitle: 'Film Bulunamadı',
    notFoundError: 'Aradığınız film kataloğumuzda bulunamadı.',
    modes: {
      dengeli: {
        alpha: 0.85,
        btn: 'Dengeli',
        title: 'Dengeli Öneri',
        desc: (n) => `Hikaye, izleyici beğenisi ve IMDb puanı dengesiyle seçilen en iyi ${n} film`
      },
      konu_odakli: {
        alpha: 0.90,
        btn: 'Hikaye Odaklı',
        title: 'Hikaye Odaklı',
        desc: (n) => `Konusu, kurgusu ve atmosferi en çok benzeyen en iyi ${n} film`
      },
      izleyici_odakli: {
        alpha: 0.85,
        btn: 'İzleyici Odaklı',
        title: 'İzleyici Odaklı',
        desc: (n) => `Bu filmi beğenen izleyicilerin en çok sevdiği en iyi ${n} film`
      },
      imdb_odakli: {
        alpha: 0.60,
        btn: 'Yüksek IMDb Puanlı',
        title: 'Yüksek IMDb Puanlı',
        desc: (n) => `Benzer filmler arasından IMDb puanı en yüksek en iyi ${n} film`
      }
    }
  },
  en: {
    navRecommend: 'Discover Movies',
    navPopular: 'Popular Movies',
    heroTitle: 'Discover Your Next <span class="gradient-text">Favorite Movie</span>',
    heroSubtitle: 'Type a movie you love; we will instantly find the best matching movies based on story, atmosphere, and audience taste.',
    searchPlaceholder: 'Type a movie title... (e.g. Inception, The Godfather)',
    searchBtn: 'Recommend',
    loadingBtn: 'Loading...',
    quickTry: 'Quick Try:',
    modeTitle: 'Recommendation Mode:',
    countTitle: 'Number of Movies:',
    countUnit: 'Movies',
    customLabel: 'Custom:',
    searchedMovieBadge: 'Selected Movie',
    loadingText: 'Finding the best movie recommendations for you...',
    resultsSectionTitle: 'Recommended Movies For You',
    popularSectionTitle: 'Most Popular & Top Rated Movies',
    popularSubtitle: 'Legendary movies highest rated by audiences',
    popularLoadingMore: 'Loading more popular movies...',
    loadMorePopular: `Load More (+${POPULAR_BATCH_SIZE} Movies)`,
    directorLabel: 'Director:',
    genresLabel: 'Genres:',
    actorsLabel: 'Cast:',
    modalRecommendBtn: 'Find Similar Movies',
    modalCloseBtn: 'Close',
    cardRecommendBtn: 'Find Similar',
    unknown: 'Unknown',
    generalGenre: 'General',
    noOverview: 'No plot overview available for this movie.',
    notFoundTitle: 'Movie Not Found',
    notFoundError: 'The movie you searched for was not found in our catalog.',
    modes: {
      dengeli: {
        alpha: 0.85,
        btn: 'Balanced',
        title: 'Balanced Mode',
        desc: (n) => `Top ${n} movies selected by balancing story, audience taste, and IMDb rating`
      },
      konu_odakli: {
        alpha: 0.90,
        btn: 'Story Focused',
        title: 'Story Focused',
        desc: (n) => `Top ${n} movies with the most similar plot, theme, and atmosphere`
      },
      izleyici_odakli: {
        alpha: 0.85,
        btn: 'Audience Focused',
        title: 'Audience Focused',
        desc: (n) => `Top ${n} movies most loved by audiences who enjoyed this film`
      },
      imdb_odakli: {
        alpha: 0.60,
        btn: 'Top IMDb Rated',
        title: 'Top IMDb Rated',
        desc: (n) => `Top ${n} highest IMDb-rated movies among similar titles`
      }
    }
  }
};

function t() {
  return I18N[currentLang] || I18N.tr;
}

function getMovieGenres(movie) {
  if (!movie) return '';
  if (currentLang === 'en') {
    return movie.genres_en || movie.genres || '';
  }
  return movie.genres_tr || movie.genres || '';
}

function summaryText(value) {
  return typeof value === 'string' && value.trim() !== 'N/A' ? value.trim() : '';
}
function getMovieOverview(movie) {
  if (!movie) return '';
  const candidates = currentLang === 'en'
    ? [movie.overview_en, movie.overview, movie.plot]
    : [movie.overview_tr, movie.plot, movie.overview];
  return candidates.map(summaryText).find(Boolean) || '';
}

// DOM Elements
const searchInput = document.getElementById('searchInput');
const searchBtn = document.getElementById('searchBtn');
const autocompleteDropdown = document.getElementById('autocompleteDropdown');
const modeLabel = document.getElementById('modeLabel');
const countLabel = document.getElementById('countLabel');
const customCountInput = document.getElementById('customCountInput');

const targetSection = document.getElementById('targetSection');
const resultsSection = document.getElementById('resultsSection');
const loadingState = document.getElementById('loadingState');
const popularSection = document.getElementById('popular-section') || document.getElementById('popularSection');
const moviesGrid = document.getElementById('moviesGrid');
const popularGrid = document.getElementById('popularGrid');

const movieModal = document.getElementById('movieModal');

// Default placeholder for missing posters
const FALLBACK_POSTER = "https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?w=500&auto=format&fit=crop&q=60";

function getHighResPoster(value) {
  try {
    const url = new URL(value);
    if (url.protocol !== 'https:' || url.username || url.password || url.port ||
        !['m.media-amazon.com', 'images-na.ssl-images-amazon.com', 'ia.media-imdb.com', 'images.unsplash.com'].includes(url.hostname)) return FALLBACK_POSTER;
    if (url.hostname === 'm.media-amazon.com' && url.pathname.includes('._V1_')) {
      return `${url.origin}${url.pathname.split('._V1_')[0]}._V1_SX800.jpg`;
    }
    return url.href;
  } catch { return FALLBACK_POSTER; }
}
function setPoster(image, poster, title = '') {
  image.alt = title;
  image.onerror = () => {
    image.onerror = null;
    if (image.src !== FALLBACK_POSTER) image.src = FALLBACK_POSTER;
  };
  image.src = getHighResPoster(poster);
}
function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}
function ratingFor(movie) {
  return movie.omdb_rating && movie.omdb_rating !== 'N/A' ? movie.omdb_rating : (movie.vote_average ?? t().unknown);
}

// ================= Initialization =================
document.addEventListener('DOMContentLoaded', () => {
  applyLanguageUI();
  loadPopularMovies(true);
  initPopularInfiniteScroll();

  // Navbar smooth scroll
  document.querySelectorAll('.nav-links a').forEach(link => {
    link.addEventListener('click', (e) => {
      const targetId = link.getAttribute('href');
      if (targetId && targetId.startsWith('#')) {
        e.preventDefault();
        const targetEl = document.querySelector(targetId);
        if (targetEl) {
          targetEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      }
    });
  });

  // Search input events
  searchBtn.addEventListener('click', () => {
    const val = searchInput.value.trim();
    if (val) triggerRecommendation(val, currentTargetId);
  });

  searchInput.addEventListener('keydown', handleSearchKeydown);

  searchInput.addEventListener('input', handleAutocompleteInput);

  // Close dropdown when clicked outside
  document.addEventListener('click', (e) => {
    if (!searchInput.contains(e.target) && !autocompleteDropdown.contains(e.target)) {
      closeAutocomplete();
    }
  });

  // Custom count input events
  if (customCountInput) {
    customCountInput.addEventListener('input', handleCustomCountInput);
    customCountInput.addEventListener('change', handleCustomCountCommit);
  }

  // Modal recommend button
  document.getElementById('modalRecommendBtn').addEventListener('click', () => {
    if (currentModalMovie && currentModalMovie.title) {
      const movie = currentModalMovie;
      closeModal();
      triggerRecommendation(movie.title, movieId(movie));
    }
  });
  document.querySelectorAll('.lang-btn').forEach(button => button.addEventListener('click', () => setLanguage(button.getAttribute('data-lang'))));
  document.querySelectorAll('.mode-btn').forEach(button => button.addEventListener('click', () => setRecommendMode(button.getAttribute('data-mode'))));
  document.querySelectorAll('.count-btn').forEach(button => button.addEventListener('click', () => setMovieCount(button.getAttribute('data-count'))));
  document.querySelectorAll('.tag-btn').forEach(button => button.addEventListener('click', () => quickSearch(button.textContent)));
  document.querySelector('.brand-logo')?.addEventListener('click', resetToHome);
  document.querySelector('.modal-close-btn')?.addEventListener('click', () => closeModal());
  document.getElementById('modalCloseBtnText').addEventListener('click', () => closeModal());
  document.querySelector('.toast-close-btn')?.addEventListener('click', hideToast);
  document.getElementById('loadMorePopularBtn').addEventListener('click', () => loadPopularMovies(false, true));
  movieModal.addEventListener('click', event => { if (event.target === movieModal) closeModal(); });
  document.addEventListener('keydown', handleModalKeydown);

});

// ================= Reset to Clean Home View =================
function resetToHome() {
  cancelRequest('recommendation');
  clearTimeout(countDebounce);
  showLoading(false);
  currentTargetId = null;
  currentTargetTitle = null;
  lastTargetData = null;
  lastRecsData = null;
  lastRecsMeta = null;

  // Öneri tercihini ("Dengeli") ve film sayısını (10 Film) varsayılan haline sıfırla
  setRecommendMode('dengeli');
  setMovieCount(10, false);

  if (searchInput) {
    searchInput.value = '';
  }
  closeAutocomplete();
  hideToast();

  closeModal();

  if (targetSection) {
    targetSection.classList.add('hidden');
  }
  if (resultsSection) {
    resultsSection.classList.add('hidden');
  }
  if (moviesGrid) {
    moviesGrid.innerHTML = '';
  }

  document.querySelectorAll('.nav-links a').forEach(link => {
    if (link.getAttribute('href') === '#search-section') {
      link.classList.add('active');
    } else {
      link.classList.remove('active');
    }
  });

  window.scrollTo({ top: 0, behavior: 'smooth' });

  loadPopularMovies(true);
}

// ================= Language Switcher (TR / EN) =================
function setLanguage(lang) {
  if (!['tr', 'en'].includes(lang) || currentLang === lang) return;
  currentLang = lang;
  localStorage.setItem('cinematch_lang', lang);
  clearTimeout(countDebounce);
  closeAutocomplete();
  hideToast();
  applyLanguageUI();
  if (currentTargetTitle) triggerRecommendation(currentTargetTitle, currentTargetId);
  else { cancelRequest('recommendation'); showLoading(false); }
  loadPopularMovies(true);
  if (currentModalMovie && !movieModal.classList.contains('hidden')) refreshModalLanguage();
}

async function refreshModalLanguage() {
  const movie = currentModalMovie;
  const id = movieId(movie);
  const request = startRequest('modal');
  if (id === null) return;
  try {
    const response = await fetch(`/api/movie?movie_id=${encodeURIComponent(id)}&lang=${currentLang}`, { signal: request.signal });
    if (!response.ok) throw new Error(t().notFoundError);
    const data = await response.json();
    if (!isCurrentRequest('modal', request) || !currentModalMovie || movieId(currentModalMovie) !== id) return;
    openModal(data.movie || data);
  } catch (error) {
    if (isCurrentRequest('modal', request)) showToast(error.message);
  }
}

function applyLanguageUI() {
  const dict = t();
  document.documentElement.lang = currentLang;

  // Dil butonları aktiflik durumu
  document.querySelectorAll('.lang-btn').forEach(btn => {
    if (btn.getAttribute('data-lang') === currentLang) {
      btn.classList.add('active');
    } else {
      btn.classList.remove('active');
    }
  });

  const setElText = (id, text) => {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  };
  const setElHTML = (id, html) => {
    const el = document.getElementById(id);
    if (el) el.innerHTML = html;
  };

  setElText('navRecommendText', dict.navRecommend);
  setElText('navPopularText', dict.navPopular);
  setElHTML('heroTitle', dict.heroTitle);
  setElText('heroSubtitle', dict.heroSubtitle);
  if (searchInput) searchInput.placeholder = dict.searchPlaceholder;
  setElText('searchBtnText', dict.searchBtn);
  setElText('quickTryLabel', dict.quickTry);
  setElText('modeTitleLabel', dict.modeTitle);

  // Mod butonları ve seçili mod etiketi
  setElText('modeBtnDengeli', dict.modes.dengeli.btn);
  setElText('modeBtnKonu', dict.modes.konu_odakli.btn);
  setElText('modeBtnIzleyici', dict.modes.izleyici_odakli.btn);
  setElText('modeBtnImdb', dict.modes.imdb_odakli.btn);

  const activeModeObj = dict.modes[currentMode] || dict.modes.dengeli;
  if (modeLabel) modeLabel.textContent = activeModeObj.title;

  // Film sayısı etiketleri
  setElText('countTitleLabel', dict.countTitle);
  if (countLabel) countLabel.textContent = `${currentTopN} ${dict.countUnit}`;
  setElText('customCountLabel', dict.customLabel);
  setElText('customCountUnit', dict.countUnit);
  document.querySelectorAll('.film-word').forEach(el => {
    el.textContent = dict.countUnit;
  });

  // Aranan film & yükleme & bölüm başlıkları
  setElText('searchedMovieLabel', dict.searchedMovieBadge);
  setElText('loadingText', dict.loadingText);
  setElHTML('resultsSectionTitle', dict.resultsSectionTitle);
  setElHTML('popularSectionTitle', dict.popularSectionTitle);
  setElText('popularSubtitle', dict.popularSubtitle);
  setElText('popularLoadingMoreText', dict.popularLoadingMore);
  setElText('loadMorePopularText', dict.loadMorePopular);

  // Modal etiketleri
  setElText('modalDirectorLabel', dict.directorLabel);
  setElText('modalGenresLabel', dict.genresLabel);
  setElText('modalActorsLabel', dict.actorsLabel);
  setElText('modalRecommendBtnText', dict.modalRecommendBtn);
  setElText('modalCloseBtnText', dict.modalCloseBtn);
}

// ================= Mode Selection =================
function setRecommendMode(mode) {
  const dict = t();
  if (!dict.modes[mode]) return;
  currentMode = mode;
  const preset = dict.modes[mode];

  if (modeLabel) {
    modeLabel.textContent = preset.title;
  }

  document.querySelectorAll('.mode-btn').forEach(btn => {
    if (btn.getAttribute('data-mode') === mode) {
      btn.classList.add('active');
    } else {
      btn.classList.remove('active');
    }
  });

  if (currentTargetTitle) {
    triggerRecommendation(currentTargetTitle, currentTargetId);
  }
}

// ================= Recommendation Fetcher =================
async function triggerRecommendation(title, selectedId = null) {
  if (!title) return;
  clearTimeout(countDebounce);
  const request = startRequest('recommendation');
  currentTargetTitle = title;
  currentTargetId = selectedId;
  searchInput.value = title;
  closeAutocomplete();
  hideToast();
  showLoading(true);
  const dict = t();
  const preset = dict.modes[currentMode] || dict.modes.dengeli;
  const query = new URLSearchParams({ title, mode: currentMode, alpha: preset.alpha, top_n: currentTopN, lang: currentLang });
  if (selectedId !== null && selectedId !== undefined) query.set('movie_id', selectedId);
  try {
    const response = await fetch(`/api/recommend?${query}`, { signal: request.signal });
    const data = await response.json();
    if (!isCurrentRequest('recommendation', request)) return;
    if (!response.ok) throw new Error(data.detail || dict.notFoundError);
    lastTargetData = data.target;
    currentTargetId = movieId(data.target);
    lastRecsData = data.recommendations;
    lastRecsMeta = data.meta;
    renderTargetMovie(data.target);
    renderRecommendations(data.recommendations, data.meta, true, request);
  } catch (error) {
    if (isCurrentRequest('recommendation', request)) showToast(error.message);
  } finally {
    if (isCurrentRequest('recommendation', request)) showLoading(false);
  }
}

// Quick Search from tags
function quickSearch(title) {
  triggerRecommendation(title);
}

// ================= Render Target Movie =================
function renderTargetMovie(target) {
  const dict = t();
  document.getElementById('targetTitle').textContent = target.title;
  document.getElementById('targetYear').textContent = target.year || dict.unknown;
  document.getElementById('targetDirector').textContent = target.director || dict.unknown;
  document.getElementById('targetGenres').textContent = getMovieGenres(target) || dict.generalGenre;
  const targetOverviewEl = document.getElementById('targetOverview');
  targetOverviewEl.textContent = getMovieOverview(target) || dict.noOverview;
  renderTranslationNotice('targetTranslationNotice', target);

  
  const rating = target.omdb_rating && target.omdb_rating !== 'N/A' ? target.omdb_rating : target.vote_average;
  document.getElementById('targetRatingBadge').textContent = `★ ${rating}`;
  
  const posterImg = document.getElementById('targetPoster');
  setPoster(posterImg, target.poster, target.title);

  if (target.actors) {
    document.getElementById('targetActors').textContent = target.actors;
    document.getElementById('targetActorsRow').classList.remove('hidden');
  } else {
    document.getElementById('targetActorsRow').classList.add('hidden');
  }

  targetSection.classList.remove('hidden');
}

// ================= Render Recommendations =================
function renderRecommendations(movies, meta, shouldScroll = true, request = null) {
  moviesGrid.innerHTML = '';

  const dict = t();
  const preset = dict.modes[currentMode] || dict.modes.dengeli;
  document.getElementById('resultsSubtitle').textContent = preset.desc(movies.length);

  movies.forEach(movie => {
    const card = createMovieCard(movie, true);
    moviesGrid.appendChild(card);
  });

  resultsSection.classList.remove('hidden');

  if (shouldScroll) {
    setTimeout(() => {
      if (request && !isCurrentRequest('recommendation', request)) return;
      const scrollTarget = (!targetSection.classList.contains('hidden')) ? targetSection : resultsSection;
      scrollTarget.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 60);
  }
}

// ================= Render Popular Movies (İlk 100 Otomatik Kaydırma, 100 Sonrası Butonlu) =================
async function loadPopularMovies(reset = true, isManualButton = false) {
  if (reset) {
    cancelRequest('popular');
    popularLoading = false;
    popularOffset = 0;
    popularHasMore = true;
    popularMoviesList = [];
    popularGrid.innerHTML = '';
  }

  // Otomatik kaydırmada 100 film sınırına ulaşıldıysa dur (buton tıklaması hariç)
  if (!reset && !isManualButton && popularOffset >= AUTO_SCROLL_LIMIT) {
    return;
  }

  if (popularLoading || !popularHasMore) return;
  popularLoading = true;
  const request = startRequest('popular');

  const dict = t();
  const loadingMoreEl = document.getElementById('popularLoadingMore');
  const loadMoreBtn = document.getElementById('loadMorePopularBtn');
  const loadMoreText = document.getElementById('loadMorePopularText');

  if (popularOffset < AUTO_SCROLL_LIMIT) {
    if (loadingMoreEl) loadingMoreEl.classList.remove('hidden');
    if (loadMoreBtn) loadMoreBtn.classList.add('hidden');
  } else {
    if (loadMoreBtn) loadMoreBtn.disabled = true;
    if (loadMoreText) loadMoreText.textContent = dict.loadingBtn;
  }

  try {
    const resp = await fetch(`/api/popular?limit=${POPULAR_BATCH_SIZE}&offset=${popularOffset}&lang=${currentLang}`, { signal: request.signal });
    if (!resp.ok) return;
    const data = await resp.json();
    if (!isCurrentRequest('popular', request)) return;

    data.results.forEach(movie => {
      popularMoviesList.push(movie);
      const card = createMovieCard(movie, false);
      popularGrid.appendChild(card);
    });

    popularOffset = data.next_offset !== undefined ? data.next_offset : (popularOffset + data.results.length);
    popularHasMore = data.has_more !== undefined ? data.has_more : false;

    // 100 filme ulaşıldığında ve hala daha fazla film varsa "Daha Fazla Göster" butonunu aç
    if (loadMoreBtn) {
      if (popularOffset >= AUTO_SCROLL_LIMIT && popularHasMore) {
        loadMoreBtn.classList.remove('hidden');
      } else {
        loadMoreBtn.classList.add('hidden');
      }
    }
  } catch (e) {
    if (isCurrentRequest('popular', request)) console.error('Popular movies:', e);
  } finally {
    if (!isCurrentRequest('popular', request)) return;
    popularLoading = false;
    if (loadingMoreEl) loadingMoreEl.classList.add('hidden');
    if (loadMoreBtn) loadMoreBtn.disabled = false;
    if (loadMoreText) loadMoreText.textContent = t().loadMorePopular;
  }
}

function initPopularInfiniteScroll() {
  const sentinel = document.getElementById('popularSentinel');
  if (sentinel && 'IntersectionObserver' in window) {
    const observer = new IntersectionObserver((entries) => {
      if (entries[0].isIntersecting && !popularLoading && popularHasMore && popularOffset < AUTO_SCROLL_LIMIT) {
        loadPopularMovies(false, false);
      }
    }, { rootMargin: '450px' });
    observer.observe(sentinel);
  }

  window.addEventListener('scroll', () => {
    if (popularLoading || !popularHasMore || popularOffset >= AUTO_SCROLL_LIMIT) return;
    const scrollBottom = window.innerHeight + window.scrollY;
    const docHeight = document.documentElement.offsetHeight;
    if (docHeight - scrollBottom < 500) {
      loadPopularMovies(false, false);
    }
  });
}

// ================= Movie Card Component =================
function createMovieCard(movie, showMatchBadge = false) {
  const card = element('div', 'movie-card');
  card.tabIndex = 0;
  card.setAttribute('aria-label', movie.title);
  const posterWrap = element('div', 'card-poster-wrap');
  const image = element('img', 'card-poster');
  image.loading = 'lazy';
  setPoster(image, movie.poster, movie.title);
  posterWrap.append(image, element('div', 'card-rating-badge', `★ ${ratingFor(movie)}`));
  const content = element('div', 'card-content');
  const title = element('h3', 'card-title', movie.title);
  title.title = movie.title;
  const genres = element('div', 'card-genres');
  String(getMovieGenres(movie)).split(',').filter(Boolean).slice(0, 2).forEach(genre => genres.appendChild(element('span', 'genre-pill', genre.trim())));
  const button = element('button', 'card-action-btn');
  button.type = 'button';
  button.append(element('i', 'fa-solid fa-wand-magic-sparkles'), element('span', '', ` ${t().cardRecommendBtn}`));
  button.addEventListener('click', event => { event.stopPropagation(); triggerRecommendation(movie.title, movieId(movie)); });
  content.append(title, element('p', 'card-director', `${movie.director || t().unknown} (${movie.year || ''})`), genres, button);
  card.append(posterWrap, content);
  card.addEventListener('click', () => openModal(movie));
  card.addEventListener('keydown', event => {
    if (event.target === card && ['Enter', ' '].includes(event.key)) { event.preventDefault(); openModal(movie); }
  });
  return card;
}

// ================= Auto-complete =================
function handleAutocompleteInput(event) {
  // Editing starts a new search intent, so an older response must not restore
  // the previous film identity or replace results after this input changes.
  cancelRequest('recommendation');
  clearTimeout(countDebounce);
  showLoading(false);
  hideToast();
  currentTargetId = null;
  closeAutocomplete();
  const query = event.target.value.trim();
  if (query.length < 2) return;
  const request = startRequest('autocomplete');
  autocompleteTimeout = setTimeout(async () => {
    try {
      const response = await fetch(`/api/search?q=${encodeURIComponent(query)}&lang=${currentLang}`, { signal: request.signal });
      if (!response.ok) return;
      const data = await response.json();
      if (isCurrentRequest('autocomplete', request) && searchInput.value.trim() === query) renderAutocomplete(data.results);
    } catch (error) {
      if (isCurrentRequest('autocomplete', request)) console.error(error);
    }
  }, 200);
}
function renderAutocomplete(results) {
  autocompleteDropdown.replaceChildren();
  autocompleteIndex = -1;
  autocompleteMovies = results || [];
  searchInput.removeAttribute('aria-activedescendant');
  if (!autocompleteMovies.length) { closeAutocomplete(); return; }
  autocompleteMovies.forEach((movie, index) => {
    const item = element('div', 'autocomplete-item');
    item.id = `autocomplete-option-${index}`;
    item.setAttribute('role', 'option');
    item.setAttribute('aria-selected', 'false');
    const left = element('div', 'auto-left');
    const wrap = element('div', 'auto-poster-wrap');
    const image = element('img', 'auto-poster');
    image.loading = 'lazy';
    setPoster(image, movie.poster, movie.title);
    wrap.appendChild(image);
    const details = element('div', 'auto-details');
    const title = element('div', 'auto-title', `${movie.title} `);
    title.appendChild(element('span', 'auto-year', `(${movie.year || t().unknown})`));
    details.append(title, element('div', 'auto-meta', `${movie.director || t().unknown} • ${getMovieGenres(movie)}`));
    left.append(wrap, details);
    item.append(left, element('div', 'auto-rating', `★ ${ratingFor(movie)}`));
    item.addEventListener('click', () => triggerRecommendation(movie.title, movieId(movie)));
    autocompleteDropdown.appendChild(item);
  });
  autocompleteDropdown.classList.remove('hidden');
  searchInput.setAttribute('aria-expanded', 'true');
}
function closeAutocomplete() {
  clearTimeout(autocompleteTimeout);
  cancelRequest('autocomplete');
  autocompleteMovies = [];
  autocompleteIndex = -1;
  autocompleteDropdown.classList.add('hidden');
  autocompleteDropdown.replaceChildren();
  searchInput.setAttribute('aria-expanded', 'false');
  searchInput.removeAttribute('aria-activedescendant');
}
function handleSearchKeydown(event) {
  if (event.key === 'Escape') { closeAutocomplete(); return; }
  if (['ArrowDown', 'ArrowUp'].includes(event.key) && autocompleteMovies.length) {
    event.preventDefault();
    autocompleteIndex = autocompleteIndex < 0
      ? (event.key === 'ArrowDown' ? 0 : autocompleteMovies.length - 1)
      : (autocompleteIndex + (event.key === 'ArrowDown' ? 1 : -1) + autocompleteMovies.length) % autocompleteMovies.length;
    Array.from(autocompleteDropdown.children).forEach((item, index) => {
      item.classList.toggle('active', index === autocompleteIndex);
      item.setAttribute('aria-selected', String(index === autocompleteIndex));
    });
    const selected = autocompleteDropdown.children[autocompleteIndex];
    searchInput.setAttribute('aria-activedescendant', selected.id);
    selected.scrollIntoView({ block: 'nearest' });
    return;
  }
  if (event.key === 'Enter') {
    event.preventDefault();
    const selected = autocompleteMovies[autocompleteIndex];
    if (selected) triggerRecommendation(selected.title, movieId(selected));
    else if (searchInput.value.trim()) triggerRecommendation(searchInput.value.trim(), currentTargetId);
  }
}

// ================= Movie Count Handlers =================
function setMovieCount(count, triggerSearch = true) {
  let val = parseInt(count, 10);
  if (isNaN(val) || val < 1) val = 1;
  if (val > 100) val = 100;

  currentTopN = val;
  if (countLabel) {
    countLabel.textContent = `${currentTopN} ${t().countUnit}`;
  }
  if (customCountInput && parseInt(customCountInput.value, 10) !== currentTopN) {
    customCountInput.value = currentTopN;
  }

  const buttons = document.querySelectorAll('.count-btn');
  buttons.forEach(btn => {
    const btnCount = parseInt(btn.getAttribute('data-count'), 10);
    if (btnCount === currentTopN) {
      btn.classList.add('active');
    } else {
      btn.classList.remove('active');
    }
  });

  if (triggerSearch && currentTargetTitle) {
    triggerRecommendation(currentTargetTitle, currentTargetId);
  }
}

function handleCustomCountInput(e) {
  const val = parseInt(e.target.value, 10);
  if (isNaN(val)) return;
  if (val >= 1 && val <= 100) {
    setMovieCount(val, false);
    if (currentTargetTitle) {
      clearTimeout(countDebounce);
      countDebounce = setTimeout(() => {
        triggerRecommendation(currentTargetTitle, currentTargetId);
      }, 400);
    }
  }
}

function handleCustomCountCommit(e) {
  clearTimeout(countDebounce);
  let val = parseInt(e.target.value, 10);
  if (isNaN(val) || val < 1) val = 1;
  if (val > 100) val = 100;
  e.target.value = val;
  setMovieCount(val, true);
}

// ================= Modal Handlers =================
function openModal(movie) {
  if (movieModal.classList.contains('hidden')) modalReturnFocus = document.activeElement;
  cancelRequest('modal');
  currentModalMovie = movie;
  const dict = t();
  document.getElementById('modalTitle').textContent = movie.title;
  document.getElementById('modalYear').textContent = movie.year || dict.unknown;
  
  const rating = movie.omdb_rating && movie.omdb_rating !== 'N/A' ? movie.omdb_rating : movie.vote_average;
  document.getElementById('modalRating').textContent = `★ ${rating}`;
  
  document.getElementById('modalDirector').textContent = movie.director || '-';
  document.getElementById('modalGenres').textContent = getMovieGenres(movie) || '-';
  const modalPlotEl = document.getElementById('modalPlot');
  modalPlotEl.textContent = getMovieOverview(movie) || dict.noOverview;
  renderTranslationNotice('modalTranslationNotice', movie);

  
  const modalImg = document.getElementById('modalPoster');
  setPoster(modalImg, movie.poster, movie.title);

  if (movie.actors) {
    document.getElementById('modalActors').textContent = movie.actors;
    document.getElementById('modalActorsGroup').classList.remove('hidden');
  } else {
    document.getElementById('modalActorsGroup').classList.add('hidden');
  }

  const breakdownEl = document.getElementById('modalMatchBreakdown');
  if (breakdownEl) {
    breakdownEl.classList.add('hidden');
  }

  const wasHidden = movieModal.classList.contains('hidden');
  movieModal.classList.remove('hidden');
  document.body.classList.add('modal-open');
  if (wasHidden) movieModal.querySelector('.modal-close-btn')?.focus();
}

function closeModal() {
  cancelRequest('modal');
  const wasOpen = !movieModal.classList.contains('hidden');
  movieModal.classList.add('hidden');
  document.body.classList.remove('modal-open');
  currentModalMovie = null;
  if (wasOpen) modalReturnFocus?.focus();
  modalReturnFocus = null;
}
function handleModalKeydown(event) {
  if (movieModal.classList.contains('hidden')) return;
  if (event.key === 'Escape') { event.preventDefault(); closeModal(); return; }
  if (event.key !== 'Tab') return;
  const controls = Array.from(movieModal.querySelectorAll('button, [href], input, select, textarea, [tabindex="0"]')).filter(control => !control.disabled);
  if (!controls.length) return;
  const first = controls[0];
  const last = controls[controls.length - 1];
  if (event.shiftKey && (document.activeElement === first || !movieModal.contains(document.activeElement))) { event.preventDefault(); last.focus(); }
  else if (!event.shiftKey && (document.activeElement === last || !movieModal.contains(document.activeElement))) { event.preventDefault(); first.focus(); }
}

// ================= UI Helpers =================
function renderTranslationNotice(id, movie) {
  const notice = document.getElementById(id);
  if (!notice) return;
  const show = currentLang === 'tr' && !summaryText(movie.overview_tr) && Boolean(getMovieOverview(movie));
  notice.textContent = show ? I18N.tr.translationFallback : '';
  notice.classList.toggle('hidden', !show);
}

let toastTimer = null;

function showToast(message) {
  const dict = t();
  const toastEl = document.getElementById('toastNotification');
  const titleEl = document.getElementById('toastTitle');
  const msgEl = document.getElementById('toastMessage');
  const progressEl = document.getElementById('toastProgress');
  const searchGroup = document.querySelector('.search-input-group');

  if (searchGroup) {
    searchGroup.classList.remove('search-shake');
    void searchGroup.offsetWidth;
    searchGroup.classList.add('search-shake');
    setTimeout(() => searchGroup.classList.remove('search-shake'), 450);
  }

  if (!toastEl) return;
  if (titleEl) titleEl.textContent = dict.notFoundTitle;
  if (msgEl) msgEl.textContent = message || dict.notFoundError;

  // Progress bar animasyonunu sıfırla
  if (progressEl) {
    progressEl.style.animation = 'none';
    void progressEl.offsetWidth;
    progressEl.style.animation = 'toastProgressAnim 4s linear forwards';
  }

  toastEl.classList.remove('hidden');

  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    hideToast();
  }, 4000);
}

function hideToast() {
  const toastEl = document.getElementById('toastNotification');
  if (toastEl) {
    toastEl.classList.add('hidden');
  }
  if (toastTimer) {
    clearTimeout(toastTimer);
    toastTimer = null;
  }
}

function showLoading(isLoading) {
  const dict = t();
  if (isLoading) {
    loadingState.classList.remove('hidden');
    if (searchBtn) {
      searchBtn.disabled = true;
      searchBtn.innerHTML = `<span id="searchBtnText">${dict.loadingBtn}</span> <i class="fa-solid fa-circle-notch fa-spin"></i>`;
    }
  } else {
    loadingState.classList.add('hidden');
    if (searchBtn) {
      searchBtn.disabled = false;
      searchBtn.innerHTML = `<span id="searchBtnText">${dict.searchBtn}</span> <i class="fa-solid fa-arrow-right"></i>`;
    }
  }
}
