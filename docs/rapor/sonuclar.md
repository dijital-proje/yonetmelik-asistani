# Deney Sonuçları (M10)

## Ortam ve veri

| | |
|---|---|
| Çalıştırma | 25–26 Aralık 2026, `bash m10_kesin.sh` (devam ettirilebilir koşucu, D-020) |
| Donanım | Apple Silicon Mac, modeller `mps` (Metal) üzerinde |
| LLM | `qwen2.5:7b` (Ollama, yerel) |
| Embedding / reranker | `BAAI/bge-m3` (varsayılan), `intfloat/multilingual-e5-large` / `BAAI/bge-reranker-v2-m3` |
| Korpus | 35 belge, 963 madde; madde bölütlemede 1033 parça |
| Soru setleri | `yapay_zeka`: 466 taslaktan 122 kabul, 205 düzeltme, 139 ret → 327 soru (D-022); `duman`: geliştiricinin kontrol ettiği 25 soru |
| Getirme soruları | yapay_zeka: 278 (tek madde 221, tarihe bağlı 44, çok madde 11, çelişkili 2); duman: 20 |
| Üretim soruları | yapay_zeka: 40 cevaplanabilir (tek madde 32, tarihe bağlı 6, çok madde 2) + 10 cevapsız; duman: 20 + 5 |
| Ham çıktılar | `eval/results/2026-12-25_*`, `eval/results/2026-12-26_ar5_verification` |

**Ölçütler.** *recall@k*: altın maddelerin ilk k sonuçta bulunma oranı; *MRR*: ilk doğru sonucun sırasının tersinin
ortalaması. Üretimde *cevap*: cevaplanabilir soruya cevap verme oranı; *altın atıf*: cevabın en az bir altın maddeye atıf
yapma oranı; *atıf kesinliği*: atıfların altın kümede olma oranı; *doğru ret*: cevapsız soruda "bulunamadı" deme oranı.
Köşeli parantezdeki aralıklar, aynı sorular üzerindeki farkın %95 bootstrap güven aralığıdır; sıfırı içeriyorsa fark
gösterilememiştir.

## Ablation — her bileşenin katkısı

| Adım | recall@5 yapay_zeka | MRR yapay_zeka | recall@5 duman | MRR duman |
|---|---|---|---|---|
| temel (sabit bölütleme, dense) | 0,428 | 0,326 | 0,575 | 0,560 |
| + madde bölütleme | 0,980 | 0,892 | **0,900** | **0,942** |
| + hibrit (dense + BM25) | 0,977 | 0,888 | 0,858 | 0,672 |
| + eşanlamlılar | 0,977 | 0,870 | 0,825 | 0,533 |
| + reranker | **0,986** | **0,953** | 0,883 | 0,850 |
| + atıf genişletme | 0,986 (recall@10: 0,989 → 0,993) | 0,953 | 0,883 (recall@10: 0,900 → 0,925) | 0,850 |

- **En büyük katkı madde bölütlemesi:** recall@5 farkı +0,55 [0,50; 0,61], dumanda +0,33 [0,13; 0,55].
- **Reranker ana sette açık kazanç sağlıyor:** MRR +0,08 [0,06; 0,11]. Dumanda yalnızca hibrit ve eşanlamlıların kaybını
  geri alıyor; "madde bölütleme + dense"e göre üstünlüğü gösterilemedi (−0,09 [−0,21; +0,04]).
- **Hibrit arama katkı sağlamıyor:** ana sette fark yok (−0,004 [−0,026; +0,018]), dumanda MRR düşüyor (−0,27 [−0,44; −0,11]).
- **Eşanlamlılar sözlüğü iki sette de MRR'yi düşürüyor:** −0,018 [−0,034; −0,005] ve −0,14 [−0,27; −0,03].
  `config/synonyms.yaml` gözden geçirilmeli. Reranker açıkken etkisi ayrıca ölçülmedi.
- Ana sette recall@5 tavana yakın (0,98); bu set güçlü yapılandırmaları birbirinden ayırmakta zayıf.

## AR-1 — Bölütleme stratejisi

| Strateji | recall@5 yapay_zeka | MRR yapay_zeka | recall@5 duman | MRR duman |
|---|---|---|---|---|
| fixed (sabit uzunluk) | 0,423 | 0,323 | 0,575 | 0,493 |
| paragraph | 0,980 | 0,916 | 0,808 | 0,815 |
| article (madde, varsayılan) | **0,986** | **0,953** | **0,883** | **0,850** |

