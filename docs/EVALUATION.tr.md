# Çevrimdışı değerlendirme

[English](EVALUATION.md)

CineMatch'in önerileri, insanların sonradan neyi beğendiğini ne kadar iyi tahmin ediyor? Bu sayfa bunu MovieLens'te ayrılmış oylar üzerinde ölçer ve uygulamanın modlarını basit karşılaştırma yöntemleriyle kıyaslar.

```powershell
python -B scripts/evaluate.py --output evaluation.json
```

Komut [DATA_SETUP.md](DATA_SETUP.md) belgesindeki veri setine ve model önbelleğine ihtiyaç duyar; burada yaklaşık 4 dakika sürdü. Aşağıdaki sayılar varsayılan ayarlardan gelir: 5.000 kullanıcı, tohum 42, kullanıcı başına 10 öneri.

## Soru

Uygulama şu soruyu yanıtlar: "Bu filmi beğendim; sırada ne izlemeliyim?" Değerlendirme aynı soruyu MovieLens'in geçmiş kullanıcılarına sorar: kullanıcının beğendiği bir filmden başla, 10 film öner ve kullanıcının bunlardan kaçına sonradan 4 ve üzeri puan verdiğini say.

## Yöntem

1. En az 10 oyu olan kullanıcılar 42 tohumuyla karıştırılır. Başlangıç filmi ve en az bir ilgili filmi (ikisi de aşağıda tanımlı) olan ilk 5.000 kullanıcı değerlendirilir. Bunlara sahip olmayan kullanıcılar sıfır puanla sayılmaz, atlanır.
2. Her kullanıcının oyları zamana göre sıralanır; aynı zamandaki oylar film numarasına göre sıralanır. En son %20'lik kısım (yukarı yuvarlanarak) kullanıcının "geleceği" olarak ayrılır; kalanı "geçmişi"dir.
3. **Başlangıç filmi:** kullanıcının geçmişinde, katalogdaki bir filme verdiği en son 4,0 ve üzeri oy.
4. **Adaylar:** uygulamanın önerebildiği filmler (en az 50 TMDB oyu olan 9.141 film); başlangıç filmi ve kullanıcının geçmişte oy verdiği filmler hariç.
5. **İlgili filmler:** ayrılan oylardan aday filmlere verilmiş 4,0 ve üzeri olanlar; kullanıcı başına ortalama 10,5.
6. **SVD'ye sızıntı yok:** izleyici modeli, 26.024.289 oyun ayrılan 118.284'ü çıkarılarak, uygulamadaki filtreler ve k = 50 ile sıfırdan yeniden eğitilir. Uygulamayla gelen SVD önbelleği kullanılmaz. Sentence-BERT vektörleri oylardan değil, film metninden gelir.
7. Her yöntem aynı kullanıcılar için aynı adayları sıralar ve ilk 10'unu döndürür.

| Yöntem | Adayları neye göre sıralar |
| --- | --- |
| Web arayüzündeki dört mod | Uygulamanın kendi hibrit skoru (`scoring.py`); her modun arayüzde kullandığı ağırlıklar ve alfa ile |
| Yalnızca konu benzerliği (SBERT) | Başlangıç filmine Sentence-BERT kosinüs benzerliği |
| Yalnızca izleyici benzerliği (SVD) | Başlangıç filmine SVD kosinüs benzerliği; SVD faktörü olmayan filmler sona |
| En çok oy alan filmler (karşılaştırma) | Eğitimdeki oy sayısı; her kullanıcı neredeyse aynı listeyi alır |
| Rastgele filmler (karşılaştırma) | Tohumlu rastgele sıra |

Ölçütler scikit-learn ile hesaplanır ve kullanıcılar üzerinden ortalaması alınır:

- **Precision@10:** 10 öneri içindeki ilgili film sayısı bölü 10.
- **Recall@10:** 10 öneri içindeki ilgili film sayısı bölü kullanıcının tüm ilgili filmleri.
- **NDCG@10:** recall gibidir, ama 1. sıradaki ilgili film 10. sıradakinden daha çok sayılır.
- **İsabet oranı@10:** 10 önerisi içinde en az bir ilgili film bulunan kullanıcıların oranı.
- **Kapsama:** 5.000 kullanıcıdan herhangi birine önerilen farklı film sayısı bölü önerilebilen 9.141 film.

## Sonuçlar

