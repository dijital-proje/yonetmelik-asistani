# MevzuatAI — Kalıcı çalışma kuralları

> Tam proje brief'i: `docs/BRIEF.md`. Bu dosya brief'in 2. bölümüdür; geliştirme sırasında her oturumda geçerlidir.

## Oturum başlangıcı
1. Önce bu dosyayı ve `docs/PROGRESS.md` dosyasını oku, kaldığın yerden devam et.
2. Repo kökü doğrudan bu klasördür (`Dijital Proje/`); brief'teki `mevzuatai/` alt klasörü **açılmaz**.

## Kurallar

- **İlerleme dosyaları:** `docs/PLAN.md` (kilometre taşları ve kabul kriterleri), `docs/PROGRESS.md` (ne bitti, ne kaldı, son durum), `docs/DECISIONS.md` (her önemli teknik karar, gerekçesi ve alternatifleri). Her kilometre taşının sonunda güncelle.
- **Git:** Her mantıklı adımda küçük, açıklayıcı commit at (Conventional Commits: `feat:`, `fix:`, `docs:`, `test:`...). Her kilometre taşı bitince etiketle (`git tag m3-parser`). Uzak repo: `git@github.com:dijital-proje/yonetmelik-asistani.git`. `main` korumalı: iş dalda yapılır, PR ile birleşir (bkz. `CONTRIBUTING.md`). Kullanıcı açıkça istemedikçe push yapma. Commit ve PR'larda yalnızca geliştiricinin adı geçer; araç/asistan adına ortak yazar satırı veya "Generated with …" ibaresi **eklenmez**.
- **Kalite:** Python için `ruff` + `mypy` (makul sıkılıkta) + `pytest`. Her modülün birim testi olsun. Bir kilometre taşını "bitti" saymadan önce testler geçsin ve kabul kriterleri gerçekten doğrulansın. Çıktıyı gözünle kontrol et, örnek sorgular çalıştır.
- **Dürüstlük:** Mevzuat metni, madde numarası, tarih veya cevap **asla uydurma**. Bir belge indirilemezse ya da ayrıştırılamazsa bunu `docs/PROGRESS.md` ve `data/manifest.jsonl` içinde açıkça kaydet. Sahte veriyle "çalışıyor" gösterme. Testlerde fixture kullanılabilir, ama gerçek pipeline gerçek veriyle çalışmalı.
- **Yapılandırma:** Gizli anahtarlar yalnızca `.env` dosyasında. `.env.example` ver, `.env` `.gitignore`'da.
- **Dil:** Kod, değişken adları ve kod yorumları İngilizce. Kullanıcı arayüzü, cevaplar, dokümantasyon ve rapor Türkçe.
- **Modülerlik:** Her bileşen (LLM, embedding, vektör DB, graf deposu) bir arayüzün (Protocol/ABC) arkasında. Konfigürasyon `config/*.yaml` + ortam değişkenleri.

## Docker
- Compose proje adı `mevzuatai`; container/volume adları `mevzuatai-` önekli.
- Makinedeki **diğer container, volume ve ağlara dokunma** (durdurma, silme, prune yok).
- Host portları: Postgres `5433` (5432 Postgres.app'e ait), Qdrant `6333/6334`, API `8000`, web `5173`.
- Ollama macOS'ta host üzerinde (Metal GPU) çalışır; compose'daki ollama servisi `ollama` profili altında opsiyoneldir.

## Ne zaman durup sorulmalı
- Ücretli bir API anahtarı ya da hesap gerekiyorsa (önce ücretsiz/yerel alternatifi dene).
- Donanım yetersizse (önce küçük model / CPU moduyla devam et, durumu kaydet).
- Bir kaynak site erişimi engelliyorsa: listeyi `data/MANUAL_DOWNLOADS.md`'ye yaz, diğer işlere devam et.
- Geri alınamaz bir işlem söz konusuysa (repo dışındaki dosyaları silmek, sistem ayarı değiştirmek).

Bunların dışında en iyi kararı ver, `docs/DECISIONS.md`'ye yaz ve devam et.

## Sık komutlar
```
make up          # docker servisleri (qdrant, postgres, api, web)
make test        # ruff + mypy + pytest
make ingest      # M1 belge indirme
make parse       # M2 ayrıştırma
make index       # M4 indeksleme
make eval EXP=…  # M10 deneyler
```