| Üretim (yapay_zeka / duman) | cevap | altın atıf | atıf kesinliği | doğru ret |
|---|---|---|---|---|
| fixed | 0,925 / 1,00 | 0,405 / 0,500 | 0,351 / 0,450 | 0,70 / 1,00 |
| paragraph | 0,975 / 1,00 | 0,897 / 0,750 | 0,722 / 0,633 | 0,70 / 1,00 |
| article | 0,950 / 0,95 | **0,921 / 0,895** | **0,739 / 0,781** | 0,60 / 1,00 |

- Sabit uzunluklu bölütleme getirmede ve atıfta açık ara en kötüsü.
- Madde bölütlemesi getirmede paragraftan iyi: MRR +0,037 [0,017; 0,056]; dumanda aynı yönde ama belirsiz
  (+0,035 [−0,054; +0,137]). Üretimdeki farklar 40 / 20 soruda birkaç soruya karşılık geliyor.

## AR-2 — Embedding × arama × reranker

| Varyant | recall@5 yapay_zeka | MRR yapay_zeka | recall@5 duman | MRR duman | sorgu süresi |
|---|---|---|---|---|---|
| bge-m3, dense | 0,977 | 0,888 | 0,900 | 0,892 | ~30–60 ms |
| bge-m3, dense + reranker | 0,984 | **0,954** | 0,900 | 0,863 | ~2,2 sn |
| bge-m3, hibrit | 0,977 | 0,870 | 0,825 | 0,533 | ~33 ms |
| bge-m3, hibrit + reranker (varsayılan) | 0,986 | 0,953 | 0,883 | 0,850 | ~2,0 sn |
| e5-large, dense | 0,933 | 0,835 | 0,883 | 0,871 | ~30–50 ms |
| e5-large, dense + reranker | **0,987** | 0,937 | **0,917** | **0,900** | ~2,0 sn |
| e5-large, hibrit | 0,960 | 0,837 | 0,800 | 0,590 | ~32 ms |
| e5-large, hibrit + reranker | 0,984 | 0,951 | 0,900 | 0,887 | ~1,9 sn |
| BM25 | 0,890 | 0,766 | 0,625 | 0,422 | ~3 ms |
| BM25 + reranker | 0,977 | 0,945 | 0,908 | 0,854 | ~1,9 sn |

Bu tablodaki tüm varyantlarda eşanlamlılar açıktır.

- **Reranker'sız** bge-m3, e5-large'dan iyi: MRR +0,052 [0,025; 0,081].
- **Reranker'la** embedding ve arama türü seçimi neredeyse önemsizleşiyor (MRR 0,937–0,954).
- Reranker sorguya yaklaşık 2 saniye ekliyor. Cevap üretimi (~8–12 sn) yanında kabul edilebilir, yüksek trafikte darboğaz olur.

## AR-3 — Tarihe duyarlı getirme (44 tarihe bağlı soru)

| Varyant | recall@5 | MRR | değişiklik uyarısı oranı |
|---|---|---|---|
| tarih filtresi kapalı | 0,989 | 0,947 | 0,000 |
| tarih filtresi açık | 0,989 | 0,962 | **0,977** |

Filtre, referans tarihinden sonra değişen maddeyi 44 sorunun 43'ünde uyarıyla işaretliyor. Eski madde metinleri sistemde
olmadığından (D-009) asıl işlevi sıralama değil uyarıdır. Duman setinde tarihe bağlı soru yok.

## AR-4 — Çelişki tespiti (36 aday çift)

| LLM | "çelişki var" tahmini | etiketli çift | doğru + | yanlış + | kaçan | doğru − | precision | recall |
|---|---|---|---|---|---|---|---|---|
| qwen2.5:7b | 16 | 33 | 1 | 13 | 1 | 18 | 0,07 | 0,50 |

- Model tam madde metnini gördüğünde bile **çok fazla yanlış alarm veriyor**; ayrıntılandırma ve tamamlayıcı hükümleri
  çelişki sanıyor. Bu hâliyle otomatik çelişki raporu için güvenilir değil, yalnızca insan incelemesine aday üretebilir.
- Etiketler yapay zekâya aittir (2 çelişki, 31 çelişki yok, 3 kararsız). **Yalnızca 2 pozitif örnek olduğu için** precision ve
  recall gösterge niteliğindedir.
