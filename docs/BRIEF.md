# MevzuatAI — Proje Talimatı

Sen bu projenin baş geliştiricisisin. Aşağıdaki brief'e göre **MevzuatAI** projesini sıfırdan, sistematik ve eksiksiz şekilde geliştireceksin. Kodlama, veri toplama, belge indirme, test, dokümantasyon dahil tüm işleri sen yürüt. Her kilometre taşını bitirip doğruladıktan sonra benden onay beklemeden bir sonrakine geç. Yalnızca gerçekten engellendiğinde dur ve sor (bkz. "Ne zaman durup sormalısın").

---

## 1. Proje özeti

MevzuatAI, Türkiye'deki yükseköğretim mevzuatını (2547 sayılı Kanun'dan fakülte SSS'sine kadar) tek yerde toplayan bir yapay zekâ asistanıdır. Öğrencinin sorusunu yalnızca bu belgelere dayanarak cevaplar ve her cevapta kaynağı **belge + madde + fıkra** düzeyinde gösterir.

Sıradan bir "PDF sohbet botu"ndan farkları:
1. **Normlar hiyerarşisi:** Kanun > Cumhurbaşkanı kararı > YÖK yönetmeliği > üniversite yönetmeliği/yönergesi > fakülte yönergesi/SSS. Çelişki varsa üst normu esas alır ve çelişkiyi işaretler.
2. **Zamana duyarlılık:** Maddelerin yürürlük ve değişiklik tarihlerini tutar; öğrencinin giriş yılına göre geçerli kuralı ve geçiş hükümlerini dikkate alır.
3. **Uydurmama:** Kaynakta karşılığı olmayan soruya "mevzuatta bu konuda hüküm bulunamadı" der.
4. **Kurumsal analitik:** Hangi maddelerin çok sorulduğunu ve belirsiz kaldığını raporlar.

Ekip: Dilara Ertuğrul, Abdulkerim Yılmaz, Furkan Coşkun. Ders kapsamında hem **dijital dönüşüm** hem **Ar-Ge** projesi olarak değerlendirilecek. Bu yüzden ölçülebilir deneyler ve raporlanabilir sonuçlar çalışan üründen daha az önemli değil.

**Bu çalışmanın hedefi:** Faz 1'in tamamı (çalışan asistan + test veri seti + deneyler + rapor taslağı) ve Faz 2'nin altyapısı (yönetici paneli, geri bildirim, sürüm ve çelişki modüllerinin temel hâli).

---

## 2. Kalıcı çalışma kuralları

İşe başlamadan önce bu bölümü `docs/CALISMA_KURALLARI.md` olarak kaydet. Sonraki oturumlar buradan devam edecek.

- **İlerleme dosyaları:** `docs/PLAN.md` (kilometre taşları ve kabul kriterleri), `docs/PROGRESS.md` (ne bitti, ne kaldı, son durum), `docs/DECISIONS.md` (her önemli teknik karar, gerekçesi ve alternatifleri). Her kilometre taşının sonunda güncelle. Yeni bir oturumda önce `docs/CALISMA_KURALLARI.md` ve `docs/PROGRESS.md` dosyalarını oku, kaldığın yerden devam et.
- **Git:** Repo yoksa `git init` yap. Her mantıklı adımda küçük, açıklayıcı commit at (Conventional Commits: `feat:`, `fix:`, `docs:`, `test:`...). Her kilometre taşı bitince etiketle (`git tag m3-parser`). Push yapma, ben yapacağım.
- **Kalite:** Python için `ruff` + `mypy` (makul sıkılıkta) + `pytest`. Her modülün birim testi olsun. Bir kilometre taşını "bitti" saymadan önce testler geçsin ve kabul kriterleri gerçekten doğrulansın. Çıktıyı gözünle kontrol et, örnek sorgular çalıştır.
- **Dürüstlük:** Mevzuat metni, madde numarası, tarih veya cevap **asla uydurma**. Bir belge indirilemezse ya da ayrıştırılamazsa bunu `docs/PROGRESS.md` ve `data/manifest` içinde açıkça kaydet. Sahte veriyle "çalışıyor" gösterme. Testlerde fixture kullanabilirsin, ama gerçek pipeline gerçek veriyle çalışmalı.
- **Yapılandırma:** Gizli anahtarlar yalnızca `.env` dosyasında. `.env.example` ver, `.env` dosyasını `.gitignore`'a ekle.
- **Dil:** Kod, değişken adları ve kod yorumları İngilizce. Kullanıcı arayüzü, cevaplar, dokümantasyon ve rapor Türkçe.
- **Modülerlik:** Her bileşen (LLM, embedding, vektör DB, graf deposu) bir arayüzün (Protocol/ABC) arkasında olsun. Böylece Faz 2-5'te değiştirilebilir. Konfigürasyon `config/*.yaml` + ortam değişkenleri ile yönetilsin.

