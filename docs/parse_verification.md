# Ayrıştırıcı Doğrulaması (M2 kabul kriteri)

**Tarih:** 2026-12-03 · **Test:** `tests/test_parse_real.py`

## Yöntem
1. Ayrıştırıcı, mevzuat.gov.tr'nin HTML metni üzerinde çalışır (PDF yalnızca sayfa/konum için).
2. Bağımsız sayım: aynı belgenin **orijinal PDF'inden** PyMuPDF ile alınan düz metinde, satır başında
   `MADDE n –` / `Geçici Madde n –` / `Ek Madde n –` kalıbı ayrı bir düzenli ifadeyle sayıldı.
   (Farklı kaynak ve farklı kod yolu.)
3. Ayrıştırılan madde numarası dizisi baştan sona okundu; iki sayım arasındaki her fark kaynak
   metin okunarak çözüldü.

> Not: Bu doğrulama yarı otomatiktir. Tüm madde metinleri tek tek okunmamıştır. Ekibin sunumdan
> önce her belgeden birkaç maddeyi resmî metinle göz kontrolüyle karşılaştırması önerilir.

## Sonuçlar

| Belge | Ayrıştırılan | Bağımsız PDF sayımı | Sonuç |
|---|---:|---:|---|
| Lisansüstü Eğitim ve Öğretim Yönetmeliği (7.5.21510) | 40 | 40 | ✔ md. 1–38, geçici 1–2 |
| Önlisans/Lisans Geçiş, ÇAP, Yan Dal, Kredi Transferi Yön. (7.5.13948) | 33 | 33 | ✔ md. 1–28, ek 1–3, geçici 1–2 |
| Yurtdışı Yükseköğretim Diplomaları Tanıma ve Denklik Yön. (7.5.24138) | 22 | 22 | ✔ |
| Lisans Öğr. Tamamlamayanların Önlisans Diploması Yön. (7.5.8308) | 7 | 7 | ✔ |
| 3843 sayılı Kanun (1.5.3843) | 22 | 22 | ✔ |
| 2914 sayılı Kanun (1.5.2914) | 39 | 39 | ✔ md. 1–23, ek 1–4, geçici 1–10, ana kanuna işlenemeyen 2 hüküm (4048 s. K. geçici 2, 4505 s. K. md. 5) |
| Uzaktan Öğretime İlişkin Usul ve Esaslar (YÖK) | 21 | 21 | ✔ |
| Açık Yükseköğretim Yönetmeliği (7.5.10172) | 18 | 17 | ✔ Ayrıştırıcı doğru: kaynakta numarasız bir "Geçici Madde –" var, bağımsız regex numara beklediği için kaçırdı |

### 2547 sayılı Yükseköğretim Kanunu (ek kontrol)
- Ana maddeler 1–68 eksiksiz, 53/A–53/G mevcut, Ek 1–48 mevcut.
- Geçici maddeler 1–86. **Geçici 47** resmî konsolide metinde başlık olarak bulunmuyor, yalnızca sondaki
  değişiklik tablosunda geçiyor. Ayrıştırıcı hatası değil, kaynak metnin durumu.
- **Geçici 30 ve Geçici 34** resmî metinde iki kez geçiyor (farklı kanunlarla eklenmiş). İkinci
  örnekler `…:mdG30~2` kimliğiyle tutulur.
- "Ana Kanuna İşlenemeyen Hükümler" bölümündeki maddeler değiştiren kanun numarasıyla etiketlenir
  (ör. `X2880-G1` → "2880 s. Kanun geçici 1").
