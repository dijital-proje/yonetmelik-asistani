# Mimari

Yönetmelik Asistanı iki ayrı akıştan oluşur: belgeleri indeksleyen **çevrimdışı hat** ve soruyu cevaplayan **çevrimiçi hat**.
Kararların gerekçeleri [`DECISIONS.md`](DECISIONS.md) dosyasındadır; aşağıda ilgili karar numarası verilir.

## Genel görünüm

```mermaid
flowchart TB
    subgraph OFF[Çevrimdışı hat · make ingest, make index]
        S[mevzuat.gov.tr · yok.gov.tr<br/>data/inbox] --> I[ingest<br/>keşif, indirme, sha256]
        I --> M[(data/raw<br/>manifest.jsonl)]
        M --> P[parse<br/>madde, fıkra, bent, tarih, PDF konumu]
        P --> J[(data/processed<br/>belge başına JSON)]
        J --> G[graph<br/>atıf ve değişiklik kenarları]
        J --> X[index<br/>bölütleme, embedding, BM25]
        G --> E[(edges.jsonl<br/>PostgreSQL edges)]
        X --> Q[(Qdrant)]
    end
    subgraph ON[Çevrimiçi hat · her soruda]
        W[React arayüz] --> A[FastAPI]
        A --> R[retrieval]
        R --> N[generation]
        N --> A
        A --> L[(PostgreSQL<br/>query_logs, feedback)]
    end
    Q --> R
    E --> R
    J --> R
    N <--> O[Ollama · qwen2.5:7b]
```

## Bir sorunun yolu

```mermaid
sequenceDiagram
    participant K as Öğrenci
    participant API as FastAPI
    participant R as Retriever
    participant G as AnswerService
    participant LLM
    K->>API: POST /api/ask/stream (soru, giriş yılı, program türü)
    API->>R: soru + filtreler
    R->>R: eşanlamlı → dense + BM25 → RRF → reranker → atıf genişletme
    R-->>G: en fazla 8 madde + 4 atıf komşusu
    alt en iyi reranker puanı < 0,40
        G-->>K: "Mevzuatta bu konuda hüküm bulunamadı."
    else seçilen üniversitenin tek bir kuralı soruyu doğrudan karşılıyor (puan ≥ 0,50)
        G-->>K: kuralın kendi metni ve atıfı (dil modeli kullanılmaz)
    else kanun ya da YÖK kuralı karşılıyor (D-028)
        G->>LLM: en iyi 10 kural + soru, "hangisi cevaplıyor?"
        G-->>K: seçilen kuralın kendi metni ve atıfı
    else
        G->>LLM: en fazla 6 kaynak madde + soru
        LLM-->>K: taslak (akış)
        G->>G: cümle doğrulama (önce kural, kalanlar LLM hakem)
        opt reddedilen cümle varsa
            G->>LLM: yanlış kullanılan kaynak olmadan bir kez yeniden üret
        end
        G-->>K: doğrulanmış cevap, atıflar, güven, uyarılar
    end
    API->>API: kişisel veriyi maskele, QueryLog'a yaz
```

## Modüller

| Modül (`src/mevzuatai/`) | Görev | Karar |
|---|---|---|
| `core` | Veri modelleri (`models.py`), arayüzler (`interfaces.py`), ayarlar (`config.py`) | – |
| `ingest` | robots.txt'ye uyan istemci, belge keşfi ve filtreleme, sürümlü manifest, `data/inbox` | D-005, D-019 |
| `parse` | HTML/PDF/DOCX/OCR → madde, fıkra, bent; değişiklik notları; PDF'te madde konumu | D-007 – D-010 |
| `graph` | Düzenli ifadelerle atıf çıkarma ve hedef maddeye çözme | D-011 |
| `index` | Üç bölütleme (`article`, `paragraph`, `fixed`), embedding, BM25, Qdrant | D-012 |
| `retrieval` | Hibrit arama, yeniden sıralama, atıf genişletme, tarih ve düzey filtreleri | D-012 |
| `generation` | İstem, LLM sağlayıcıları, atıf biçimleme, doğrulama, onarım, PII maskeleme | D-013, D-014, D-016, D-024 |
| `api` | Soru-cevap, mevzuat tarayıcı, geri bildirim ve yönetici uçları | – |
| `analytics` | Anonim soru günlüğü ve yönetici panoları | – |
| `feedback` | Düzeltilen cevaplardan aday soru üretme, sürüm farkı | – |
| `eval` | Metrikler, etiketleme araçları, deney koşucusu, regresyon | D-017, D-018, D-020 – D-024 |
| `web/` (ayrı) | React + TypeScript: sohbet, tarayıcı, PDF görüntüleyici, yönetici | – |

## Tasarımın temel fikirleri

- **Birim maddedir.** Arama parçaları madde sınırlarını aşmaz; yaklaşık 380 kelimeden uzun maddeler fıkra gruplarına bölünür.
  Parçalar farklı olsa da sonuç madde düzeyinde toplanır.