### Ne zaman durup sormalısın
Yalnızca şu durumlarda dur:
- Ücretli bir API anahtarı ya da hesap gerekiyorsa (önce ücretsiz/yerel alternatifi dene).
- Donanım yetersizse (GPU yoksa, model yüklenemiyorsa). Önce küçük bir model veya CPU moduyla devam etmeyi dene, durumu kaydet.
- Bir kaynak site erişimi engelliyorsa ve elle indirme gerekiyorsa. Bu durumda listeyi `data/MANUAL_DOWNLOADS.md` dosyasına yaz, diğer işlere devam et.
- Geri alınamaz bir işlem söz konusuysa (repo dışındaki dosyaları silmek, sistem ayarı değiştirmek).

Bunların dışında kendi en iyi kararını ver, `DECISIONS.md`'ye yaz ve devam et.

---

## 3. Teknoloji yığını (varsayılan)

Daha iyi bir seçenek bulursan gerekçesiyle değiştirebilirsin; kararı `DECISIONS.md`'ye yaz.

| Katman | Seçim |
|---|---|
| Dil / paket yönetimi | Python 3.11+, `uv` |
| PDF / OCR | PyMuPDF, pdfplumber; taranmış belgeler için Tesseract (`tur` dil paketi) veya ocrmypdf |
| HTML/DOCX | BeautifulSoup/trafilatura, python-docx |
| Embedding | `BAAI/bge-m3` (varsayılan), `intfloat/multilingual-e5-large` (karşılaştırma için) |
| Reranker | `BAAI/bge-reranker-v2-m3` |
| Vektör + hibrit arama | Qdrant (dense + sparse/BM25 hibrit) |
| İlişkisel veri + atıf grafı | PostgreSQL. Faz 1'de atıf grafı PostgreSQL kenar tablosunda tutulur; `GraphStore` arayüzü sayesinde ileride Neo4j adaptörü eklenebilir |
| LLM | Varsayılan yerel: Ollama üzerinden Türkçe'si iyi bir açık model (ör. Qwen veya Gemma ailesinden, donanıma göre 7-14B; mevcut en uygununu seç). Alternatif: `.env` ile OpenAI-uyumlu veya Anthropic API sağlayıcısı. Sağlayıcı tek bir `LLMProvider` arayüzünün arkasında |
| Backend | FastAPI |
| Frontend | React + Vite + TypeScript + Tailwind, Türkçe arayüz |
| Değerlendirme | Kendi metrik betikleri + Ragas (opsiyonel) |
| Çalıştırma | Docker Compose (qdrant, postgres, ollama, api, web); `Makefile` |
| CI | GitHub Actions: lint + test |

---

## 4. Repo yapısı (hedef)

```
mevzuatai/
  README.md
  Makefile
  docker-compose.yml
  .env.example
  config/                 # sources.yaml, models.yaml, app.yaml
  data/
    raw/                  # indirilen orijinal dosyalar (gitignore; manifest commit'lenir)
    processed/            # ayrıştırılmış JSON
    manifest.jsonl        # her belge: url, indirilme tarihi, sha256, tür, katman, durum
    MANUAL_DOWNLOADS.md
  eval/
    datasets/             # TR-YOKMevzuat-QA (jsonl)
    results/              # deney çıktıları
  src/mevzuatai/
    ingest/               # M1: crawler, downloader, change detection
    parse/                # M2: pdf/html -> structured articles
    graph/                # M3: atıf çıkarımı, graf deposu
    index/                # embedding, qdrant, bm25
    retrieval/            # M4: hibrit arama, reranker, atıf genişletme, zaman filtresi
    generation/           # M5: prompt, cevap üretimi, doğrulama, çelişki uyarısı
    api/                  # FastAPI
    analytics/            # M7: soru logları, raporlar
    feedback/             # M8
    eval/                 # metrikler, ablation runner
  web/                    # React arayüzü (öğrenci + yönetici)
  tests/
  docs/
    PLAN.md  PROGRESS.md  DECISIONS.md  ARCHITECTURE.md
    rapor/                # proje raporu taslağı
```

---

## 5. Veri modeli (çekirdek)