- İlk okumada 17 cevap, model anahtarı `çelişki` diye yazdığı için ayrıştırılamamıştı. Ayrıştırıcı düzeltildi ve **aynı kayıtlı
  cevaplar** yeniden değerlendirildi; model yeniden çalıştırılmadı (D-023).

## AR-5 — Doğrulama katmanı

| Varyant (yapay_zeka / duman) | cevap | altın atıf | atıf kesinliği | sayı uydurma (ham) | sayı uydurma (net) | doğru ret | süre (sn) |
|---|---|---|---|---|---|---|---|
| doğrulama yok | 0,975 / 0,95 | 0,897 / 0,895 | 0,686 / 0,737 | 0,107 / 0,018 | 0 / 0 | 0,60 / 1,00 | 7,7 / 6,8 |
| kural | 0,900 / 0,90 | 0,778 / 0,889 | 0,637 / 0,750 | 0,000* / 0,000* | 0 / 0 | 0,70 / 1,00 | 9,4 / 7,8 |
| LLM hakem | 0,950 / 0,95 | 0,868 / 0,842 | 0,700 / 0,728 | 0,132 / 0,018 | 0 / 0 | 0,60 / 1,00 | 12,5 / 10,3 |
| hibrit (varsayılan) | 0,950 / 0,95 | 0,947 / 0,895 | 0,743 / 0,763 | 0,114 / 0,018 | 0 / 0 | 0,60 / 1,00 | 9,7 / 7,9 |

\* Kural doğrulayıcı "cümledeki her sayı kaynakta geçiyor mu" diye denetlediği için ham ölçü tanım gereği 0'dır.

- **Doğrulama katmanının uydurmayı azalttığı gösterilemedi.** Ham ölçü kanun numaralarını ("2547") ve yazıyla yazılmış sayıları
  ("on beş" yerine "15") uydurma sayıyordu. Bunlar çıkarılınca (net ölçü, D-023) doğrulamasız sistemde de uydurma sayı
  kalmadı; azaltılacak bir hata olmadığı için karşılaştırma bilgi vermiyor. Ön rapordaki "doğrulama uydurmayı azaltıyor"
  bulgusu geri çekilmiştir.
- **Hibrit doğrulamanın ölçülen bir zararı da yok:** altın atıf 35/39'a karşı 36/38; bir soruluk fark. Soru başına ~2 sn ek süre.
- **En katı seçenek olan kural doğrulayıcı** cevap verme oranını 0,90'a, altın atıfı 0,78'e indiriyor.

### Asıl zayıflık: mevzuatta cevabı olmayan sorular

Varsayılan sistem 10 cevapsız sorunun **4'ünde** "bulunamadı" demek yerine cevap verdi; doğrulama bunları yakalamadı. Örnekler:

- "Ders programı ne zaman ilan edilir?" → Farabi değişim programının ilan tarihlerini (15 Mart, 15 Ekim) ders programı tarihi gibi verdi.
- "Burs başvurusunda gelir belgesi…" → ÖSYM'nin bütçe gelir farkıyla ilgili hükmü burs şartı gibi anlattı.

Bu cevaplar bir kaynağa dayanıyor ama kaynak **soruyla ilgisiz**. Doğrulama "cümle kaynakta var mı" diye bakıyor, "kaynak bu
soruyu yanıtlıyor mu" diye bakmıyor. Öğrenciyi yanıltabileceği için öncelikli iyileştirme alanıdır. Dört sorudan biri
(üniversite sıralamaları) tartışmalıdır: mevzuatta sıralama kuruluşlarına değinen bir hüküm var.

**Sonradan denenen iyileştirme (D-024):** "bulunamadı" için gereken en düşük reranker puanı 0,02'den 0,20'ye çıkarıldı ve
setlerdeki 54 cevapsız sorunun tamamı ölçüldü. Yukarıdaki AR-5 tablosu eski eşikle alınmıştır.

| Sorular | Doğru ret, eski eşik | Doğru ret, yeni eşik | Eşik yüzünden yanlış ret |
|---|---|---|---|
| Eşik seçilirken görülen | 17/22 | 21/22 | 0/90 |
| **Seçimde görülmemiş** | 28/32 | **28/32** | 0/208 |