- **Madde numarasını model yazmaz.** LLM yalnızca `[K1, f.2]` gibi etiketler üretir, `[2547 SK, md. 44/f. c]` biçimini kod yazar.
  Böylece atıfta var olmayan bir belge ya da madde görünemez. Yanlış *ama var olan* bir maddeye atıf yine mümkündür.
- **Seçim alakaya, sıralama normlar hiyerarşisine göre yapılır.** Kaynaklar reranker puanıyla seçilir, modele
  Kanun → CB kararı → Yönetmelik → Usul ve esaslar → Yönerge → SSS → Duyuru sırasıyla verilir.
- **Eski metin uydurulmaz.** Resmî kaynak yalnızca güncel metni verdiği için, giriş yılından sonra değişmiş madde uyarıyla işaretlenir.
- **Güven skoru bir olasılık değildir:** `0,6 × desteklenen cümle oranı + 0,4 × en iyi reranker puanı`. Kalibre edilmedi;
  ilgisiz maddeyle verilen bir cevap da yüksek skor alabilir.

## Veri modeli

| Yapı | Yer | İçerik |
|---|---|---|
| `Document`, `Article`, `Paragraph` | `data/processed/*.json` | Belge üst verisi, sürümler, madde metni, geçerlilik, sayfa ve koordinat |
| `Edge` | `data/graph/edges.jsonl`, PostgreSQL `edges` | `atif_yapar`, `dayanagidir`, `degistirir`, `yururlukten_kaldirir` |
| Parça | Qdrant `mevzuat_<strateji>_<model>` | Dense ve seyrek vektör, katman, kurum, tür, düzey, tarihler |
| `QueryLog`, `Feedback` | PostgreSQL | Maskelenmiş soru ve cevap, atıflar, güven, süre; oy ve düzeltme |
| `AdminUser`, `DocumentState` | PostgreSQL | bcrypt parola özeti; belgenin yayında olup olmadığı |

Madde kimliği `<belge>:md<no>` biçimindedir; geçici maddeler `G`, ek maddeler `E` ile başlar (`mvz-1-5-2547:mdG83`).

## API

| Uç | İş |
|---|---|
| `POST /api/ask`, `POST /api/ask/stream` | Cevap; akışta `sources`, `token` (doğrulanmamış taslak), `final` olayları |
| `GET /api/documents`, `/api/documents/{id}`, `/api/articles/{id}` | Mevzuat tarayıcı |
| `GET /api/documents/{id}/pdf`, `/html`, `/diff` | Resmî dosya, iki sürüm arasındaki fark |
| `POST /api/feedback` | Oy ve "yanlış kaynak" bildirimi |
| `/api/admin/*` | Giriş, panolar, geri bildirim inceleme, belge yükleme, yeniden işleme, yayından kaldırma |
| `GET /api/health`, `/api/config` | Sağlık, kullanılan model |

Yönetici oturumu imzalı çerezle 8 saat sürer. Gerçek kullanımda `.env` içindeki `MEVZUATAI_SESSION_SECRET` mutlaka değiştirilmelidir.

## Genişletme noktaları

Bileşenler `core/interfaces.py` içindeki protokollerin arkasındadır:

| Arayüz | Şu anki uygulama | Yeni uygulama için |
|---|---|---|
| `LLMProvider` | Ollama, OpenAI uyumlu, Anthropic | Sınıfı yaz, `generation/llm.py::build_llm`'e ekle |
| `Embedder`, `Reranker` | sentence-transformers | `.env` ile model adı; başka kütüphane için `retrieval/factory.py` |
| `VectorStore` | Qdrant | `retrieval/factory.py` |
| `SparseEncoder` | BM25 (Türkçe, ilk 5 harf) | `Retriever(sparse_encoder=…)` |
| `GraphStore` | Bellek içi, PostgreSQL | `graph/pipeline.py` (ör. Neo4j) |

Yeni belge eklemek için kod gerekmez: `config/sources.yaml` ya da `data/inbox/` + `make ingest && make index`, veya yönetici panelinden yükleme.
Fırat Üniversitesi yönetmeliği `sources.yaml` içindedir; fakülte belgelerinin yerleri `TODO` olarak hazırdır.

Olası sonraki adımlar: katman 3–4 belgeleri, "bu kaynak soruyu yanıtlıyor mu" denetimi, LLM destekli atıf çözümü, geçici maddelerin süre bilgisi.

## Çalışma ortamı

| Servis | Port | Not |
|---|---|---|
| Web (Vite / nginx) | 5173 | `/api` isteklerini API'ye iletir |
| API | 8000 | macOS'ta host üzerinde çalıştırılır: Docker, Metal GPU'ya erişemez (D-002) |
| PostgreSQL | 5433 | Docker |
| Qdrant | 6333, 6334 | Docker, sunucu 1.12.4; istemci 1.20 her bağlantıda uyumluluk uyarısı verir |
| Ollama | 11434 | Host |

CI her PR'da ruff, mypy, birim testleri ve web derlemesini çalıştırır. Ağ, model ya da Docker isteyen testler işaretlidir ve CI'da atlanır.