- **Document:** id, başlık, tür (kanun / cb_karari / yonetmelik / yonerge / usul_esas / sss / duyuru), katman (1-4), kurum, kaynak_url, resmi_gazete_tarih, resmi_gazete_sayi, kabul_tarihi, yururluk_tarihi, mulga (bool), sürüm listesi, sha256, indirilme tarihi.
- **Article (madde):** id, document_id, bölüm, madde_no (geçici maddeler için `G1` vb.), başlık, tam metin, fıkralar[] → bentler[] → alt bentler[], değişiklik notları (ör. "Değişik: RG-…"), yürürlük başlangıç/bitiş, sayfa numarası, PDF koordinatları (vurgulama için).
- **Chunk:** article veya fıkra düzeyinde indekslenen birim. Metaveri: katman, kurum, tür, tarih aralığı, öğrenci tipi etiketleri (önlisans/lisans/lisansüstü).
- **Edge (atıf grafı):** kaynak_madde → hedef_madde, tür (`atif_yapar`, `degistirir`, `yururlukten_kaldirir`, `dayanagidir`, `celisir`), çıkarım yöntemi, güven.
- **QueryLog:** anonim soru, filtreler, getirilen maddeler, cevap, güven skoru, süre, geri bildirim. **Kişisel veri tutulmaz.**

---

## 6. Kilometre taşları

Sırayla ilerle. Her biri için: uygula → test et → kabul kriterlerini doğrula → `PROGRESS.md` güncelle → commit + tag.

