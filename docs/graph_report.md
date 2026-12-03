# Atıf Grafı Raporu (M3)

**Tarih:** 2026-12-03 · **Komut:** `make graph` (`uv run mevzuatai graph`) · **Kod:** `src/mevzuatai/graph/`

## 1. Ne çıkarılıyor?

| Kenar türü | Anlamı | Yöntem | Sayı |
|---|---|---|---:|
| `atif_yapar` | Madde → atıf yaptığı madde | regex + çözücü | 323 (232 çözüldü) |
| `dayanagidir` | "Dayanak" maddesi → dayandığı üst norm maddesi | regex + madde başlığı | 32 (27 çözüldü) |
| `degistirir` | Değiştiren işlem (dış düğüm) → değişen madde | değişiklik notları `(Değişik: …)` | 406 |
| `yururlukten_kaldirir` | Kaldıran işlem (dış düğüm) → mülga madde/fıkra | `(Mülga: …)`, `(İptal: …)` | 48 |
| `celisir` | Aynı konuda farklı katmanlardan çelişen maddeler | M5/AR-4'te üretilecek | – |

Değiştiren işlemler korpusta yer almadığından dış düğüm olarak tutulur: `ext:kanun:6111:md171`, `ext:rg:2020-04-14:31099`.

**Depolama:** `GraphStore` arayüzü (`core/interfaces.py`) iki uygulamayla gelir: `InMemoryGraphStore` (`data/graph/edges.jsonl`) ve `PostgresGraphStore` (`edges` tablosu, Docker'daki PostgreSQL'e yazılır). Neo4j adaptörü aynı arayüzle eklenebilir.

## 2. Tanınan atıf kalıpları
- `4/11/1981 tarihli ve 2547 sayılı Yükseköğretim Kanununun 44 üncü maddesinin (c) fıkrası` → kanun numarasıyla
- `bu Kanunun / bu Yönetmeliğin 12 nci maddesi`, `aynı Kanunun 4 üncü maddesi` → bağlamsal
- Yönetmelik/ilke içinde `bu Kanunun …`: belgede en son anılan kanuna bağlanır
- `ek 3 üncü madde`, `geçici 2 nci madde`, `28/A maddesi`
- Listeler ve zincirler: `7 nci, 10 uncu ve 65 inci maddelerine`; `7 nci maddesinin birinci fıkrasının (e) bendine ve 44 üncü maddesinin …`
- `… Kanuna 4702 sayılı Kanunla 45 inci maddesine eklenen`: değiştiren kanun hedef sayılmaz
- Adla anılan korpus belgeleri (başlık eşleştirme): `Yükseköğretim Kanununun Geçici 83'üncü maddesi`
- Ayrıntı düzeyi (fıkra/bent) `target_hint` içinde tutulur: `(f.c)`, `(f.1)`, `(b.B)`

## 3. Çözümleme durumu
Toplam 355 atıf/dayanak kenarından **259'u korpustaki bir maddeye çözüldü**. Çözülemeyen 96 kenarın dağılımı:

| Neden | Sayı | Not |
|---|---:|---|
| Korpus dışı kanun (numarayla) | 72 | 657 (17), 5510 (15), 3308 (6), 5846, 375, 2809… Hedef ipucu doğru tutuluyor, belge korpusta değil |
| Korpus dışı belge (adla) | 13 | Anayasa, TYÇ Yönetmeliği vb. |
| Değiştiren kanunun kendi maddesine iç atıf | 5 | "Kanuna işlenemeyen hükümler" içinde |
| İç atıf, hedef madde yok | 6 | Ör. 2547 geç. 47 (kaynakta başlık yok, bkz. M2), farklı numaralama şemalı ilke belgeleri |

Ayrıntılı liste: `data/graph/unresolved.jsonl`.

## 4. Elle doğrulama (kabul kriteri)

**Yöntem:** Atıf/dayanak kenarlarından sabit tohumla (`SAMPLE_SEED`) 50 kenar rastgele seçildi. Her biri için kaynak madde bağlamı, atıf metni ve çözülen hedef maddenin başlığı ve metni okundu. Bir kenar şu iki durumda **doğru** sayıldı: (a) korpustaki doğru belgenin doğru maddesine bağlandıysa, ya da (b) hedef korpus dışındaysa ve kenar çözülmemiş bırakılıp hedef ipucu (kanun no + madde) doğruysa. Etiketler CSV'de: `dogru_mu`, `dogru_hedef`, `not`.

| Örnek | Ne zaman | Doğru | Doğruluk | Dosya |
|---|---|---:|---:|---|
| Örnek 1 (tohum 20261203) | İlk sürüm | 44/50 | **%88** | `eval/datasets/citation_sample_50.csv` |
| Örnek 2 (tohum 20261204) | Örnek 1'deki hatalar düzeltildikten sonra, yeni ve bağımsız örnek | 45/50 | **%90** | `eval/datasets/citation_sample_50_v2.csv` |

Örnek 2'de, aynı numaralı iki "Geçici 30"dan hangisinin kastedildiği doğrulanamayan 1 kenar temkinli davranılarak yanlış sayıldı; doğru sayılırsa oran %92 olur. Örnek 1 düzeltmelere yön verdiği için iyimser bir ölçüm sayılmamalı. **Raporlanacak değer Örnek 2'nin %90'ıdır.**

### Hata türleri ve yapılan düzeltmeler
| Hata (örnek no) | Neden | Durum |
|---|---|---|
| Ö1 #8, #26 | 2547 sonundaki "yürürlükten kaldırılan hükümler" tablosu son maddeye karışmış | ✔ Ayrıştırıcıya bitiş işareti eklendi |
| Ö1 #11 | "4702 sayılı Kanunla 45'nci maddesine eklenen": değiştiren kanun hedef sanıldı | ✔ |
| Ö1 #25 | "bu Yönetmeliğin": k→ğ yumuşaması | ✔ |
| Ö1 #29 | Değiştiren kanun içindeki iç atıf ana kanuna bağlandı | ✔ |
| Ö1 #42 | İki kanun anıldığında en yakın yerine ilki seçildi | ✔ |
| Ö2 #18 | "Anayasası'nın": kesme işareti | ✔ |
| Ö2 #3 | Kaynak metinde "Kununun" yazım hatası | ✘ Bilinen sınırlılık |
| Ö2 #4 | Zincirde araya isim öbeği girince ("…14 üncü maddesine göre geliştirme ödeneği ve ek 4 üncü…") bağlam taşınmıyor | ✘ Bilinen sınırlılık |
| Ö2 #17 | KHK'nın ek maddesinin metindeki ikinci geçişi 2547'ye bağlandı | ✘ İncelenecek |
| (geliştirme sırasında) | "bent" → "bendi" yumuşaması fıkra/bent ayrıntısını ve zinciri bozuyordu | ✔ |

## 5. Sınırlılıklar ve sonraki adımlar
- Yalnızca regex kullanılıyor; LLM destekli çözümleme (brief: "gerekirse LLM") belirsiz kalan ~%10 için Faz 2'ye bırakıldı.
- Atıflar madde düzeyinde çözülüyor; fıkra/bent ayrıntısı yalnızca ipucu olarak tutuluyor.
- Korpus genişledikçe (657, 5510 vb.) çözülemeyen kenarların çoğu kendiliğinden çözülecek.
