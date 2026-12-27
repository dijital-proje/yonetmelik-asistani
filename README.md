# Yönetmelik Asistanı (MevzuatAI)

[![CI](https://github.com/dijital-proje/yonetmelik-asistani/actions/workflows/ci.yml/badge.svg)](https://github.com/dijital-proje/yonetmelik-asistani/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Türk yükseköğretim mevzuatı için **kaynak gösteren** yapay zekâ asistanı. Öğrencinin sorusunu yalnızca
resmî mevzuata dayanarak cevaplar ve her cevapta kaynağı **belge + madde + fıkra** düzeyinde gösterir.
Kodda paket adı `mevzuatai` olarak geçer.

> ⚠️ Bu yazılımın ürettiği yanıtlar bilgilendirme amaçlıdır, resmî görüş değildir.

## Öne çıkanlar

- **Normlar hiyerarşisi:** Kanun > Cumhurbaşkanı kararı > YÖK yönetmeliği > üniversite yönetmeliği/yönergesi > fakülte yönergesi. Kaynaklar bu sırayla modele verilir; çelişki sezilirse uyarı gösterilir.
- **Zamana duyarlılık:** Giriş yılından sonra değişmiş maddeler uyarıyla işaretlenir. Maddelerin eski metinleri sistemde yoktur.
- **Kaynağa bağlılık:** Cevaptaki her cümle atıf yaptığı maddeye karşı denetlenir, desteklenmeyen çıkarılır. Karşılığı bulunamayan soruya "Mevzuatta bu konuda hüküm bulunamadı" denir; bu ret her zaman çalışmaz (bkz. [Sonuçlar](#sonuçlar)).
- **Yerel öncelikli:** Varsayılan LLM Ollama üzerinde yerel çalışır; harici API yalnızca `.env` ile açılır.
- **Yönetici paneli:** Soru logları, cevaplanamayan sorular, düşük puanlı cevaplar, belge yönetimi.

## Ekran görüntüleri

| Soru, cevap ve kaynak kartları | PDF'te vurgulanan madde |
|---|---|
| ![Soru ve kaynaklı cevap](docs/img/soru-cevap.png) | ![PDF sayfasında madde vurgusu](docs/img/pdf-vurgu.png) |
| **Mevzuatta karşılığı olmayan soru** | **Mevzuat tarayıcı** |
| ![Hüküm bulunamadı cevabı](docs/img/bulunamadi.png) | ![Belge listesi](docs/img/mevzuat.png) |

Cevaplar, 26 Aralık 2026 deneyinde `qwen2.5:7b` ile üretilip kaydedilen çıktılardır.

## Mimari

```mermaid
flowchart LR
    S[Kaynaklar<br/>mevzuat.gov.tr · yok.gov.tr] --> I[ingest<br/>tarama + manifest]
    I --> P[parse<br/>PDF/HTML/DOCX → madde/fıkra]
    P --> G[graph<br/>atıf grafı · PostgreSQL]
    P --> X[index<br/>bölütleme · bge-m3 · BM25 · Qdrant]
    Q((Soru)) --> R[retrieval<br/>hibrit arama → reranker → atıf genişletme]
    X --> R
    G --> R
    R --> A[generation<br/>LLM · atıf biçimi · doğrulama]
    A --> API[FastAPI]
    API --> W[React arayüz<br/>sohbet · madde kartları · PDF]
    API --> L[(QueryLog<br/>analitik · geri bildirim)]
```

| Katman | Teknoloji |
|---|---|
| Dil / paket | Python 3.11–3.12, `uv` |
| Ayrıştırma | PyMuPDF, pdfplumber, Tesseract (`tur`), BeautifulSoup, python-docx |
| Embedding / reranker | `BAAI/bge-m3`, `BAAI/bge-reranker-v2-m3` |
| Arama | Qdrant (dense) + BM25 (sparse) hibrit |
| Veri / graf | PostgreSQL |
| LLM | Ollama (`qwen2.5:7b`), isteğe bağlı OpenAI-uyumlu / Anthropic |
| Backend / frontend | FastAPI · React + Vite + TypeScript + Tailwind |

Modüller, veri akışı ve genişletme noktaları: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

## Sonuçlar

| Ölçü | Ana set (327 soru) | Duman testi (25 soru) |
|---|---|---|
| Doğru maddenin ilk 5 sonuçta bulunması (recall@5) | 0,986 | 0,883 |
| MRR | 0,953 | 0,850 |
| Cevabın doğru maddeye atıf yapması | 0,947 (40 soruluk örneklem) | 0,895 |

- Madde bazlı bölütleme, sabit uzunluklu bölütlemeye göre recall@5'i 0,428'den 0,980'e çıkardı.
- Mevzuatta cevabı olmayan ve eşik seçiminde görülmemiş 32 sorunun 28'inde sistem doğru biçimde "bulunamadı" dedi; **4'ünü ilgisiz maddeyle cevapladı**.
- Fırat Üniversitesi yönetmeliğinde, önceden görülmemiş 20 sorunun 18'i doğru cevaplandı, 2'sinde cevap bulunamadı; 8 cevapsız sorunun tamamı reddedildi.
- Kanun ve YÖK kurallarında, kuralı aynen gösteren son sürüm görülmemiş 40 sorunun 35'ini tam doğru cevapladı; 10 cevapsız sorunun tamamını reddetti.
- Ana setin etiketleri yapay zekâyla hazırlandı, insan doğrulaması yapılmadı.

Tüm deneyler ve sınırlılıklar: [`docs/rapor/sonuclar.md`](docs/rapor/sonuclar.md) · Proje raporu: [`docs/rapor/rapor.md`](docs/rapor/rapor.md)

## Hızlı başlangıç

Gereksinimler: Docker, [uv](https://docs.astral.sh/uv/), Node 22+, Tesseract (`tur` paketiyle), [Ollama](https://ollama.com).

```bash
git clone https://github.com/dijital-proje/yonetmelik-asistani.git
cd yonetmelik-asistani
cp .env.example .env                    # gizli anahtarlar yalnızca .env içinde
uv sync --extra ml                      # "--extra ml" şart: embedding ve reranker modelleri
ollama pull qwen2.5:7b
(cd web && npm ci)

docker compose up -d postgres qdrant    # postgres 5433, qdrant 6333
make ingest                             # belgeleri keşfet ve indir → data/manifest.jsonl
make index                              # ayrıştır, atıf grafını kur, indeksle
```

İlk `make index`, Hugging Face'ten yaklaşık 2,3 GB'lık embedding modelini indirir; reranker (yaklaşık 2,3 GB) ilk soruda iner.
İndeksleme Apple Silicon'da 3–18 dakika sürdü.

Uygulamayı iki ayrı terminalde başlatın:

```bash
make api      # http://localhost:8000/api/health
make web      # http://localhost:5173
```

Yönetici paneli için bir kez kullanıcı oluşturun: `uv run mevzuatai create-admin --username admin`

<details>
<summary>Her şeyi Docker'da çalıştırmak (Linux sunucu)</summary>

`make up`, `api` ve `web` container'larını da başlatır (portlar 8000 ve 5173; `make api` / `make web` ile aynı anda çalıştırmayın).
macOS'ta Docker GPU'ya erişemediği için yavaştır. Ollama host'ta çalışmalıdır; GPU'lu Linux sunucuda
`docker compose --profile ollama up -d` ile o da container'da çalıştırılabilir (`.env` içinde
`MEVZUATAI_OLLAMA_URL_DOCKER=http://ollama:11434`).
</details>

## Sık komutlar

| Komut | Açıklama |
|---|---|
| `make test` | ruff + mypy + pytest (ağ/ML/entegrasyon testleri hariç) |
| `make test-all` | Tüm testler (Docker servisleri ve modeller gerekir) |
| `make eval EXP=ar1` | Ar-Ge deneyi çalıştır (`ar1..ar5`, `ablation`, `ret`, `all`); tamamı birkaç saat sürer |
| `make eval-regression` | Belgeler değiştiyse indeksi yenile, testleri koş, önceki sonuçla kıyasla |
| `bash scripts/temiz_kontrol.sh` | Temiz klonda kurulumdan değerlendirmeye uçtan uca kontrol |
| `make help` | Tüm hedefler |

## Repo yapısı

```
config/            sources.yaml, models.yaml, app.yaml, synonyms.yaml
data/              manifest.jsonl (ham belgeler gitignore'da)
eval/              datasets/ (duman testleri, etiketleme), results/ (deney çıktıları)
src/mevzuatai/     ingest · parse · graph · index · retrieval · generation · api · analytics · feedback · eval
web/               React arayüzü (öğrenci + yönetici)
tests/             birim ve entegrasyon testleri
docs/              ARCHITECTURE, PLAN, PROGRESS, DECISIONS, demo senaryosu, rapor/
scripts/           temiz kurulum kontrolü
```

## Durum

M0–M10 tamamlandı; M11 (dokümantasyon ve teslim) sürüyor. Sistem kanun, Cumhurbaşkanı kararı ve YÖK
düzeyindeki 35 belgeyi ve Fırat Üniversitesinin ön lisans ve lisans yönetmeliğini, Senato Esaslarını ve öğrencilerle ilgili 7 yönergesini biliyor. Üniversite yönetmeliğini kurmak için bir kez
`bash scripts/firat_ekle.sh` çalıştırın. Fakülte belgeleri (katman 4) eklenmedi.

Ayrıntılar ve ölçümler: [`docs/PROGRESS.md`](docs/PROGRESS.md) · Teknik kararlar: [`docs/DECISIONS.md`](docs/DECISIONS.md) ·
Açık görevler: [Issues](https://github.com/dijital-proje/yonetmelik-asistani/issues).

## Katkı

Çalışma akışı, dal adlandırma ve commit kuralları için [`CONTRIBUTING.md`](CONTRIBUTING.md) dosyasına bakın.

## Ekip

Dilara Ertuğrul · Abdulkerim Yılmaz · Furkan Coşkun

## Lisans

Kaynak kod [MIT](LICENSE) lisanslıdır. İndirilen mevzuat metinleri ilgili resmî kaynaklara aittir ve repoya
eklenmez; yalnızca indirme kayıtları (`data/manifest.jsonl`) tutulur.