### M0 — Kurulum
- Repo iskeleti, `docs/CALISMA_KURALLARI.md`, `docs/PLAN.md` (bu brief'ten türetilmiş ayrıntılı plan), `uv` projesi, ruff/mypy/pytest, pre-commit, Docker Compose, Makefile (`make up`, `make ingest`, `make index`, `make eval`, `make test`), CI.
- **Kabul:** `make up` ile servisler ayağa kalkıyor, `make test` geçiyor.

### M1 — Veri toplama (belge indirme)
- `config/sources.yaml` içinde kaynakları tanımla ve indir:
  - **Katman 1:** 2547 sayılı Yükseköğretim Kanunu, 2914 sayılı Yükseköğretim Personel Kanunu, öğrencileri ilgilendiren ilgili Cumhurbaşkanı kararları (katkı payı/öğrenim ücreti). Kaynak: mevzuat.gov.tr.
  - **Katman 2:** YÖK'ün yürürlükteki öğrenci ile ilgili yönetmelikleri ve usul-esasları. En az şunlar: önlisans ve lisans düzeyinde geçiş, çift anadal, yan dal ve kredi transferi yönetmeliği; Lisansüstü Eğitim ve Öğretim Yönetmeliği; Yükseköğretim Kurumları Öğrenci Disiplin Yönetmeliği; uzaktan öğretim, yabancı uyruklu öğrenci, değişim programları ile ilgili esaslar. Kaynak: yok.gov.tr mevzuat sayfası ve mevzuat.gov.tr. Listeyi sitedeki güncel mevzuat listesinden **keşfederek** oluştur, ezbere yazma.
  - **Katman 3-4:** Üniversitemizin ve fakültemizin yönetmelik, yönerge ve SSS sayfaları. URL'ler `config/sources.yaml` içinde `TODO` olarak bırakılsın; ben dolduracağım. Ayrıca `data/inbox/` klasörüne elle bırakılan PDF/DOCX dosyalarını da işle.
- Kibar tarayıcı: robots.txt'ye uy, istekler arasında gecikme bırak, tanımlayıcı User-Agent kullan, yeniden deneme ve önbellek ekle.
- Her dosya için `manifest.jsonl` kaydı oluştur. Değişiklik algılama: sha256 değişirse yeni sürüm oluşsun.
- **Kabul:** Katman 1-2'den en az 25 belge indirilmiş ve manifest'te kayıtlı. Başarısız olanlar nedenleriyle listelenmiş.

### M2 — Ayrıştırma ve yapılandırma
- PDF/HTML/DOCX → `Document` + `Article` JSON. Türk mevzuat yapısı için kural tabanlı ayrıştırıcı yaz: `BİRİNCİ BÖLÜM`, `MADDE 5 –` / `Madde 5-`, `GEÇİCİ MADDE 1`, `EK MADDE 3`, fıkralar `(1)`, bentler `a)`, alt bentler `1)`; değişiklik ve mülga notları `(Değişik: … RG-…)`, `(Mülga: …)`, `(Ek: …)`.
- Taranmış PDF'leri algıla, OCR uygula. Kalite düşükse işaretle.
- Ayrıştırıcıyı ayrı, yeniden kullanılabilir bir paket gibi tasarla (Ar-Ge çıktısı olacak).
- **Kabul:** En az 5 farklı belgede madde sayısı orijinalle elle karşılaştırılıp doğrulanmış (test olarak eklenmiş). Ayrıştırma başarı raporu `docs/` altında.

### M3 — Atıf grafı
- Regex + gerekirse LLM yardımıyla atıfları çıkar ("2547 sayılı Kanunun 44 üncü maddesinin (c) bendi", "bu Yönetmeliğin 12 nci maddesi", "… Kanunun 5 inci maddesine göre"). Hedef maddeye çöz. Çözülemeyenleri kaydet.
- Değişiklik ve yürürlükten kaldırma ilişkileri.
- **Kabul:** Çıkarılan atıflardan 50'lik rastgele örnek elle kontrol edilmiş; doğruluk oranı raporlanmış.

### M4 — İndeksleme ve getirme
- Üç bölütleme stratejisi uygulanabilir olsun: `fixed` (sabit token), `paragraph`, `article` (madde/fıkra bazlı, varsayılan). Bu, AR-1 deneyi için gerekli.
- Hibrit arama (dense + sparse) → reranker → atıf genişletme (getirilen maddenin atıf yaptığı maddeleri ekle) → normlar hiyerarşisine göre sıralama/etiketleme.
- Filtreler: katman, kurum, öğrenci tipi, **referans tarihi** (öğrencinin giriş yılına göre yürürlükteki sürüm).
- Sorgu genişletme: öğrenci dilini mevzuat terimine eşleyen küçük bir eşanlamlılar sözlüğü (`config/synonyms.yaml`: "tek ders" → "tek ders sınavı", "kaydım silinir mi" → "kaydın silinmesi/ilişik kesme", "azami süre" vb.).
- **Kabul:** Elle yazılmış 20 soruluk duman testinde doğru madde ilk 5 sonuç içinde.

### M5 — Cevap üretimi ve doğrulama
- Sistem istemi: yalnızca verilen maddelerden cevap ver; her iddianın yanına `[Belge kısa adı, md. X/f. Y]` biçiminde kaynak koy; kaynak yoksa "Mevzuatta bu konuda hüküm bulunamadı" de; hukuki danışmanlık olmadığını belirt; kesin karar gerektiren durumlarda ilgili birime yönlendir.
- **Doğrulama katmanı:** Cevabı cümlelere böl. Her cümlenin atıf yaptığı maddeyle desteklenip desteklenmediğini LLM-hakem veya NLI ile kontrol et. Desteklenmeyen cümleyi çıkar ya da işaretle. Güven skoru hesapla.
- **Çelişki uyarısı:** Aynı konuda farklı katmanlardan, farklı hüküm içeren maddeler gelirse üst normu öne al ve uyarı göster.
- API: `POST /api/ask` → cevap, kaynaklar (madde metni, belge, sayfa, URL), güven, uyarılar. Uzun cevaplar için streaming.
- **Kabul:** Duman testinde cevapların hepsi kaynaklı. Cevapsız 5 soruda sistem "bulunamadı" diyor.

### M6 — Arayüz
- Öğrenci ekranı: sohbet; cevabın yanında tıklanabilir madde kartları; kaynak PDF'te ilgili sayfayı açma ve vurgulama; isteğe bağlı "giriş yılı / program türü" seçimi; her cevapta 👍/👎 ve "yanlış kaynak" bildirimi; sabit uyarı metni.
- Mevzuat tarayıcı: katman/kurum bazında belge listesi, madde görünümü, atıf bağlantılarıyla maddeler arası gezinme, iki sürüm arasında fark görünümü.
- Erişilebilir, mobil uyumlu, sade tasarım.
- **Kabul:** Uçtan uca demo: soru sor → cevap + kaynak kartı → PDF'te ilgili sayfa.

### M7 — Yönetici paneli ve analitik (Faz 2 temeli)
- Basit giriş (yerel kullanıcı + parola hash'i; tek admin rolü yeterli).
- Belge yönetimi: yükleme, yeniden işleme, yayından kaldırma.
- Panolar: en çok sorulan konular, cevaplanamayan sorular, düşük puanlı cevaplar, "kafa karıştıran maddeler", çelişki raporu, değişen belgeler.
- **Kabul:** Panolar gerçek soru loglarından besleniyor.

### M8 — Geri bildirim ve regresyon
- Geri bildirimler kaydedilsin; adminin düzelttiği cevaplar `eval/datasets/feedback_candidates.jsonl` dosyasına aday olarak düşsün.
- Belge veya sürüm değişince değerlendirme setini otomatik yeniden çalıştıran komut (`make eval-regression`).

### M9 — Değerlendirme veri seti (TR-YOKMevzuat-QA)
- Format (jsonl): `id, soru, beklenen_cevap, kaynak_maddeler[], zorluk, tip (tek_madde | cok_madde | tarihe_bagli | cevapsiz | celiskili), referans_tarihi?, dogrulandi (bool), notlar`.
- Hedef 500 soru. Senin yapacağın: maddelerden **taslak** soru-cevap çiftleri üret ve hepsini `dogrulandi: false` olarak işaretle. Ayrıca ekibin etiketleyebileceği basit bir etiketleme arayüzü veya script hazırla (iki etiketleyici + uyuşmazlık çözümü + Cohen's kappa hesabı). **Doğrulanmamış soruları gerçek sonuç olarak raporlama.** Raporlarda doğrulanmış ve taslak alt kümeyi ayrı göster.
- Cevapsız ve tarihe bağlı alt kümeler en az 50'şer soru olsun.

### M10 — Ar-Ge deneyleri
`make eval EXP=<ad>` ile tekrarlanabilir deney koşucusu. Her deney `eval/results/<tarih>_<ad>/` altında config, ham çıktı, metrik tablosu (CSV + Markdown) ve grafikler üretsin.
- **AR-1:** Bölütleme karşılaştırması (fixed / paragraph / article) → Recall@k, MRR, nDCG, atıf doğruluğu.
- **AR-2:** Embedding (bge-m3 vs multilingual-e5) × arama (dense / sparse / hibrit) × reranker (var/yok).
- **AR-3:** Tarihe duyarlı getirme; tarih filtresi açık ve kapalı.
- **AR-4:** Çelişki tespiti; aynı konudaki alt-üst norm madde çiftlerinde NLI/LLM sınıflandırma; precision/recall (etiketli küçük set üzerinde).
- **AR-5:** Doğrulama katmanı açık ve kapalı → uydurma oranı, cevapsız sorularda doğru reddetme oranı.
- **Ablation:** temel → +madde bölütleme → +hibrit → +reranker → +atıf genişletme → +doğrulama.
- **Kabul:** Tüm deneyler tek komutla yeniden üretilebiliyor. Sonuçlar `docs/rapor/sonuclar.md` içinde tablolaştırılmış.

### M11 — Dokümantasyon, rapor ve teslim
- `README.md`: kurulum, çalıştırma, mimari şeması (Mermaid), ekran görüntüleri.
- `docs/ARCHITECTURE.md`: modüller, veri akışı, arayüzler, genişletme noktaları (Faz 2-5).
- `docs/rapor/`: proje raporu taslağı (Türkçe): özet, giriş, problem, literatür (RAG, hukuki NLP, Türkçe NLP; gerçek ve doğrulanabilir kaynaklar, uydurma atıf yok, emin olmadığın kaynağı `[KAYNAK GEREKLİ]` diye işaretle), yöntem, sistem, deneyler, sonuçlar, dijital dönüşüm katkısı, KVKK ve etik, sınırlılıklar, gelecek çalışmalar.
- `docs/demo_senaryosu.md`: 5 dakikalık canlı demo akışı ve örnek sorular.
- Son kontrol: temiz bir klonda `make up && make ingest && make index && make eval` uçtan uca çalışıyor.

---

## 7. KVKK, etik ve güvenlik

- Soru loglarında kişisel veri tutma. Öğrenci numarası, ad gibi kalıpları loglamadan önce maskele.
- Her cevapta: "Bu yanıt bilgilendirme amaçlıdır, resmî görüş değildir. Kesin bilgi için öğrenci işleri ile iletişime geçin."
- Yerel LLM varsayılan. Harici API kullanılırsa yalnızca `.env` ile açılsın ve arayüzde belirtilsin.
- Bağımlılıkları güvenilir kaynaklardan (PyPI, npm, resmî Docker imajları, Hugging Face resmî model depoları) kur.

---

## 8. Başla

1. Bu dosyayı repo köküne `docs/BRIEF.md` olarak kaydet. Bölüm 2'yi `docs/CALISMA_KURALLARI.md` olarak çıkar.
2. Makinenin durumunu kontrol et (Python, Docker, GPU, disk) ve `docs/PROGRESS.md` dosyasına yaz.
3. `docs/PLAN.md` dosyasını oluştur. Bana tek mesajlık kısa bir özet ver (stack, olası engeller), sonra beklemeden M0'dan başla.
4. Her kilometre taşı sonunda 3-5 satırlık durum özeti yaz ve sonrakine geç.
