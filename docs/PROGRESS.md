# İlerleme

## Son durum
- **Aktif kilometre taşı:** M9 — Soru-cevap veri seti (taslak üretimi sürüyor)
- **Son güncelleme:** 2026-12-12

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
| M9 | üretim sürüyor | `dataset-generate` 2026-12-08'de başlatıldı, yarıda kaldı (kaldığı yerden devam eder); `label`, `label-agree` (kappa), `label-finalize` testli |
| M10 | araç hazır | `mevzuatai eval <ar1..ar5|ablation|all>` koşucusu testli; ek indeksler (`mevzuatai index --all`) ve deneyler **henüz çalıştırılmadı** |
| M11 | bekliyor | README, ARCHITECTURE, rapor taslağı, demo senaryosu |

## Sıradaki adımlar (yeni oturum buradan devam etsin)
0. ~~M6 demo, M7 arayüz kontrolü~~ — 2026-12-12 tamamlandı (yukarıdaki tablo). Demo kurulumu aşağıda.
1. **Demo kurulumu (tarayıcı):** `docker compose up -d postgres qdrant`, sonra host'ta `uv run uvicorn mevzuatai.api.main:app --host 127.0.0.1 --port 8000` ve `cd web && npx vite --port 5173 --strictPort --host 127.0.0.1`. Docker `api`/`web` container'larını başlatma (aynı portlar; `api` imajı eski). Soru → kart → PDF sayfası akışını http://127.0.0.1:5173'te doğrula.
   - 2026-12-08'de API üzerinden doğrulandı: config, 35 belge, canlı cevap (yaz okulu sorusu, 2547 Ek 26 atıflı, ~39 sn), kaynakların PDF sayfa+vurgu bilgisi, PDF ve HTML görünümü. Tarayıcıda tıklama denemesi kaldı (eklenti bağlı değildi).
   - Sürüm farkı düğmesi görünmez: tüm belgeler tek sürüm (beklenen).
   - Cevap dili zaman zaman bozuk ("46. maddeden yani …"); kaynağa sadık ama akıcı değil.
2. **Yönetici parolası:** proje klasöründe terminalden `uv run mevzuatai create-admin --username admin` (parola gizli sorulur; `--password` ile komut satırına yazmayın).
3. **M9:** `uv run mevzuatai dataset-generate` yeniden çalıştır; kaldığı yerden devam eder (2026-12-08 kapanışta 105/500 taslak, hızı ~10 soru/dk). Sonra iki etiketleyici ile `label` → `label-agree` → `label-finalize`.
4. **M10:** `uv run mevzuatai index --all` sonra `uv run mevzuatai eval all --n-gen 40` (~3–4 saat); sonuçları `docs/rapor/sonuclar.md`'ye tablola.
5. **M11:** dokümantasyon, rapor taslağı; Docker `api` imajında torch'u CPU indeksinden kurup imajı yeniden derle (aşağıdaki bilinen sorun).

## Bilinen sorunlar / engeller
- **Cevap akıcılığı:** qwen2.5:7b bazen soruyu birinci tekil şahısla yankılıyor ("en fazla yedi yıl içinde bitirmem gerekiyor") ya da cevaba "Ancak …" ile başlıyor (duman testi smoke-13, smoke-15). Kaynağa sadık, dil akıcı değil.
- Duman testinde altın maddeye atıf kaçakları: smoke-12 (kınama: öğrenci yerine personel disiplini), smoke-15, smoke-16. 2026-12-12 onarım değişikliğinden sonra da aynı (D-016).
- Kınama sorusunda model, kaynaklarda öğrenci disiplini (md. 54) varken personel disiplinini (md. 53) anlatıyor: cevap kaynağa sadık ama soruya uygun değil (duman testinde 3 altın atıf kaçağından biri).
- **Öğrenci Disiplin Yönetmeliği bulunamadı** (D-006). Disiplin hükümleri 2547 md. 54'te mevcut. Ekip teyit etmeli.
- 9 eski yönetmeliğin PDF'i yok, yalnızca HTML/.doc (D-008). Bu belgelerde PDF sayfa görünümü olmayacak.
- 13 belgede RG tarihi yok (RG'de yayımlanmayan YÖK usul-esasları). Bunların 9'unda tarih metinden çıkarıldı, 4'ünde yürürlük tarihi bilinmiyor (`docs/parse_report.md`).
- 1 belge (2025-26 katkı payı CB kararı, Resmî Gazete PDF'i) taranmış görüntü; OCR uygulandı (ortalama güven %93).
- Docker `api` imajı 3 Aralık'tan kalma (eski kod). 2026-12-08'de `docker compose build api` 30 dakikada bitmedi ve durduruldu: `uv.lock` değiştiği için torch yeniden kuruluyor; Linux/ARM'da torch CUDA paketleriyle birkaç GB çekebiliyor. Çözüm önerisi: Dockerfile'da torch'u CPU indeksinden kurmak. `web` imajı güncel kodla derlendi. Geliştirme ve demo host'ta (API 8000, web 5173, Metal GPU) yapılıyor.
- Katman 3-4 URL'leri `config/sources.yaml` içinde `TODO`. Ekip dolduracak.
