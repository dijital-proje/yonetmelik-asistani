# İlerleme

## Son durum
- **Aktif kilometre taşı:** M11 — Dokümantasyon, rapor ve teslim
- **Son güncelleme:** 2026-12-26

## Makine durumu (2026-12-03)
| Bileşen | Durum |
|---|---|
| CPU / GPU | Apple M3 Pro (arm64), Metal GPU; CUDA yok |
| RAM | 18 GB birleşik bellek |
| Disk | 206 GB boş |
| Python | 3.11.0 |
| uv | 0.13.12 (Homebrew ile kuruldu) |
| Node / npm | 24.22.1 / 11.19.1 |
| Docker | 29.6.2 (Docker Desktop); diğer projelerin durmuş container'ları var, dokunulmuyor |
| Ollama | 0.32.5 host üzerinde; modeller: `qwen2.5:7b`, `llama3.2:3b` |
| PostgreSQL | Postgres.app 18 host'ta (5432, kapalı); proje Docker'daki Postgres'i 5433'te kullanır |
| Tesseract | Homebrew ile kuruldu, `tur` dil paketi mevcut |

İkinci geliştirme makinesi (2026-12-20, Abdulkerim): macOS, Homebrew 7.0, uv, Node, Tesseract (`tur`),
Docker 29.10, Ollama + `qwen2.5:7b`. Temiz klondan `uv sync --extra ml` → ingest → parse → graph → index
(article/bge-m3: 1033 parça, 1059 sn) → `make test` geçti; sonuçlar ilk makineyle aynı (35 belge, 963 madde, 809 kenar).

## Kilometre taşları
| # | Durum | Not |
|---|---|---|
| M0 | ✔ tamam | `make up`: postgres, qdrant, api, web container'ları sağlıklı; `make test` geçiyor; API container'ı host Ollama'ya erişiyor |
| M1 | ✔ tamam | 35 belge indirildi (katman 1: 5, katman 2: 30), 0 başarısız, 77 aday gerekçeyle elendi → `docs/ingest_report.md` |
| M2 | ✔ tamam | 35/35 belge ayrıştırıldı, 963 madde; 8 belgede madde sayısı orijinalle doğrulandı → `docs/parse_report.md`, `docs/parse_verification.md` |
| M3 | ✔ tamam | 809 kenar (atıf 323, dayanak 32, değiştirir 406, kaldırır 48); 259/355 atıf korpus içine çözüldü; bağımsız 50'lik örnekte doğruluk %90 → `docs/graph_report.md` |
| M4 | ✔ tamam | 1033 parça (madde bölütleme, bge-m3); duman testi hit@5 = 20/20, MRR 0,85 → `docs/retrieval_report.md` |
| M5 | ✔ tamam | 20/20 cevap kaynaklı (17/20 altın maddeye atıf), 5/5 cevapsızda "bulunamadı"; qwen2.5:7b + hibrit doğrulama → `eval/results/2026-12-03_smoke_answer/` |
| M6 | ✔ tamam | 2026-12-12 tarayıcıda uçtan uca doğrulandı: soru → akışlı taslak → doğrulanmış cevap + atıf → kart vurgusu → PDF sayfa+madde başlığı vurgusu (sayfa gezinme dahil) → mevzuat tarayıcıda madde çapası; belge arama filtresi. PDF görüntüleyicide StrictMode kaynaklı "PDF yüklenemedi" hatası düzeltildi |
| M7 | ✔ tamam | 2026-12-12 arayüzden doğrulandı: giriş, panolar gerçek QueryLog'dan (soru/👍👎/düşük puanlı/kafa karıştıran madde anında güncelleniyor), geri bildirim düzelt → `feedback_candidates.jsonl` ve yok say, belge yeniden işleme (2923: aynı 5 madde, 809 kenar, 1033 parça). Düzeltilenler: konu etiketi belge+madde no içeriyor, işlem sonrası onay mesajı, belge tablosu. Yayından kaldırma ve yükleme arayüzden denenmedi (API testleri var; gerçek Katman 3 belgesi gelince) |
| M8 | ✔ tamam | Geri bildirim + düzeltme → `feedback_candidates.jsonl`; `make eval-regression`: manifest sha256 parmak izi değişince parse→graph→index + duman/veri seti değerlendirmesi, önceki çalıştırmayla kıyas, gerilemede çıkış kodu 1. İlk temel çalıştırma: hit@5 1,00, MRR 0,85, kaynaklı 20/20, altın atıf 17/20, bulunamadı 5/5 → `eval/results/2026-12-07_regression/` |
| M9 | yapay zekâ etiketli (327 soru), insan doğrulaması yok (D-022) | 466 taslak, hepsi `dogrulandi: false`: tek madde 250, çok madde 60, tarihe bağlı 60, cevapsız 60, çelişkili 36 (korpustaki aday çiftin tamamı, D-017). Her tipte kaynak tekrarı yok, istem sızıntısı yok (D-018). `label`, `label-agree` (kappa), `label-finalize` testli |
| M10 | ✔ tamam (yapay zekâ etiketli set) | AR-1..AR-5 + ablation 2026-12-25/26 → `docs/rapor/sonuclar.md`. İnsan doğrulaması yok (D-022); insan etiketi eklenirse aynı komutla yeniden çalıştırılır |
| M11 | belgeler hazır; rapordaki `[EKİP DOLDURACAK]` alanları, demo provası ve sürüm etiketleri kaldı | README, `ARCHITECTURE.md`, `rapor/rapor.md`, `demo_senaryosu.md`. `scripts/temiz_kontrol.sh` 2026-12-26'da baştan sona geçti: 35 belge, 963 madde, hit@5 1,00, AR-3 rapordakiyle aynı, Docker `api` imajı çalışıyor |

