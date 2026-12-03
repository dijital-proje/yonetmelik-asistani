# İlerleme

## Son durum
- **Aktif kilometre taşı:** M4 — İndeksleme ve getirme
- **Son güncelleme:** 2026-12-03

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
| M4–M11 | bekliyor | |

## Bilinen sorunlar / engeller
- **Öğrenci Disiplin Yönetmeliği bulunamadı** (D-006). Disiplin hükümleri 2547 md. 54'te mevcut. Ekip teyit etmeli.
- 9 eski yönetmeliğin PDF'i yok, yalnızca HTML/.doc (D-008). Bu belgelerde PDF sayfa görünümü olmayacak.
- 13 belgede RG tarihi yok (RG'de yayımlanmayan YÖK usul-esasları). Bunların 9'unda tarih metinden çıkarıldı, 4'ünde yürürlük tarihi bilinmiyor (`docs/parse_report.md`).
- 1 belge (2025-26 katkı payı CB kararı, Resmî Gazete PDF'i) taranmış görüntü; OCR uygulandı (ortalama güven %93).
- Katman 3-4 URL'leri `config/sources.yaml` içinde `TODO`. Ekip dolduracak.
