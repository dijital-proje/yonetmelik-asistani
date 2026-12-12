# İlerleme

## Son durum
- **Aktif kilometre taşı:** M6 — Arayüz (kod hazır, uçtan uca demo doğrulaması bekliyor)
- **Son güncelleme:** 2026-12-03 (oturum sonu)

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
| M6 | ✔ tamam | 2026-12-12 tarayıcıda uçtan uca doğrulandı: soru → akışlı taslak → doğrulanmış cevap + atıf → kart vurgusu → PDF sayfa + madde başlığı vurgusu (sayfa gezinme dahil) → mevzuat tarayıcıda madde çapası; belge arama filtresi. PDF görüntüleyicide StrictMode kaynaklı "PDF yüklenemedi" hatası düzeltildi |
| M7 | ✔ tamam | 2026-12-12 arayüzden doğrulandı: giriş, panolar gerçek QueryLog'dan (soru/👍👎/düşük puanlı/kafa karıştıran madde anında güncelleniyor), geri bildirim düzelt → `feedback_candidates.jsonl` ve yok say, belge yeniden işleme (2923: aynı 5 madde, 809 kenar, 1033 parça). Düzeltilenler: konu etiketi belge + madde no içeriyor, işlem sonrası onay mesajı, belge tablosu. Yayından kaldırma ve yükleme arayüzden denenmedi (API testleri var) |
| M8 | kısmen | Geri bildirim + düzeltme → `feedback_candidates.jsonl` hazır ve testli; `make eval-regression` komutu **henüz yazılmadı** |
| M9 | araç hazır | `dataset-generate` (500 taslak), `label`, `label-agree` (kappa), `label-finalize` testli; **üretim henüz çalıştırılmadı** |
| M10 | araç hazır | `mevzuatai eval <ar1..ar5|ablation|all>` koşucusu testli; ek indeksler (`mevzuatai index --all`) ve deneyler **henüz çalıştırılmadı** |
| M11 | bekliyor | README, ARCHITECTURE, rapor taslağı, demo senaryosu |

## Sıradaki adımlar (yeni oturum buradan devam etsin)
1. M6 demo: `make api` yerine `uv run uvicorn mevzuatai.api.main:app --port 8001` (8000 Docker API'de) + `cd web && VITE_API_URL=http://localhost:8001 npm run dev`; soru → kart → PDF sayfası akışını tarayıcıda doğrula. Docker `api` imajı eski kodla; `make up` ile yeniden derlenmeli.
2. M7: arayüzden giriş + panoların gerçek loglarla dolduğunu doğrula (yönetici hesabı `admin`, DB'de; parola `mevzuatai create-admin` ile değiştirilebilir).
3. M8: `eval-regression` komutu (manifest sha256 değişince smoke + veri seti değerlendirmesini yeniden çalıştır) ve Makefile hedefi.
4. M9: `uv run mevzuatai dataset-generate` (~1,5–2 saat, arka planda).
5. M10: `uv run mevzuatai index --all` sonra `uv run mevzuatai eval all --n-gen 40` (~3–4 saat); sonuçları `docs/rapor/sonuclar.md`'ye tablola.
6. M11: dokümantasyon ve rapor taslağı.

## Bilinen sorunlar / engeller
- **Cevap akıcılığı:** qwen2.5:7b bazen soruyu birinci tekil şahısla yankılıyor ("en fazla yedi yıl içinde bitirmem gerekiyor") ya da cevaba "Ancak …" ile başlıyor (duman testi smoke-13, smoke-15). Kaynağa sadık, dil akıcı değil.
- Duman testinde altın maddeye atıf kaçakları: smoke-12, smoke-15, smoke-16; onarım değişikliğinden (D-016) sonra da aynı.
- Kınama sorusunda model, kaynaklarda öğrenci disiplini (md. 54) varken personel disiplinini (md. 53) anlatıyor: cevap kaynağa sadık ama soruya uygun değil (duman testinde 3 altın atıf kaçağından biri).
- **Öğrenci Disiplin Yönetmeliği bulunamadı** (D-006). Disiplin hükümleri 2547 md. 54'te mevcut. Ekip teyit etmeli.
- 9 eski yönetmeliğin PDF'i yok, yalnızca HTML/.doc (D-008). Bu belgelerde PDF sayfa görünümü olmayacak.
- 13 belgede RG tarihi yok (RG'de yayımlanmayan YÖK usul-esasları). Bunların 9'unda tarih metinden çıkarıldı, 4'ünde yürürlük tarihi bilinmiyor (`docs/parse_report.md`).
- 1 belge (2025-26 katkı payı CB kararı, Resmî Gazete PDF'i) taranmış görüntü; OCR uygulandı (ortalama güven %93).
- Katman 3-4 URL'leri `config/sources.yaml` içinde `TODO`. Ekip dolduracak.
