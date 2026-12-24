# Deney Sonuçları (M10) — ön sonuçlar

> **Önemli:** Bu sonuçlar **doğrulanmamış taslak** sorulara (TR-YOKMevzuat-QA taslağı, 466 soru,
> `dogrulandi: false`) ve geliştiricinin tek kişi kontrol ettiği 25 soruluk **duman** setine dayanır.
> İki etiketleyicili doğrulama (M9) tamamlanmadan bu sayılar **kesin bulgu olarak raporlanmamalıdır**.
> Etiketleme bitince aynı komut doğrulanmış seti kendiliğinden kullanır (bkz. "Yeniden üretme").

## Ortam ve veri

| | |
|---|---|
| Çalıştırma tarihi | 21–24 Aralık 2026 (devam ettirilebilir koşucu, D-020) |
| Kod | `main` a284ac0 + devam ettirilebilir deney koşucusu (`feat/m10-deneyler`) |
| Donanım | Apple Silicon Mac, modeller `mps` (Metal) üzerinde |
| LLM | `qwen2.5:7b` (Ollama, yerel) |
| Embedding / reranker | `BAAI/bge-m3` (varsayılan), `intfloat/multilingual-e5-large` / `BAAI/bge-reranker-v2-m3` |
| Korpus | 35 belge, 963 madde; madde bölütlemede 1033 parça |
| Getirme soruları | taslak: 406 cevaplanabilir (tek madde 250, çok madde 60, tarihe bağlı 60, çelişkili 36); duman: 20 |
| Üretim soruları | alt küme başına 40 cevaplanabilir + 10 cevapsız (taslak), 20 + 5 (duman) |
| Ham çıktılar | `eval/results/<tarih>_<deney>/` (config, `metrics.csv/.md`, grafik, `raw.jsonl.gz`) |

**Ölçütler.** *recall@k*: altın maddelerin ilk k sonuçta bulunma oranı; *MRR*: ilk doğru sonucun
sırasının tersinin ortalaması. Üretimde *cevap*: cevaplanabilir sorularda cevap verme oranı;
*altın atıf*: cevabın en az bir altın maddeye atıf yapma oranı; *atıf kesinliği*: atıfların altın
kümede olma oranı; *sayı uydurma*: atıf yapılan maddede geçmeyen bir sayı içeren cümle oranı
(uydurma için deterministik vekil ölçü); *doğru ret*: cevapsız sorularda "bulunamadı" deme oranı.

## Ablation — her bileşenin katkısı

| Adım | recall@5 taslak | MRR taslak | recall@5 duman | MRR duman |
|---|---|---|---|---|
| temel (sabit bölütleme, dense) | 0,347 | 0,294 | 0,575 | 0,560 |
| + madde bölütleme | 0,847 | 0,786 | 0,900 | 0,942 |
| + hibrit (dense + BM25) | 0,860 | 0,817 | 0,858 | 0,672 |
| + eşanlamlılar | 0,851 | 0,804 | 0,825 | 0,533 |
| + reranker | **0,892** | **0,897** | 0,883 | 0,850 |
| + atıf genişletme | 0,892 (recall@10: 0,914 → 0,959) | 0,897 | 0,883 (recall@10: 0,900 → 0,925) | 0,850 |

| Üretim (taslak / duman) | cevap | altın atıf | atıf kesinliği | sayı uydurma | doğru ret |
|---|---|---|---|---|---|
| doğrulamasız | 0,95 / 0,95 | 0,816 / 0,895 | 0,695 / 0,754 | 0,089 / 0,018 | 0,80 / 1,00 |
| + hibrit doğrulama | 0,95 / 0,95 | 0,763 / 0,895 | 0,678 / 0,763 | **0,053** / 0,018 | 0,80 / 1,00 |