Asıl ölçü ikinci satırdır: yeni eşik cevaplanabilir soruları bozmadı, ama görülmemiş sorularda doğru reddi **artırmadı**. İlk
satırdaki artış, eşik o sorulara göre seçildiği için kanıt sayılmaz. Kalan yanlış cevaplarda reranker puanı 0,26–0,65
olduğundan sorun eşikle çözülmüyor.

**Sonraki yükseltme (D-026):** eşik 0,40 yapıldı. Kayıtlı puanlara göre 54 cevapsız sorunun 52'si reddedilir, 298 cevaplanabilir sorudan 1'i
kaybedilir. Değer bu sorulara bakılarak seçildi; bağımsız kanıt değildir.

## Ek: Fırat Üniversitesi yönetmeliği (D-025, D-026)

Cevaplar yönetmelik metniyle tek tek karşılaştırıldı (yapay zekâ aracıyla, insan kontrolü yok). "Görülmemiş": o sürümün düzeltmelerinde kullanılmamış sorular.

| Sürüm | Sorular | Doğru | Yanlış / yanıltıcı | Bulunamadı | Doğru ret | Kayıt |
|---|---|---|---|---|---|---|
| D-025, model yazıyor | görülmemiş 20 + 8 | 12 | 6 | 2 | 5/8 | `2026-12-26_firat_ayrilmis` |
| D-026, kural alıntılanıyor | **görülmemiş 20 + 8** | **18** | **0** | **2** | **8/8** | `2026-12-26_firat_v3_ayrilmis` |
| D-026, kural alıntılanıyor | görülmüş 40 + 13 | 36 | 2 | 2 | 13/13 | `2026-12-26_firat_v3_gelistirme` |

İlk iki satırın soruları farklı olduğu için fark, yalnızca sistem değişikliğine bağlanamaz.

## Genel değerlendirme

1. Mevzuatın madde yapısına uyan bölütleme, sistemin en kritik bileşeni; bulgu iki sette de net.
2. Reranker sıralamayı iyileştiriyor ve embedding seçimini önemsizleştiriyor; karşılığı sorgu başına ~2 sn.
3. Hibrit aramanın katkısı gösterilemedi; eşanlamlılar sözlüğü reranker'sız kullanımda zararlı.
4. Doğrulama katmanının uydurmaya etkisi bu veriyle ölçülemedi. Asıl hata türü uydurma değil, ilgisiz maddeyle cevap verme.
5. Yerel 7B model çelişki tespitinde insan denetimi olmadan kullanılmamalı.

## Sınırlılıklar

- **Etiketler insan doğrulamalı değil:** tek yapay zekâ etiketleyici, tek geçiş; uzun maddelerin çoğunda yalnızca ilgili bölümler okundu.
- **Set kolaylaşmış olabilir:** bozuk sorular elendi, 205 kayıt düzeltildi ve sorular maddelerin diline yaklaştı. Sonuçlar 21–24 Aralık
  ön sonuçlarından yüksek; bu bir sistem iyileşmesi değildir ve iki set doğrudan kıyaslanamaz. Öğrenci dilindeki duman
  setinde değerler daha düşük.
- **Küçük örneklem:** üretimde 40 / 20 soru, cevapsızlarda 10 / 5 soru. Tek çalıştırma; LLM rastlantısallığı ölçülmedi.
- **Az temsil edilen tipler:** 11 çok maddeli, 2 çelişkili soru; üretim örnekleminde çelişkili soru yok.
- **Vekil ölçü:** sayı uydurma yalnızca sayısal hataları görür. Net ölçü, atıf yapılan yanlış bir maddeden alınan sayıyı da doğru sayar.
- **Sürüm uyarısı:** Qdrant istemcisi 1.20, sunucu 1.12.4; sonuçları etkilediğine dair bir işaret görülmedi.

## Yeniden üretme

```bash
bash m10_kesin.sh                       # üst klasörden; tüm deneyler, durdurulup devam ettirilebilir
uv run --extra ml mevzuatai eval ar5    # tek deney
```

Koşucu önce insan etiketli seti (`tr_yokmevzuat_qa.jsonl`), yoksa yapay zekâ etiketli seti (`tr_yokmevzuat_qa_yz.jsonl`), o da yoksa
taslağı kullanır. 21–24 Aralık ön sonuçları `eval/results/2026-12-2[1-4]_*` klasörlerindedir.