## Sıradaki adımlar (yeni oturum buradan devam etsin)
- **2026-12-27 Ar-Ge genişletmesi (dal `feat/m12-cevaplanabilirlik`, push edilmedi):** Plan: M12 cevaplanabilirlik + kalibrasyon, M13 tarihe göre mevzuat, M14 kullanıcı çalışması ve insan doğrulaması (materyal; sonuçları ekip uygular), M15 değişiklik etki analizi, ardından rapor.
  - M12 kodu hazır ve testli: `generation.answerability` (none | llm | llm_evidence; varsayılan none), `mevzuatai eval-cevaplanabilirlik --bolum gelistirme|test`, `mevzuatai eval-kalibrasyon`. Ayrılmış test seti `eval/datasets/cevaplanabilirlik_test.jsonl` (71 soru: 25 zor cevapsız, 37 kolay cevapsız, 9 cevaplanabilir kontrol; yapay zekâ etiketi).
  - Geliştirme ölçümü 94 sorunun yaklaşık 60'ında durduruldu (`eval/results/2026-12-27_ar6_cevaplanabilirlik_gelistirme/`, kaldığı yerden devam eder; aynı komutla). İlk gözlem: model birleştirilmiş cümle alıntıladığında kanıt denetimi cevaplanabilir soruyu reddedebiliyor (q-0450); kanıt eşleştirmesi yalnızca geliştirme verisiyle ayarlanacak, test bölümü istem donduktan sonra **bir kez** çalıştırılacak. Ardından `eval-kalibrasyon`.
  - M13 yarım: `retrieval/temporal.py` (fıkra düzeyinde değişiklik durumu, kurulabiliyorsa eski metin, geçici maddelerde başvuru süresi/eğitim yılı) retriever ve cevap uyarılarına bağlandı, birim testli. Kalan: geçici maddelerin elle etiketlenip çıkarıcının doğruluğunun ölçülmesi, `demote` seçeneğinin getirmeye etkisi.
  - DECISIONS.md'ye D-033 (cevaplanabilirlik protokolü), D-034 (kalibrasyon), D-035 (geçici madde süreleri) henüz yazılmadı.