| Yöntem | Precision@10 | Recall@10 | NDCG@10 | İsabet oranı@10 | Kapsama |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dengeli (`dengeli`) | 0,025 | 0,036 | 0,041 | 0,192 | %58,1 |
| Hikâye odaklı (`konu_odakli`) | 0,015 | 0,022 | 0,026 | 0,127 | %63,7 |
| İzleyici odaklı (`izleyici_odakli`) | 0,032 | 0,049 | 0,053 | 0,234 | %56,8 |
| Yüksek IMDb puanlı (`imdb_odakli`) | 0,029 | 0,038 | 0,044 | 0,214 | %28,8 |
| Yalnızca konu benzerliği (SBERT) | 0,005 | 0,009 | 0,010 | 0,048 | %72,7 |
| Yalnızca izleyici benzerliği (SVD) | 0,037 | 0,061 | 0,062 | 0,260 | %57,4 |
| En çok oy alan filmler (karşılaştırma) | 0,048 | 0,063 | 0,069 | 0,290 | %1,5 |
| Rastgele filmler (karşılaştırma) | 0,001 | 0,002 | 0,002 | 0,014 | %99,6 |

5.000 kullanıcıyla, 0,2 civarındaki iki isabet oranı arasındaki farkın %95 güven payı yaklaşık ±0,016'dır; her yöntem aynı kullanıcılarla ölçüldüğü için gerçekte bundan da küçüktür. İki mod arasındaki en küçük fark 0,019 olduğundan modların sırasının örnekleme gürültüsünden kaynaklanması olası değildir.

## Sayılar ne söylüyor?

- **Kişiye özel her yöntem rastgeleden çok daha iyi.** Varsayılan Dengeli mod, kullanıcıların %19,2'sinde ilk 10'a kullanıcının sonradan beğendiği bir filmi koyuyor; rastgele filmlerde bu oran %1,4. Yani 14 kat daha sık. NDCG'si 23 kat daha yüksek.
- **Doğruluğu izleyici sinyali belirliyor.** SVD'ye en çok ağırlık veren İzleyici odaklı mod en iyi mod (isabet oranı %23,4); yalnızca SVD daha da yüksek (%26,0). SVD'ye en az ağırlık veren Hikâye odaklı mod (%12,7) ve yalnızca konu benzerliği (%4,8) en düşük. Yüksek IMDb puanlı mod, SVD'ye daha az ağırlık vermesine rağmen Dengeli moddan iyi (%21,4'e karşı %19,2). Bunun olası nedeni, kalite puanına verdiği büyük payın kullanıcıların oy vermiş olma ihtimali yüksek, tanınmış ve yüksek puanlı filmleri öne çıkarması. Benzer bir hikâye, kişinin sıradaki oyunu nadiren tahmin ediyor. Bu test kullanıcıların sonradan neye oy verdiğini ölçer; önerilerin başlangıç filmine ne kadar benzediğini ölçmez, oysa konu benzerliğinin işi budur.
- **En çok oy alan filmler doğrulukta kazanıyor, öneri olarak değil.** Herkese en çok oy alan filmleri önermek en yüksek isabet oranını (%29,0) veriyor ama kataloğun yalnızca %1,5'ini kullanıyor. MovieLens kullanıcıları çoğunlukla izlemeyi seçtikleri filmlere oy verir ve popüler filmler en çok oyu alır; bu yüzden bu karşılaştırma yönteminin çevrimdışı testlerde iyi sonuç verdiği bilinir. Uygulamanın modları aynı kullanıcılar için kataloğun %29'u ile %64'ü arasında film öneriyor.
- **Yüksek IMDb puanlı mod çeşitliliği daraltıyor.** Ağırlığın %34'ünü kalite puanına vermek doğruluğu Dengeli moda göre artırıyor (isabet oranı %21,4) ama kapsamayı yarıya indiriyor (%28,8).

## Bu testin sınırları

- Kullanıcının hiç oy vermediği bir öneri, beğenecek olsa bile ıska sayılır. Bu yüzden mutlak sayılar her yöntem için düşüktür: yöntemleri %100 ile değil, birbirleriyle karşılaştırın.
- Her kullanıcı zamana göre bölünür, ama diğer kullanıcıların sonraki oyları eğitimde kalır; kalite puanı ve 50 oy filtresi de 2017'de toplanmış TMDB sayılarını kullanır. İkisi de sonradan popülerleşen filmleri öne çıkarabilir.
- Başlangıç filmi, kullanıcının MovieLens'te beğendiği bir filmdir. Uygulamayı kullananlar filmi kendileri seçer ve sonuçları kendileri değerlendirir; bu, gerçek kullanıcılarla yapılmış bir test değildir.
- Tek bölme ve tek tohum. 4,0 ve üzeri oylar "beğenildi" sayılır ve beğenilen her film eşit sayılır.

## Yeniden üretme

```powershell
python -B scripts/evaluate.py --users 5000 --seed 42 --k 10 --output evaluation.json
```

`--output` yöntemi, veri sayılarını ve sonuçları JSON olarak kaydeder. Kod `evaluation.py` (örnekleme, sıralamalar, ölçütler) ve `scoring.py` (uygulamayla paylaşılan skor) dosyalarındadır. Birim testleri CI'da sentetik veriyle çalışır.
