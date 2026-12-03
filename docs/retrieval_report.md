# İndeksleme ve Getirme Raporu (M4)

**Tarih:** 2026-12-03 · **Komutlar:** `make index`, `uv run mevzuatai smoke-retrieval`

## Hat
1. **Sorgu genişletme:** `config/synonyms.yaml` (öğrenci dili → mevzuat terimi; kelime sınırıyla, Türkçe karakterden bağımsız eşleşme)
2. **Hibrit arama (Qdrant):** dense `BAAI/bge-m3` (kosinüs) + sparse BM25 (Türkçe F5 kök kısaltma, Qdrant IDF değiştiricisi); her biri 40 aday
3. **RRF birleştirme** (k=60), madde düzeyinde toplama
4. **Reranker:** `BAAI/bge-reranker-v2-m3` (ilk 24 madde)
5. **Atıf genişletme:** ilk 8 maddenin `atif_yapar`/`dayanagidir` komşuları (en fazla 4, `via=citation`)
6. **Norm hiyerarşisi:** üretime gönderilirken Kanun > CB kararı > Yönetmelik > Usul-Esas > Yönerge sırası
7. **Filtreler:** katman, kurum, belge türü, öğrenci tipi, **referans tarihi** (belge o tarihte yürürlükte mi, madde o tarihten önce mülga mı); referans tarihinden sonra değişen maddeler uyarıyla işaretlenir (D-009)

Bölütleme stratejileri (`index/chunking.py`): `article` (varsayılan; ~380 kelimeyi aşan maddeler fıkra gruplarına bölünür), `paragraph` (fıkra başına), `fixed` (200 kelime, 40 örtüşme). Koleksiyon adı `mevzuat_<strateji>_<model>`.

İndeks: 35 belge → 1033 parça (madde stratejisi), bge-m3 ile gömme süresi ~3 dk (Apple M3 Pro, MPS).

## Duman testi (kabul kriteri)
Veri: `eval/datasets/smoke_20.jsonl`. 20 soru elle yazıldı; her sorunun beklenen maddesi korpus metninde okunarak doğrulandı (`notlar` alanı).

| Çalıştırma | hit@5 | hit@1 | MRR | Ort. süre |
|---|---:|---:|---:|---:|
| İlk çalıştırma | 0,95 (19/20) | 0,70 | 0,810 | 2,7 sn |
| Altın küme düzeltmesi sonrası | **1,00 (20/20)** | 0,75 | 0,854 | 2,5 sn |

**Şeffaflık notu:** İlk çalıştırmada yalnızca `smoke-15` ("af düzenlemesi var mı?") başarısızdı; ilk isabet 9. sıradaydı. Üst sıralardaki sonuçlar incelendiğinde bunların 7417 s. Kanun "Geçici 83 Uygulama İlkeleri" belgesinden geldiği ve doğrudan affın uygulanmasını düzenlediği görüldü. Altın küme bu belgeyle **sonuç görüldükten sonra** genişletildi ve gerekçesi veri setinde not edildi. Getirme kodunda bu soruya özel bir değişiklik yapılmadı. Süresi geçmiş eski af maddeleri (2547 geç. 42, 56) altın kümeye eklenmedi. Bunların üst sıralarda görünmesi, Faz 2'de geçici maddelerin süre bilgisinin modellenmesi gerektiğini gösteriyor.

Ham sonuçlar: `eval/results/2026-12-03_smoke_retrieval/results.json`.