0. ~~M6 demo, M7 arayüz kontrolü~~ — 2026-12-12 tamamlandı (yukarıdaki tablo). Demo kurulumu aşağıda.
1. **Demo kurulumu (tarayıcı):** `docker compose up -d postgres qdrant`, sonra host'ta `uv run uvicorn mevzuatai.api.main:app --host 127.0.0.1 --port 8000` ve `cd web && npx vite --port 5173 --strictPort --host 127.0.0.1`. Docker `api`/`web` container'larını başlatma (aynı portlar; `api` imajı eski). Soru → kart → PDF sayfası akışını http://127.0.0.1:5173'te doğrula.
   - 2026-12-08'de API üzerinden doğrulandı: config, 35 belge, canlı cevap (yaz okulu sorusu, 2547 Ek 26 atıflı, ~39 sn), kaynakların PDF sayfa+vurgu bilgisi, PDF ve HTML görünümü. Tarayıcıda tıklama denemesi kaldı (eklenti bağlı değildi).
   - Sürüm farkı düğmesi görünmez: tüm belgeler tek sürüm (beklenen).
   - Cevap dili zaman zaman bozuk ("46. maddeden yani …"); kaynağa sadık ama akıcı değil.
2. **Yönetici parolası:** proje klasöründe terminalden `uv run mevzuatai create-admin --username admin` (parola gizli sorulur; `--password` ile komut satırına yazmayın).
3. **M9 etiketleme (ekip):** `uv run mevzuatai label-page` → `eval/etiketleme.html` iki etiketleyiciye gönderilir, tarayıcıda açılır; inen dosyalar `eval/datasets/labels/` klasörüne konur (terminal seçeneği: `uv run mevzuatai label <ad>`) → `uv run mevzuatai label-agree <ad1> <ad2>` (Cohen's kappa + uyuşmazlık listesi) → uyuşmazlıkları sayfanın “Uzlaşma” moduyla birlikte çöz (`adjudication.jsonl`) → `uv run mevzuatai label-finalize <ad1> <ad2>`. Raporda doğrulanmış ve taslak alt kümeler ayrı gösterilir. Bozuk metinli taslaklar (ör. "haz)||(rlenir") etiketlemede elenir.
4. ~~M10 deneyleri~~ — 2026-12-26 tamamlandı. İsteğe bağlı: bir insan etiketleyicinin rastgele 30–40 soruyu kontrol etmesi.
   - **Yapay zekâ ön etiketi (2026-12-25):** 36 çift tam madde metinleri okunarak etiketlendi → `eval/datasets/labels/ar4_yapay_zeka.jsonl`.
     İnsan etiketi değildir ve `ar4_conflict_pairs.jsonl`'a işlenmedi. İnsan etiketleyiciler kendi kararlarını bitirmeden bu
     dosyayı açmamalı. İkinci etiketleyici olarak kullanılırsa raporda "bir insan + yapay zekâ" diye açıkça yazılmalı.
     q-0431–0433'te yerel modelin tahmini etiketlemeden önce görülmüştü; bu üç çift tam kör değildir.
5. **M11:** (a) `bash scripts/temiz_kontrol.sh` geçsin, (b) `docs/demo_senaryosu.md` provası yapılsın (giriş yılı 2019 sorusu dahil), (c) `docs/rapor/rapor.md` içindeki `[EKİP DOLDURACAK]` alanları tamamlansın, (d) `m6-web` … `m11-release` etiketleri atılsın.
   - Ekran görüntüleri: gerçek arayüz, gerçek belgeler ve `2026-12-26_ar5_verification` içindeki kayıtlı cevaplarla alındı; o sırada model çalıştırılmadı.
   - Arayüz: PDF görüntüleyici vurgulanan maddeye kendiliğinden kayıyor. Örnek sorulardan "Kınama cezası…" çıkarıldı, çünkü sistem personel hükümlerini anlatıyor (aşağıda).

## Bilinen sorunlar / engeller
- **Cevap akıcılığı:** qwen2.5:7b bazen soruyu birinci tekil şahısla yankılıyor ("en fazla yedi yıl içinde bitirmem gerekiyor") ya da cevaba "Ancak …" ile başlıyor (duman testi smoke-13, smoke-15). Kaynağa sadık, dil akıcı değil.
- Duman testinde altın maddeye atıf kaçakları: smoke-12 (kınama: öğrenci yerine personel disiplini), smoke-15, smoke-16. 2026-12-12 onarım değişikliğinden sonra da aynı (D-016).
- Kınama sorusunda model, kaynaklarda öğrenci disiplini (md. 54) varken personel disiplinini (md. 53) anlatıyor: cevap kaynağa sadık ama soruya uygun değil (duman testinde 3 altın atıf kaçağından biri).
- **Öğrenci Disiplin Yönetmeliği bulunamadı** (D-006). Disiplin hükümleri 2547 md. 54'te mevcut. Ekip teyit etmeli.
- 9 eski yönetmeliğin PDF'i yok, yalnızca HTML/.doc (D-008). Bu belgelerde PDF sayfa görünümü olmayacak.
- 13 belgede RG tarihi yok (RG'de yayımlanmayan YÖK usul-esasları). Bunların 9'unda tarih metinden çıkarıldı, 4'ünde yürürlük tarihi bilinmiyor (`docs/parse_report.md`).
- 1 belge (2025-26 katkı payı CB kararı, Resmî Gazete PDF'i) taranmış görüntü; OCR uygulandı (ortalama güven %93).
- Docker `api` imajı: 2026-12-18'de torch Linux'ta CPU indeksinden kuruluyor (a5b8cda, derleme ~4 dk). Geliştirme ve demo host'ta (API 8000, web 5173, Metal GPU) yapılıyor.
- **Qdrant sürüm farkı:** istemci 1.20 (Dependabot #15), sunucu imajı `qdrant/qdrant:v1.12.4`. Her bağlantıda uyumluluk uyarısı çıkıyor; M10'da sorun görülmedi. `docker-compose.yml`'deki imaj güncellenmeli ya da istemci `<1.13` ile sabitlenmeli.
- **Cevapsız sorular:** eşik 0,20 (D-024), sonra 0,40 yapıldı (D-026). 54 cevapsız sorunun 2'si hâlâ ilgisiz maddeyle cevaplanıyor; "kaynak soruyu yanıtlıyor mu" denetimi gerekir.
- **Arama:** hibrit aramanın katkısı gösterilemedi; eşanlamlılar reranker'sız MRR'yi iki sette de düşürüyor. `config/synonyms.yaml` gözden geçirilmeli.
- `data/manifest.jsonl` ham dosya yollarını mutlak tutuyor (`/Users/<kişi>/…`). Temiz klonda artık sahte yeni sürüm oluşmuyor (D-019), ama her makinede `ingest` yolları kendi diskine göre yeniden yazar; bu satırlar commit'lenmemeli. Kalıcı çözüm: yolları `data/` göreli tutmak.
- **Fırat Üniversitesi (D-025):** kod hazır. Kurulum: `bash scripts/firat_ekle.sh`. Son düzeltmelerin (D-027) denetimi: `bash scripts/firat_test.sh`. Görülmemiş 20 sorunun 18'i doğru, 2'si "bulunamadı", 8/8 ret; rapora, demo senaryosuna ve sunuma işlendi. D-027 denetimi: 60/60 doğru, 21/21 ret (sorular görülmüş). Fakülte belgeleri `config/sources.yaml` içinde hâlâ `TODO`.
- **Ulusal mevzuatta kural alıntısı (D-028):** açık (`config/app.yaml`). Görülmemiş 40 sorunun 35'i tam doğru, 10/10 doğru ret; ölçüm: `bash scripts/son_test.sh`. Eski af maddeleri (geçici) af sorusunda hâlâ öne çıkıyor.
