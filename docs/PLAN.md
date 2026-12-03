# MevzuatAI — Uygulama Planı

Kaynak: `docs/BRIEF.md`. Her kilometre taşı: uygula → test → kabul doğrula → `PROGRESS.md` → commit + tag.

| # | Kilometre taşı | Tag | Kabul kriteri |
|---|---|---|---|
| M0 | Kurulum | `m0-setup` | `make up` servisleri kaldırır; `make test` geçer |
| M1 | Veri toplama | `m1-ingest` | Katman 1-2'den ≥25 belge indirilmiş, manifest'te; başarısızlar nedenleriyle listeli |
| M2 | Ayrıştırma | `m2-parser` | ≥5 belgede madde sayısı orijinalle elle karşılaştırılmış (test); başarı raporu `docs/` altında |
| M3 | Atıf grafı | `m3-graph` | 50'lik rastgele atıf örneği elle kontrol; doğruluk raporlanmış |
| M4 | İndeksleme & getirme | `m4-retrieval` | 20 soruluk duman testinde doğru madde ilk 5'te |
| M5 | Cevap üretimi & doğrulama | `m5-generation` | Duman testinde tüm cevaplar kaynaklı; 5 cevapsız soruda "bulunamadı" |
| M6 | Arayüz | `m6-web` | Uçtan uca demo: soru → cevap + kaynak kartı → PDF'te sayfa |
| M7 | Yönetici paneli | `m7-admin` | Panolar gerçek soru loglarından besleniyor |
| M8 | Geri bildirim & regresyon | `m8-feedback` | Düzeltilen cevaplar `feedback_candidates.jsonl`'a düşer; `make eval-regression` çalışır |
| M9 | TR-YOKMevzuat-QA | `m9-dataset` | ~500 taslak soru (`dogrulandi: false`), cevapsız ≥50, tarihe bağlı ≥50; etiketleme aracı + kappa |
| M10 | Ar-Ge deneyleri | `m10-experiments` | AR-1..AR-5 + ablation tek komutla; sonuçlar `docs/rapor/sonuclar.md` |
| M11 | Dokümantasyon & teslim | `m11-release` | README, ARCHITECTURE, rapor taslağı, demo senaryosu; temiz klonda uçtan uca çalışır |

## Ayrıntılar

### M0 — Kurulum
- `uv` projesi (`pyproject.toml`, src layout), ruff, mypy, pytest, pre-commit.
- `docker-compose.yml`: qdrant, postgres (pgvector gerekmez), api, web; ollama opsiyonel profil.
- `Makefile`: up, down, test, lint, ingest, parse, graph, index, eval, eval-regression, api, web.
- `.github/workflows/ci.yml`: ruff + mypy + pytest.
- Çekirdek arayüzler (`src/mevzuatai/core`): `LLMProvider`, `Embedder`, `VectorStore`, `GraphStore`, veri modelleri (pydantic).

### M1 — Veri toplama
- `config/sources.yaml`: katman 1 (mevzuat.gov.tr kanun/CB kararı), katman 2 (YÖK mevzuat sayfasından keşif), katman 3-4 `TODO`.
- `ingest/`: kibar HTTP istemcisi (robots.txt, gecikme, UA, retry, disk önbellek), keşif (YÖK sayfası link taraması), indirici, manifest (sha256, sürüm), `data/inbox/` işleyici.

### M2 — Ayrıştırma
- `parse/`: PDF (PyMuPDF; sayfa + koordinat), HTML, DOCX metin çıkarımı; OCR (taranmış algılama → Tesseract `tur`); kural tabanlı yapı ayrıştırıcı (bölüm, madde, geçici/ek madde, fıkra, bent, alt bent, değişiklik notları).
- Çıktı: `data/processed/<doc_id>.json`. Rapor: `docs/parse_report.md`.

### M3 — Atıf grafı
- Regex atıf çıkarıcı + çözücü (kanun no → belge, "bu Yönetmelik" → aynı belge). `GraphStore` (Postgres kenar tablosu + bellek içi uygulama).
- Değişiklik/mülga notlarından `degistirir`/`yururlukten_kaldirir` kenarları; "Dayanak" maddesinden `dayanagidir`.
- 50'lik örnek dosyası + elle etiket → `docs/graph_report.md`.

### M4 — İndeksleme & getirme
- Bölütleme: fixed / paragraph / article. Dense (bge-m3) + sparse (BM25) Qdrant hibrit; RRF; bge-reranker-v2-m3; atıf genişletme; hiyerarşi etiketleme; filtreler (katman, kurum, öğrenci tipi, referans tarihi); eşanlamlı sözlüğü.

### M5 — Cevap üretimi
- Ollama (qwen2.5:7b) varsayılan; OpenAI-uyumlu/Anthropic opsiyonel. Kaynak biçimi `[Kısa ad, md. X/f. Y]`. Cümle düzeyi doğrulama (LLM-hakem), güven skoru, çelişki uyarısı. FastAPI `POST /api/ask` (+ SSE streaming).

### M6-M8 — Arayüz, yönetici, geri bildirim
- React+Vite+TS+Tailwind. Öğrenci sohbeti, madde kartları, PDF görüntüleyici (pdf.js) ile sayfa açma + vurgulama, mevzuat tarayıcı, sürüm farkı. Admin: giriş, belge yönetimi, panolar. Geri bildirim tablosu, aday dışa aktarma, regresyon komutu.

### M9-M11 — Veri seti, deneyler, rapor
- Maddelerden taslak QA üretimi (LLM), etiketleme CLI + kappa. Deney koşucusu, metrikler, grafikler. Rapor taslağı.

## Riskler
- mevzuat.gov.tr / yok.gov.tr erişim engeli veya JS ağırlıklı sayfalar → `MANUAL_DOWNLOADS.md`.
- 18 GB RAM: bge-m3 + reranker + 7B LLM aynı anda bellek baskısı yaratabilir → modeller sırayla/tembel yüklenir.
- Yerel 7B modelin Türkçe hukuk metninde atıf biçimine uyumu sınırlı olabilir → doğrulama katmanı + sıkı istem.