- **En büyük katkı madde bölütlemesi:** recall@5 taslakta 0,35 → 0,85, dumanda 0,58 → 0,90.
- **İkinci büyük katkı reranker:** MRR taslakta 0,80 → 0,90; doğru madde daha sık ilk sırada.
- **Hibrit arama ve eşanlamlılar iki sette ters yönde etkiliyor:** taslakta küçük kazanç ya da nötr,
  duman setinde MRR'yi belirgin düşürüyor (0,94 → 0,67 → 0,53); reranker bu kaybı büyük ölçüde
  geri alıyor. Olası açıklama: taslak sorular LLM ile madde metninden üretildiği için madde ile sözcük
  örtüşmesi yüksek (BM25'i kayırır); duman soruları öğrenci dilinde. Eşanlamlılar sözlüğü
  (`config/synonyms.yaml`) gözden geçirilmeli. **Doğrulanmış setle yeniden ölçülmeli.**
- **Atıf genişletme** ilk 5'i değiştirmiyor, recall@10'u artırıyor (eksik ilgili maddeler bağlama giriyor).

## AR-1 — Bölütleme stratejisi

| Strateji | recall@5 taslak | MRR taslak | recall@10 taslak | recall@5 duman | MRR duman |
|---|---|---|---|---|---|
| fixed (sabit uzunluk) | 0,385 | 0,325 | 0,498 | 0,575 | 0,493 |
| paragraph | 0,877 | 0,854 | 0,954 | 0,808 | 0,815 |
| article (madde, varsayılan) | **0,892** | **0,897** | **0,959** | **0,883** | **0,850** |

| Üretim (taslak / duman) | cevap | altın atıf | atıf kesinliği | sayı uydurma | doğru ret |
|---|---|---|---|---|---|
| fixed | 0,875 / 1,00 | 0,343 / 0,500 | 0,252 / 0,450 | 0,079 / 0,000 | 0,90 / 1,00 |
| paragraph | 0,900 / 1,00 | **0,917** / 0,750 | 0,676 / 0,633 | 0,042 / 0,000 | 0,80 / 1,00 |
| article | **0,950** / 0,95 | 0,763 / **0,895** | 0,678 / **0,781** | 0,053 / 0,018 | 0,80 / 1,00 |

- Sabit uzunluklu bölütleme her ölçütte açık ara en kötüsü: madde yapısını bölen parçalar hem getirmeyi
  hem atıfı bozuyor.
- Getirmede madde bölütlemesi iki sette de en iyi. Üretimde **altın atıfta paragraf taslakta, madde
  dumanda önde**; fark küçük örneklemde (40 / 20 soru) birkaç soruya karşılık geliyor ve henüz
  açıklanmadı. Varsayılan madde bölütlemesi korunuyor; doğrulanmış setle ve ham çıktılar incelenerek
  yeniden değerlendirilmeli.

## AR-2 — Embedding × arama × reranker

| Varyant | recall@5 taslak | MRR taslak | recall@5 duman | MRR duman | sorgu süresi |
|---|---|---|---|---|---|
| bge-m3, dense | 0,844 | 0,778 | 0,900 | 0,892 | ~50 ms |
| bge-m3, dense + reranker | 0,887 | 0,897 | 0,900 | 0,863 | ~2,0 sn |
| bge-m3, hibrit | 0,851 | 0,804 | 0,825 | 0,533 | ~33 ms |
| bge-m3, hibrit + reranker (varsayılan) | 0,892 | 0,897 | 0,883 | 0,850 | ~2,0 sn |
| e5-large, dense | 0,812 | 0,750 | 0,883 | 0,871 | ~28 ms |
| e5-large, dense + reranker | 0,890 | 0,889 | **0,917** | **0,900** | ~2,1 sn |
| e5-large, hibrit | 0,845 | 0,773 | 0,800 | 0,590 | ~32 ms |
| e5-large, hibrit + reranker | **0,894** | 0,891 | 0,900 | 0,887 | ~2,1 sn |
| BM25 | 0,781 | 0,690 | 0,625 | 0,422 | ~5 ms |
| BM25 + reranker | 0,878 | 0,876 | 0,908 | 0,854 | ~2,0 sn |

- **Reranker'sız** bge-m3, e5-large'dan iyi (taslak recall@5 0,844'e karşı 0,812).
- **Reranker'la** embedding seçimi neredeyse önemsizleşiyor (0,887–0,894); BM25 + reranker bile 0,878.
- Reranker sorgu süresini yaklaşık **40–60 kat** artırıyor (~30–50 ms → ~2 sn). Cevap üretimi
  (~8–12 sn) yanında kabul edilebilir, ama yüksek trafikte darboğaz olur.

## AR-3 — Tarihe duyarlı getirme (60 tarihe bağlı taslak soru)

| Varyant | recall@5 | MRR | değişiklik uyarısı oranı |
|---|---|---|---|
| tarih filtresi kapalı | 0,983 | 0,935 | 0,000 |
| tarih filtresi açık | 0,983 | 0,935 | **0,983** |

Eski madde metinleri sistemde olmadığından (D-009) filtre getirme sırasını değiştirmiyor; işlevi,
öğrencinin referans tarihinden sonra değişen maddeyi uyarıyla işaretlemek. Bunu 60 sorunun 59'unda
yapıyor. Duman setinde tarihe bağlı soru yok.

## AR-4 — Çelişki tespiti (36 aday çift)

| LLM | aday çift | "çelişki var" tahmini | etiketli çift |
|---|---|---|---|
| qwen2.5:7b | 36 | 10 | 0 |

Precision/recall hesaplanamadı: aday çiftler (`eval/datasets/ar4_conflict_pairs.jsonl`) henüz insan
etiketi taşımıyor. Ekip `etiket` alanını (`true`/`false`) doldurduktan sonra `uv run mevzuatai eval ar4`
ile yeniden çalıştırılmalı (birkaç dakika). Modelin "çelişki var" dediği 10 çiftin gerekçeleri
`eval/results/2026-12-21_ar4_conflict/raw.jsonl` içinde; bunların gerçekten çelişki olup olmadığı
henüz incelenmedi.

## AR-5 — Doğrulama katmanı

| Varyant (taslak / duman) | cevap | altın atıf | atıf kesinliği | sayı uydurma | doğru ret | süre (sn) |
|---|---|---|---|---|---|---|
| doğrulama yok | 0,950 / 0,95 | **0,816** / 0,895 | 0,693 / 0,737 | 0,089 / 0,018 | 0,80 / 1,00 | 8,0 / 6,9 |
| kural | 0,825 / 0,90 | 0,667 / 0,889 | 0,598 / 0,750 | 0,000* / 0,000* | **0,90** / 1,00 | 9,1 / 11,0 |
| LLM hakem | 0,925 / 0,95 | 0,730 / 0,842 | 0,644 / 0,728 | 0,054 / 0,018 | 0,80 / 1,00 | 22,4 / 17,0 |
| hibrit (varsayılan) | **0,950** / 0,95 | 0,763 / **0,895** | 0,678 / **0,763** | 0,053 / 0,018 | 0,80 / 1,00 | 12,6 / 9,5 |

\* Kural doğrulayıcı tam olarak "cümledeki her sayı kaynakta geçiyor mu" diye denetlediği için
sayı uydurma ölçüsü bu varyantta tanım gereği 0'dır; başarı göstergesi değildir.

- **Doğrulama uydurmayı azaltıyor:** hibrit ve LLM hakemde sayı uydurma 0,089 → 0,053.
- **Bedeli atıf ve kapsam:** desteklenmeyen cümleler çıkarıldıkça altın atıf düşüyor (0,816 → 0,763).
  En katı olan kural doğrulayıcı cevap verme oranını 0,825'e indiriyor, buna karşılık cevapsız
  sorularda reddetmeyi 0,90'a çıkarıyor.
- **Hibrit en dengeli seçenek:** cevap oranını korurken uydurmayı LLM hakem kadar azaltıyor ve
  LLM hakemden ~2 kat hızlı (12,6'ya karşı 22,4 sn); doğrulamasız sisteme göre soru başına ~4,6 sn ek.
- Duman setinde dört varyant arasında fark çok küçük; 5 cevapsız sorunun hepsinde "bulunamadı".

## Genel değerlendirme

1. Türk mevzuatının madde–fıkra yapısına uyan bölütleme, sistemin en kritik bileşeni.
2. Reranker getirme kalitesini belirgin artırıyor ve embedding seçiminin etkisini neredeyse siliyor;
   karşılığı ~2 sn sorgu süresi.
3. Hibrit arama ve eşanlamlılar sözlüğünün katkısı soru setine bağlı; öğrenci dilinde sorularda
   reranker'sız kullanımda zararlı olabilir.
4. Doğrulama katmanı uydurmayı azaltıyor ama atıf kapsamından ödün veriyor; hibrit doğrulayıcı en
   dengeli ödünleşim.

## Sınırlılıklar

- **Doğrulanmamış veri:** taslak sorular LLM ile üretildi; bozuk ya da maddeye uymayan sorular
  içeriyor. Sonuçlar etiketleme sonrası değişebilir.
- **Üretim deneyleri yalnızca tek madde sorularıyla:** koşucu dosyadaki ilk 40 cevaplanabilir soruyu
  alıyor; bunların hepsi tek madde tipinde. Çok maddeli, tarihe bağlı ve çelişkili sorular yalnızca
  getirme ölçümlerinde var. Doğrulanmış setle tabakalı örnekleme yapılmalı.
- **Küçük örneklem:** 40 / 20 soruda 0,05'lik fark ~2 soruya denk geliyor; güven aralıkları geniş.
  Tek çalıştırma; LLM üretimindeki rastlantısallık ölçülmedi.
- **Vekil ölçü:** sayı uydurma yalnızca sayısal uydurmayı yakalar; sayı içermeyen yanlış iddiaları
  ölçmez.
- **Süreler:** ablation'daki ilk üretim varyantının süresi (24,8 sn) model ısınması ve makinedeki
  başka işleri içerdiğinden karşılaştırmada kullanılmadı; AR-5'teki süreler tutarlı.
- **Sürüm uyarısı:** Qdrant istemcisi 1.20, sunucu 1.12.4; uyumluluk uyarısı verdi, sonuçları
  etkilediğine dair bir işaret görülmedi.

## Yeniden üretme

```bash
# Tüm deneyler (devam ettirilebilir; Ctrl+C ile durdurup aynı komutla devam)
uv run mevzuatai eval all --n-gen 40
# Tek deney
uv run mevzuatai eval ar5 --n-gen 40
```
`eval/datasets/tr_yokmevzuat_qa.jsonl` (M9 `label-finalize` çıktısı) varsa koşucu taslak yerine
doğrulanmış seti kullanır ve sonuçları `dogrulanmis` alt kümesi olarak ayrı raporlar.
