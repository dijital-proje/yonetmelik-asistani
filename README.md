# Yönetmelik Asistanı (MevzuatAI)

[![CI](https://github.com/dijital-proje/yonetmelik-asistani/actions/workflows/ci.yml/badge.svg)](https://github.com/dijital-proje/yonetmelik-asistani/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Türk yükseköğretim mevzuatı için **kaynak gösteren** yapay zekâ asistanı. Öğrencinin sorusunu yalnızca
resmî mevzuata dayanarak cevaplar ve her cevapta kaynağı **belge + madde + fıkra** düzeyinde gösterir.
Kodda paket adı `mevzuatai` olarak geçer.

> ⚠️ Bu yazılımın ürettiği yanıtlar bilgilendirme amaçlıdır, resmî görüş değildir.

## Öne çıkanlar

- **Normlar hiyerarşisi:** Kanun > Cumhurbaşkanı kararı > YÖK yönetmeliği > üniversite yönetmeliği/yönergesi > fakülte yönergesi. Çelişkide üst norm öne alınır ve uyarı gösterilir.
- **Zamana duyarlılık:** Maddelerin yürürlük ve değişiklik bilgileri tutulur.
- **Uydurmama:** Kaynakta karşılığı yoksa "Mevzuatta bu konuda hüküm bulunamadı" denir. Cevaptaki her cümle atıf yaptığı fıkraya karşı doğrulanır.
- **Yerel öncelikli:** Varsayılan LLM Ollama üzerinde yerel çalışır; harici API yalnızca `.env` ile açılır.
- **Yönetici paneli:** Soru logları, cevaplanamayan sorular, düşük puanlı cevaplar, belge yönetimi.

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
| Dil / paket | Python 3.11, `uv` |
| Ayrıştırma | PyMuPDF, pdfplumber, Tesseract (`tur`), BeautifulSoup, python-docx |
| Embedding / reranker | `BAAI/bge-m3`, `BAAI/bge-reranker-v2-m3` |
| Arama | Qdrant (dense) + BM25 (sparse) hibrit |
| Veri / graf | PostgreSQL |
| LLM | Ollama (`qwen2.5:7b`), isteğe bağlı OpenAI-uyumlu / Anthropic |
| Backend / frontend | FastAPI · React + Vite + TypeScript + Tailwind |

## Hızlı başlangıç

Gereksinimler: Docker, [uv](https://docs.astral.sh/uv/), Node 22+, Tesseract (`tur` paketiyle), [Ollama](https://ollama.com).

```bash
git clone git@github.com:dijital-proje/yonetmelik-asistani.git
cd yonetmelik-asistani
cp .env.example .env          # gizli anahtarlar yalnızca .env içinde
uv sync
ollama pull qwen2.5:7b

make up        # postgres (5433), qdrant (6333), api (8000), web (5173)
make ingest    # M1: belgeleri keşfet ve indir → data/manifest.jsonl
make parse     # M2: madde/fıkra ayrıştırma
make index     # M3+M4: atıf grafı + indeksleme
```

Arayüz: <http://localhost:5173> · API sağlık kontrolü: <http://localhost:8000/api/health>

macOS'ta embedding/reranker için Metal GPU kullanmak istiyorsanız API'yi host'ta çalıştırın: `make api`.

## Sık komutlar

| Komut | Açıklama |
|---|---|
| `make test` | ruff + mypy + pytest (ağ/ML/entegrasyon testleri hariç) |
| `make test-all` | Tüm testler (Docker servisleri ve modeller gerekir) |
| `make eval EXP=ar1` | Ar-Ge deneyi çalıştır (`ar1..ar5`, `ablation`, `all`) |
| `make help` | Tüm hedefler |

## Repo yapısı

```
config/            sources.yaml, models.yaml, app.yaml, synonyms.yaml
data/              manifest.jsonl (ham belgeler gitignore'da)
eval/              datasets/ (duman testleri, etiketleme), results/ (deney çıktıları)
src/mevzuatai/     ingest · parse · graph · index · retrieval · generation · api · analytics · feedback · eval
web/               React arayüzü (öğrenci + yönetici)
tests/             birim ve entegrasyon testleri
docs/              PLAN, PROGRESS, DECISIONS, raporlar
```

## Durum

| Kilometre taşı | Durum |
|---|---|
| M0 Kurulum · M1 Veri toplama · M2 Ayrıştırma · M3 Atıf grafı · M4 Getirme · M5 Cevap üretimi | ✔ |
| M6 Arayüz · M7 Yönetici paneli | kod hazır, uçtan uca doğrulama bekliyor |
| M8 Regresyon · M9 Veri seti · M10 Deneyler · M11 Rapor | devam ediyor |

Ayrıntılar ve ölçümler: [`docs/PROGRESS.md`](docs/PROGRESS.md) · Teknik kararlar: [`docs/DECISIONS.md`](docs/DECISIONS.md) ·
Açık görevler: [Issues](https://github.com/dijital-proje/yonetmelik-asistani/issues).

## Katkı

Çalışma akışı, dal adlandırma ve commit kuralları için [`CONTRIBUTING.md`](CONTRIBUTING.md) dosyasına bakın.

## Ekip

Dilara Ertuğrul · Abdulkerim Yılmaz · Furkan Coşkun

## Lisans

Kaynak kod [MIT](LICENSE) lisanslıdır. İndirilen mevzuat metinleri ilgili resmî kaynaklara aittir ve repoya
eklenmez; yalnızca indirme kayıtları (`data/manifest.jsonl`) tutulur.
