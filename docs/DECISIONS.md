# Teknik Kararlar

Biçim: **Karar** — gerekçe — alternatifler.

## D-001 · Repo kökü = çalışma klasörü (2026-12-03)
Ekip isteğiyle proje doğrudan `Dijital Proje/` klasörüne kuruldu; brief'teki `mevzuatai/` alt klasörü açılmadı. Python paketi yine `src/mevzuatai/`.

## D-002 · Ollama host üzerinde, Docker'da değil (2026-12-03)
macOS'ta Docker container'ları Apple Silicon GPU'suna (Metal) erişemez; Ollama container içinde yalnızca CPU ile çalışır ve 7B model için çok yavaştır. Host'ta Ollama 0.32.5 ve `qwen2.5:7b` zaten kurulu. API container'ı `host.docker.internal:11434` üzerinden erişir. Compose'da `ollama` servisi `--profile ollama` ile Linux/GPU sunucular için opsiyonel bırakıldı.
Alternatif: Ollama container (CPU) — reddedildi, yavaş.

## D-003 · Docker izolasyonu (2026-12-03)
Makinede başka projelere ait (durmuş) container ve volume'lar var. Compose proje adı `mevzuatai`, tüm kaynaklar `mevzuatai-` önekli; Postgres host portu `5433` (5432 Postgres.app'te). Diğer Docker kaynaklarına dokunulmaz.

## D-004 · Varsayılan LLM: qwen2.5:7b (2026-12-03)
18 GB birleşik bellek; bge-m3 (~2.3 GB) + reranker (~2.3 GB) ile birlikte 7B Q4 model (~4.7 GB) sığar. Qwen2.5 Türkçe'de llama3.2:3b'den belirgin şekilde iyi. 14B model bellek baskısı yaratır. `config/models.yaml` ile değiştirilebilir.

## D-005 · Belge keşfi: resmî listeler + mevzuat.gov.tr araması + anahtar kelime filtresi (M1)
Katman 2 listesi ezbere yazılmadı. Keşif noktaları: YÖK Eğitim-Öğretim Dairesi "Mevzuat",
"Öğrencilerle İlgili İş ve İşlemler" ve "İlkeler" sayfaları, YÖK ana mevzuat sayfası ve
mevzuat.gov.tr başlık araması (`/Anasayfa/MevzuatDatatable`). Öğrenciyle ilgisiz belgeler
(personel, teşkilat, döner sermaye, kuruma özel askerî/kolluk yönetmelikleri…) `config/sources.yaml`
içindeki dışlama/dahil etme listeleriyle elenir. Her elenen aday gerekçesiyle
`docs/ingest_report.md`'de listelenir. Aynı yönetmelik hem Resmî Gazete ilk yayımı hem konsolide
metin olarak bulunursa konsolide mevzuat.gov.tr metni tercih edilir.
Alternatif: elle hazırlanmış sabit liste. Brief keşif istediği için reddedildi.

## D-006 · "Yükseköğretim Kurumları Öğrenci Disiplin Yönetmeliği" bulunamadı (M1)
mevzuat.gov.tr'de "Öğrenci Disiplin" başlık araması yalnızca kuruma özel (TSK, ceza infaz,
konservatuvar) yönetmelikleri döndürdü; YÖK listelerinde de yok. Öğrenci disiplin hükümleri
2547 sayılı Kanunun 54. maddesinde (7437 s. Kanunla 2023'te değişik) yer alıyor ve sistemde
mevcut. Yönetmeliğin yürürlükten kalkmış olduğu **tahmin edilmedi/iddia edilmedi**. Ekip resmî
kaynaktan teyit etmeli; bulunursa `data/inbox/`'a bırakılabilir.

## D-007 · Ayrıştırmada birincil metin kaynağı HTML, konum kaynağı PDF (M2)
mevzuat.gov.tr'nin Word'den dışa aktarılmış HTML metni paragraf (`<p>`) sınırlarını korur.
PDF satırlarından paragraf çıkarmak ise iki yana yaslı metin ve sayfa sonları nedeniyle gürültülüdür.
Bu yüzden madde/fıkra yapısı HTML'den çıkarılır, sayfa numarası ve vurgulama koordinatı orijinal
PDF'te madde başlığı aranarak eşlenir (`parse/locate.py`). HTML'i olmayan belgeler (YÖK usul-esasları)
PDF satırlarından (girinti, işaret ve satır sonu sezgileriyle), taranmış PDF'ler Tesseract
(`tur`) OCR ile işlenir.

## D-008 · PDF'i olmayan 9 yönetmelik (M1/M2)
mevzuat.gov.tr bazı eski yönetmelikler için yalnızca `.doc` ve HTML sunuyor (PDF bağlantısı yok,
tahmin edilen PDF URL'si 302 döndürüyor). Bunlarda birincil kaynak resmî HTML metnidir, `.doc`
arşiv olarak saklanır. Arayüz bu belgelerde PDF sayfası yerine HTML madde görünümüne yönlendirir.
LibreOffice ile `.doc`→PDF dönüştürmesi ek bağımlılık getirdiği için yapılmadı.

## D-009 · Zamana duyarlılık modeli (Faz 1 yaklaşımı) (M2)
mevzuat.gov.tr yalnızca güncel konsolide metni verir; maddelerin eski metinleri yoktur.
Faz 1'de her madde için `valid_from` = madde ve fıkra değişiklik notlarındaki (Değişik/Ek)
en son tarih, not yoksa belgenin RG/yürürlük tarihidir. `valid_to` yalnızca mülga maddelerde
doludur. Böylece öğrencinin referans tarihinden **sonra** değişmiş bir madde tespit edilip
"bu hüküm giriş yılınızdan sonra değişti; önceki metin sistemde yok" uyarısı verilebilir.
Eski metinler uydurulmaz. Gerçek sürüm geçmişi, belgeler yeniden indirilip sha256 değiştikçe
`DocumentVersion` olarak birikir.

## D-010 · Madde numaralandırma kuralları (M2)
`G` = geçici, `E` = ek (ör. `G1`, `E3`, `53/A`). Ana kanuna işlenemeyen hükümler, değiştiren
kanunun numarasıyla `X2880-G1` biçiminde tutulur. Numarasız "Geçici Madde –" için `G0.1`,
`G0.2`… kullanılır. Kaynakta aynı numara iki kez geçerse (2547 geç. 30, 34) ikinci kimlik `~2`
ekini alır. Madde yerine numaralı bentlerle yazılmış YÖK ilke/esas belgelerinde bentler
madde sayılır (`A-3` = A bölümü 3. bent). Hiç yapı bulunamazsa başlık/paragraf bazlı `B1`, `B2`…
bölümleri oluşturulur ve raporda işaretlenir.

## D-011 · Atıf grafı: regex tabanlı çözücü, dış düğümler, iki aşamalı doğrulama (M3)
Atıf çıkarımı tamamen kural tabanlıdır (`graph/citations.py`): kanun numarası, bağlamsal "bu/aynı",
zincir ve liste atıfları, başlıkla anılan korpus belgeleri. Değiştiren işlemler korpusta olmadığından
`ext:kanun:<no>:md<n>` / `ext:rg:<tarih>:<sayı>` dış düğümleriyle temsil edilir. Grafik hem JSONL
(çevrimdışı/tekrarlanabilir) hem PostgreSQL `edges` tablosu olarak saklanır. Doğruluk iki ayrı 50'lik
örnekle ölçüldü. İlki hataları bulmak için kullanıldığından raporlanan değer ikinci, bağımsız
örnektir (%90). LLM destekli çözümleme Faz 2'ye bırakıldı: regex ile %90 kabul için yeterli, LLM
çağrısı ise tekrarlanabilirliği düşürüyor.
Alternatifler: LLM ile tam çıkarım (yavaş, deterministik değil), Neo4j (Faz 1'de gereksiz bağımlılık).

## D-012 · Getirme hattı (M4)
Dense `bge-m3` + Türkçe BM25 (F5 kök kısaltma, Qdrant IDF değiştiricisi) RRF ile birleştirilir;
madde düzeyinde toplanıp `bge-reranker-v2-m3` ile yeniden sıralanır; ardından atıf grafından en fazla
4 madde eklenir. Reranker'a **genişletilmiş sorgu** verilir: öğrenci asistanı bağlamında eşanlamlı
terimler (ör. "kınama" → "öğrenci disiplin cezası") personel hükümleri yerine öğrenci hükümlerini öne
çıkarır. Duman testinde etkisi: MRR 0,854 → 0,850 (fark yok), "kınama" sorusunda md. 54 birinci sıraya
yükseldi. Alternatif: yalnızca dense (AR-2'de ölçülecek); BGE-M3'ün kendi sparse çıktısı (FlagEmbedding
bağımlılığı ve indeks boyutu nedeniyle Faz 1'de BM25 tercih edildi).

## D-013 · Cevap üretimi: kısa kaynak etiketleri + deterministik atıf biçimi (M5)
LLM'den `[K1]`, `[K1, f.2]` etiketleri istenir. Brief'in `[Belge kısa adı, md. X/f. Y]` biçimine
dönüşümü kod yapar (`render_citations`). Gerekçe: 7B yerel model uzun atıf biçimlerini tutarlı
üretemiyor ve madde numarası uydurabiliyor; etiket→madde eşlemesi deterministik olduğundan atıftaki
belge/madde numarası uydurulamaz. Küçük modelin ürettiği varyantlar (`[1, f.2]`, `[K2, md.18]`)
toleranslı regex ile yakalanır.
İstem: talimatlar kaynaklardan önce; tek bir "biçim örneği" **korpus dışı uydurma bir kütüphane
yönergesiyle** verilir. Mevzuattan alınan örnek cevaplar modelce kopyalandı (gözlendi), soyut
şablon ise kaliteyi düşürdü. "BULUNAMADI" kuralı yalnızca "hiçbir kaynak ilgili değilse" koşuluyla ve
bir kez verilir; kullanıcı mesajının sonunda tekrar edilince 7B model cevap kaynakta olsa bile
BULUNAMADI yazıyordu (gözlendi).
Kaynak seçimi: önce alaka skoruna göre (en iyinin %15'inden zayıflar elenir, en fazla 6), sonra norm
hiyerarşisine göre sıralama. Yalnızca hiyerarşiye göre sıralamak ilgisiz kanun maddelerini K1 yapıyordu.

## D-014 · Doğrulama katmanı: hibrit (kural + LLM hakem) (M5)
Cevap cümlelere bölünür. Her etiketli cümle için önce deterministik kural uygulanır: cümledeki tüm
sayılar (rakam/yazıyla) atıf yapılan **tek bir fıkrada** geçmeli ve içerik köklerinin ≥%60'ı o fıkrada
bulunmalı. Kuralı geçemeyenler LLM hakemine (aynı yerel model, JSON çıktı) gider. Desteklenmeyen ve
etiketsiz cümleler çıkarılır; "öğrenci işlerine danışın" türü tavsiye cümleleri korunur. Güven skoru =
0,6 × desteklenen cümle oranı + 0,4 × en iyi reranker olasılığı.
Gerekçe: 7B hakem doğru cümleleri de reddedebiliyordu (gözlendi: "yedi yıl" cümlesi). Kural hem yanlış
negatifleri hem gecikmeyi azaltır. Kuralın madde yerine fıkra düzeyinde çalışması, uzun maddelerde genel
kelimelerin her zaman örtüşmesini engeller. AR-5'te `none` / `rule` / `llm` / `hybrid` karşılaştırılır.
Reranker çıktısı sentence-transformers'ta sigmoid uygulanmış olasılıktır; "getirme boş" eşiği 0,02.

## D-015 · GitHub organizasyonu ve repo düzeni
Kod `dijital-proje/yonetmelik-asistani` adresinde **public** olarak yayımlandı (ürün adı "Yönetmelik
Asistanı"; Python paket adı `mevzuatai` olarak kaldı, yeniden adlandırma gereksiz kırılma yaratırdı).
Kaynak kod MIT lisanslı; ham mevzuat dosyaları repoya girmez, yalnızca `data/manifest.jsonl` tutulur.
`main` korumalı: PR + CI + en az bir onay zorunlu, squash merge. Kalan kilometre taşları issue olarak
açıldı. Yinelenen `PROJE_BRIEF.md` kaldırıldı (`docs/BRIEF.md` ile birebir aynıydı).

## D-016 · Doğrulama sonrası onarım: yanlış kullanılan kaynak olmadan yeniden üretim (M5/M6)
Doğrulayıcı bir cümleyi reddettiğinde, o cümlenin dayandığı ama desteklenen hiçbir esaslı cümlenin
kullanmadığı kaynaklar bağlamdan çıkarılır ve cevap **bir kez** sıfırdan üretilir. Yeni taslak ancak
daha az desteklenmeyen cümle içeriyor ve en az bir esaslı cümlesi destekleniyorsa kullanılır; kullanıcıya
"cevap yeniden üretildi" uyarısı gösterilir (`GenerationConfig.repair`, varsayılan açık). Ek olarak:
(a) bir önceki cümlesi reddedilmiş ve ona gönderme yapan ("Bu süre …", "Söz konusu hak …") cümle de
çıkarılır; (b) geriye yalnızca tavsiye cümlesi kalırsa cevap "bulunamadı"dır; (c) kural denetimi desteği
hangi fıkrada/bentte bulduysa atıf o fıkrayı gösterir (2547 md. 44 için "f. c"), tavsiye cümlelerinden ve
maddede olmayan fıkra numaralarından fıkra etiketi silinir.
Gerekçe (2026-12-12 tarayıcı demosu): "Dört yıllık lisansı en fazla kaç yılda bitirmeliyim?" sorusunda
bağlamda md. 44/c "azami yedi yıl" varken qwen2.5:7b, vakıf usul-esaslarındaki altı yıllık programlara ait
"on iki yarıyıl"ı yazdı. Doğrulayıcı bunu çıkardı ama geriye "Bu süre içinde tamamlamanız zorunludur" gibi
içeriksiz bir cevap kaldı. Denenen alternatifler: aynı bağlamla "şu cümle desteklenmiyor, yeniden yaz"
takip mesajı → model ya BULUNAMADI dedi ya da başka bir yanlış sayı ("sekiz yıl") üretti; kaynağı çıkarıp
yeniden üretmek doğru cevabı verdi. Maliyet: yalnızca reddedilen cümle olduğunda bir ek üretim (~5–8 sn).
AR-5 ablasyonunda `repair` açık/kapalı ayrıca ölçülebilir.

## D-017 · Çelişkili soru taslakları korpusun izin verdiği kadar: 36 (hedef 70) (M9)
`dataset-generate` çelişkili aday çiftleri, farklı katmanlardaki iki madde arasındaki çözülmüş atıf
kenarlarından (`ATIF_YAPAR`) kurar. 2026-12-18 itibarıyla korpusta bu türden yalnızca **36** çift var;
36'sı da denendi, 2'sinde model geçerli JSON üretmedi, **34** taslak kaldı. Toplam taslak 500 değil **464**
(tek madde 250, çok madde 60, tarihe bağlı 60, cevapsız 60, çelişkili 34).
_Güncelleme 2026-12-20 (D-018):_ yeniden üretimde 36 çiftin 36'sı da taslak verdi; güncel toplam **466**.
Hedefe ulaşmak için atıf bağlantısı olmayan rastgele çiftler eklenmedi: çelişki adayı olmaları için bir
gerekçe yok ve AR-4 ölçümünü şişirir. Alternatifler: `DAYANAGIDIR` kenarlarını da aday saymak (çoğu belge
düzeyinde, madde hedefi yok), Katman 3-4 belgeleri geldikten sonra üretimi yeniden çalıştırmak (komut
kaldığı yerden devam eder, eksik 36'yı yeni çiftlerden tamamlar). İkincisi tercih edildi.

## D-018 · Taslak üretimi: kaynak bazlı tekilleştirme ve istem sızıntısı filtresi (M9)
2026-12-18 taslak setinde (464) iki hata bulundu: (1) **82 tek madde sorusu aynı maddeyi ikinci kez
kullanıyordu** (250 soruda 168 farklı madde). Üretim yarıda kalıp yeniden başlatılınca sabit tohumlu karıştırma
aynı sıradan başlıyor, yinelenme yalnızca soru *metnine* göre engellendiği için aynı madde farklı cümleyle
tekrar soruluyordu (2026-12-08'deki ilk 105 taslak böyle çoğaldı). (2) **13 cevapsız soruda istem iskeleti
sızmıştı** ("Kampüste varyasyon 51 ile ilgili …"): çeşitlilik için gönderilen "(varyasyon i)" sayacı soruya
kopyalanıyordu.
Düzeltme: üretici, çıktı dosyasındaki `(tip, sıralı kaynak maddeler)` anahtarlarını okuyup bu kaynakları
LLM'e göndermeden önce eler; aynı madde farklı tiplerde (ör. tek madde ve tarihe bağlı) kullanılabilir.
Cevapsız sorular sayaç yerine doğal bir odak ("ne zaman", "ücreti ne kadar" …) ile çeşitlendirilir; iskelet
sözcükleri içeren soru reddedilir. Soru kimlikleri en büyük mevcut kimlikten devam eder (öğe silinince
çakışma olmaz). Veri: tekrarlı 127 taslak ve sızıntılı 9 taslak çıkarıldı (ilk üretilen korundu), eksikler
kullanılmamış maddelerden üretildi (uygun madde: 646). Sonuç **466** taslak, her tipte kaynak tekrarı 0.
Alternatif: aynı maddeye ikinci soru kabul etmek; değerlendirmeyi az sayıda maddeye yığar ve Recall@k'yı
şişirir, reddedildi.

## D-019 · Manifest: temiz klonda içerik aynıysa sürüm artmaz (M1/M8)
Manifest ham dosya yolunu mutlak tutar ve ham dosyalar git'e girmez. Başka bir makinede `ingest`
çalışınca kayıtlı yol yoktu, içerik (sha256) aynı olduğu hâlde 35 belgenin hepsi "YENİ SÜRÜM" (v2) sayıldı;
geçmişe başka bir kullanıcının diskindeki v1 yolu yazıldı. Bu, sürüm farkı görünümünü ve M8 regresyon
tetikleyicisini yanıltır. Düzeltme: sha256 aynı ve dosya yoksa içerik aynı sürüm numarasıyla yeniden yazılır,
sürüm/geçmiş değişmez. Kalıcı çözüm (yolları `data/` göreli saklamak) parse, API ve sürüm modülünü
etkilediği için ayrı iş olarak bırakıldı.

## D-020 · Devam ettirilebilir deney koşucusu (M10)
AR-1..AR-5 ve ablation tek makinede ~6–7 saat sürüyor (yerel 7B LLM ile cevap başına 8–25 sn,
reranker'lı her getirme varyantı ~14 dk). Ekip bunu tek oturumda bitiremiyor. Koşucu artık her
deney klasörüne `checkpoint.jsonl` yazar: biten metrik satırları, her üretim sorusunun metrik
katkıları ve her AR-4 çiftinin tahmini. Aynı yapılandırmayla yeniden başlatılınca `metrics.md`'si
olmayan son klasör (tarih farklı olsa da) devam ettirilir. Yapılandırma değiştiyse ya da son
çalıştırma bitmişse temiz başlanır; böylece aynı gün yeniden çalıştırılan bir deney eski satırları
ikilemez. Kayıp en fazla o anki getirme varyantı ya da tek cevaptır. Üretim modelleri yalnızca
önbellekte olmayan bir soru varsa yüklenir. `raw.jsonl` gzip'lenerek (`raw.jsonl.gz`) commit'lenir;
`raw.jsonl` ve `checkpoint.jsonl` git dışıdır.
Alternatifler: Colab GPU (2–3 kat hızlı ama oturum süresi sınırlı, korpus ve servisler her seferinde
yeniden kurulmalı, süreler hedef ortamla kıyaslanamaz); deneyi küçük `--max-items` parçalarına
bölmek (alt küme ortalamalarını bozar). Reddedildi.

## D-021 · Kesin deneyler öncesi ölçüm düzeltmeleri ve etiketleme sayfası (M10, 2026-12-25)
21–24 Aralık ön çalıştırmasında dört ölçüm sorunu bulundu ve etiketleme sonrası kesin çalıştırmadan önce düzeltildi:
1. **Örnekleme:** üretim deneyleri dosyadaki ilk 40 soruyu alıyordu, hepsi tek madde tipindeydi. Artık
   soru tipleri setteki paylarıyla orantılı seçilir (en büyük kalan yöntemi; taslak sette 25 tek madde, 6 çok
   madde, 6 tarihe bağlı, 3 çelişkili). Tip içinde sıra, kimliğin sha256 özetidir: tekrarlanabilir ve
   etiketlemede elenen sorulardan az etkilenir. Alternatif: tip başına eşit sayı; tip kıyasına uygun ama
   ortalama, getirme tablolarıyla aynı kitleyi temsil etmez. Reddedildi.
2. **Referans tarihi:** üretimde `referans_tarihi` cevap servisine verilmiyordu; artık veriliyor.
3. **Kırpılan maddeler:** AR-4'te LLM'e, terminal etiketlemede insana maddenin yalnız ilk 1.500 karakteri
   gösteriliyordu (2547 md. 54: ~17.000 karakter). Artık tam metin; AR-4 için Ollama bağlamı 16.384 token.
4. **Veri parmak izi:** soru setinin özeti deney yapılandırmasına yazılır; set değişince yarım kalmış
   eski çalıştırma devam ettirilmez.

**Etiketleme:** `mevzuatai label-page` kurulum gerektirmeyen tek bir HTML üretir (36 çift + 466 soru, tam madde
metinleri, uzlaşma modu). Modelin AR-4 tahminleri yanlılık yaratmaması için gösterilmez. `ar4-finalize` yalnızca
iki kişinin uzlaştığı ya da birlikte çözdüğü çiftlere etiket yazar. `label-finalize` artık farklı düzeltmeleri
ve farklı soru tiplerini uyuşmazlık sayar (önceden ilk etiketleyicininki sessizce kullanılıyordu).

## D-022 · Zaman kısıtı nedeniyle yapay zekâ etiketleri, ayrı alt küme olarak (M9/M10, 2026-12-25)
Ekibin iki insan etiketleyiciyle 466 soru ve 36 çifti etiketlemeye zamanı yok. Karar: etiketleme tek bir yapay zekâ
etiketleyiciyle yapıldı ve **insan doğrulaması gibi sunulmuyor**.
- Sorular kaynak maddeleriyle karşılaştırıldı: 122 kabul, 205 düzeltme, 139 ret → `tr_yokmevzuat_qa_yz.jsonl` (327 soru).
  1.000 karakterden uzun maddelerde soruyla en ilgili bölümler okundu; şüpheli görülenlerde tam metne bakıldı.
- Yalnızca dayanak ya da atıf nedeniyle eklenmiş ikinci kaynaklar çıkarıldı; bu yüzden çok maddeli (11) ve çelişkili (2) soru azaldı.
- AR-4: 36 çift tam metinle etiketlendi: 2 çelişki, 31 çelişki yok, 3 kararsız (hesaba katılmaz).
- `dogrulandi` alanı false kalır; deneylerde alt küme adı `yapay_zeka`dır, AR-4 satırında `etiket_kaynagi` yazar.
  İnsan etiketleri eklenirse kod kendiliğinden onları kullanır.
**Sınırlılıklar (raporda yazılmalı):** tek etiketleyici, kappa hesaplanamaz; soruların çoğunu etiketleyici yeniden yazdı;
bozuk sorular elendiği için sonuçlar taslak setten yüksek çıkabilir ve onunla doğrudan kıyaslanamaz; AR-4'te yalnızca
2 pozitif örnek var, precision/recall yalnızca gösterge niteliğindedir.
Alternatif: en az bir insan etiketleyici eklemek. Zaman bulunursa önce rastgele bir alt örneklem etiketlenmeli.

## D-023 · Son çalıştırmada bulunan iki ölçüm hatası (M10, 2026-12-26)
1. **AR-4 ayrıştırma:** model JSON anahtarını bazen `çelişki` diye yazıyor; kod yalnızca `celiski` arıyordu ve 36 cevabın 17'si
   geçersiz sayılmıştı. Ayrıştırıcı ikisini de kabul ediyor. Kayıtlı ham cevaplar yeniden okundu, model yeniden çalıştırılmadı.
2. **Sayı uydurma ölçüsü:** soruda ya da kanun/madde numarasında geçen sayılar ile yazıyla yazılmış sayılar uydurma
   sayılıyordu. Ham ölçü korunup yanına `sayi_uydurma_net` eklendi. 25–26 Aralık sonuçlarında bu sütun kayıtlı cevaplardan
   hesaplandı; aynı yöntemle ham ölçünün birebir yeniden üretildiği kontrol edildi.
Sonuç: doğrulama katmanının uydurmayı azalttığı yönündeki ön bulgu geri çekildi.

## D-024 · "Bulunamadı" eşiği 0,02 → 0,20 (M10, 2026-12-26)
AR-5'te yanlış cevaplanan 4 cevapsız soruda en iyi reranker puanı 0,09'un altındaydı, ama 0,02 eşiğini geçtiği için cevap
üretiliyordu. Eşik 0,20 yapıldı; altında LLM çağrılmadan "bulunamadı" denir. Eşik bu sorulara bakılarak seçildiği için
seçimde görülmemiş ("ayrılmış") sorular ayrı ölçüldü (`mevzuatai eval ret` → `eval/results/2026-12-26_ret_esigi/`):

| Sorular | Doğru ret, eski | Doğru ret, yeni | Eşikte yanlış ret |
|---|---|---|---|
| geliştirme (22 cevapsız, 90 cevaplanabilir) | 17 | 21 | 0 |
| **ayrılmış** (32 cevapsız, 208 cevaplanabilir) | 28 | **28** | 0 |

**Sonuç:** değişiklik zararsız, ama ayrılmış sorularda **doğru ret oranını artırmadı**. Orada eşiğin yeni yakaladığı 4 soruyu
LLM zaten reddediyordu; kazanç yalnızca LLM çağrısının atlanması. Kalan 5 yanlış cevabın puanı 0,26–0,65 arasında.
Alternatif: eşiği daha da yükseltmek. 0,30'da en düşük puanlı cevaplanabilir soru (0,297) kaybedilir ve hatalar yine
bitmez; ayrıca eşik ayrılmış sorulara göre ayarlanmış olur. Reddedildi. Kalan hatalar için "kaynak bu soruyu yanıtlıyor mu"
denetimi gerekir; yapılmadı.

## D-025 · Fırat Üniversitesi yönetmeliği ve üniversite seçimi (2026-12-26)
Vize oranı, devamsızlık, bütünleme gibi soruların cevabı ulusal mevzuatta değil, üniversite yönetmeliğindedir. İlk katman 3
belgesi olarak Fırat Üniversitesi Ön Lisans ve Lisans Eğitim-Öğretim Yönetmeliği (RG 8/7/2024, 32596; 49 madde) eklendi.
- **Doğru metin:** mevzuat.gov.tr'deki 18550 numaralı metin 2013 tarihlidir ve bu yönetmeliğin 47. maddesiyle kaldırılmıştır.
  Kaynak bu yüzden Resmî Gazete sayfasıdır; sonraki değişiklikler elle izlenmelidir. PDF olmadığı için kartta "Resmî metni aç" çıkar.
- **Üniversite kapsamı:** katman 3–4 belgeleri yalnızca o üniversite seçilince aranır; seçilmezse yalnızca ulusal mevzuat.
  Atıf genişletme de aynı kurala uyar. Tek üniversite yüklüyken formda o seçili gelir.
- **Sıralama:** üniversite belgeleri normlar hiyerarşisinde bütün ulusal belgelerin altındadır.
- **Giriş yılı:** yeni üniversite yönetmeliği eskisini bütünüyle kaldırdığı için giriş yılından yeni diye gizlenmez, uyarıyla gösterilir.
- **Genişletilmiş arama:** seçilen program türü/giriş yılı ile sonuç çıkmazsa bu süzgeçler olmadan bir kez daha aranır ve cevapta
  kuralın hangi düzey için geçerli olduğu yazılır. Önceden "lisans" seçiliyken lisansüstü soruları "bulunamadı" veriyordu.
- **Deneyler:** AR-1..AR-5 ve ablation 35 ulusal belgeyle yapıldı, değiştirilmedi. Üniversite seçilmeyen aramalar yeni belgeyi görmez;
  yine de BM25 ağırlıkları ve eklenen eşanlamlılar küçük fark yaratabilir. Bu, `mevzuatai eval ret` ile ayrıca ölçülür
  (`…_ret_esigi_universiteli`). Yalnızca `article/bge-m3` indeksi güncellenir; diğer deney indeksleri 35 belgeyle kalır.
- **Kapsam dışı:** Senato Esasları ve yönergeler. "Tek ders" gibi Senato'ya bırakılan konularda sistem hâlâ cevap veremez.
Alternatif: bütün üniversiteleri eklemek. Her birinin güncel metnini bulup doğrulamak gerektiği için ertelendi.

### D-025 eki · İlk ölçümden sonraki düzeltmeler (2026-12-26)
İlk çalıştırmada (`eval/results/2026-12-26_firat_cevap/`) cevaplar tek tek okundu: 20 sorunun 14'ü doğru, 4'ü yanlış yere
"bulunamadı", 2'si yanıltıcıydı; 5 cevapsız sorunun 5'i reddedildi. Düzeltmeler:
1. **Fıkra parçaları:** üniversite belgelerinde madde parçalarının yanına fıkra parçaları da indekslenir. Bir maddede birçok
   ayrı kural bulunduğundan reranker doğru maddeye düşük puan veriyordu ("vize notu" sorusu: 0,199, eşik 0,20). Eşik değiştirilmedi.
2. **Resmî terim:** "vize", "final", "büt" sorguya eklenmek yerine "ara sınav", "genel sınav", "bütünleme sınavı" ile değiştirilir.
3. **Yarım anlatılan sınır:** kaynakta "% 40'tan az, % 60'tan fazla olamaz" varken model "%40 ile sınırlıdır" dedi ve sayı denetiminden
   geçti. İki sınırlı kuralın yalnız birini söyleyen cümle, kuralın kendi metniyle değiştirilir.
4. **Dayanaksız kalan cümle:** önceki cümlesi silinen "… için de aynı miktar geçerlidir" türü cümleler de silinir.
5. **Arayüz:** kaynak kartı, cevabın dayandığı fıkrayı aynen gösterir.
Düzeltmeler bu 20 soruya bakılarak yapıldığı için sonuç, önceden görülmemiş 20 + 8 yeni soruyla (`firat_ayrilmis_*`) ölçülür.

## D-026 · Üniversite kuralını aynen alıntılama ve 0,40 eşiği (2026-12-26)
D-025 düzeltmelerinden sonraki ölçümde cevaplar tek tek okundu (`2026-12-26_firat_gelistirme`, `2026-12-26_firat_ayrilmis`).
**Görülmemiş 20 sorunun yalnızca 12'si doğruydu**; 6'sı yanlış ya da yanıltıcı, 2'si yanlış yere "bulunamadı". Görülmemiş 8
cevapsız sorunun 5'i reddedildi. Okumayı yapay zekâ yaptı, insan kontrolünden geçmedi. Otomatik ölçü (%75 beklenen ifade) bu hataların bir
kısmını görmez. Çoğu hatada doğru madde bulunmuş, model onu yanlış anlatmış ya da ilgisiz ulusal hükümle karıştırmıştı.

1. **Alıntı:** en iyi 3 üniversite maddesinin her kuralı (fıkra; uzunsa bent ya da cümle) reranker ile ayrıca puanlanır. En iyi
   kural ≥ 0,50 ise ve ulusal hükümlerden belirgin zayıf değilse cevap, kuralın kendi metnidir; dil modeli çağrılmaz. Neredeyse
   aynı puanlı ikinci kural da eklenebilir. "Ancak …" ile başlayan istisna, ait olduğu cümleden ayrılmaz.
2. **Zayıf kaynaklar:** en iyi sonuç üniversite maddesiyse puanı onun yarısının altındaki maddeler ve atıf komşuları modele verilmez.
3. **Eşik 0,20 → 0,40:** kayıtlı puanlarla hesaplandı. 54 ulusal cevapsız sorunun reddi 49'dan 52'ye çıkar, 298 cevaplanabilir
   sorudan 1'i (q-0006, 0,297) kaybedilir. D-024'te bu yükseltme reddedilmişti; Fırat sorularında yanlış cevap öğrenciye
   "bulunamadı"dan daha çok zarar verdiği için karar değişti. Değer **bu sorulara bakılarak** seçildi, bağımsız kanıt değildir.
4. Aynı cümle iki kez yazılmaz; "md. 12, f.1" gibi kendi maddesini anan sayılar sayı denetimini bozmaz.

**Bedeli:** cevap resmî dildedir, sadeleştirilmez; bir kural başka fıkraya bağlıysa öğrenci kaynak kartını açmalıdır.
Eski ayrılmış sorular artık görüldüğü için sonuç yeni 20 + 8 soruyla (`firat_ayrilmis2_*`) ölçülür: `bash scripts/firat_test.sh`.
AR-5 tabloları eski eşikle alınmıştır, değiştirilmedi.

## D-027 · Miktar ve liste soruları (2026-12-26)
D-026 sürümünün sonucu (cevaplar yönetmelik metniyle karşılaştırılarak okundu): görülmemiş 20 sorunun **18'i doğru, 0 yanlış, 2 "bulunamadı"**,
8/8 doğru ret. Görülmüş 40 soruda 36 doğru, 2 "bulunamadı", 2 kusurlu; 13/13 doğru ret. Kusurlar için:
- **Miktar sorusu:** "vize notunun kaçı alınır" sorusuna içinde miktar olmayan fıkra (md. 25/4) alıntılandı. Soru miktar soruyor ve en iyi
  kuralda miktar yoksa, aynı maddenin miktar içeren en iyi kuralı (puan ≥ 0,40) öne alınır.
- **Liste sorusu:** "Büte kimler girebilir?" yalnızca not yükseltenleri gösterdi. "kimler, neler, hangi şartlar" sorularında aynı maddenin en
  fazla üç uygun kuralı yönetmelikteki sırasıyla verilir.
- **Eşanlamlılar:** bulunamayan 4 soru için "harcımı", "yatırmazsam", "iki yıllık", "geri vermem" gibi sözcükler eklendi. 352 eski sorunun
  hiçbirinin sorgusu değişmiyor (karşılaştırıldı), bu yüzden eski ölçüm yinelenmedi.
Bu düzeltmeler görülmüş sorulara bakılarak yapıldı; bağımsız sonuç olarak D-026 satırı geçerlidir. Denetim: `bash scripts/firat_test.sh`.

## D-028 · Kanun ve YÖK sorularında kuralı modele seçtirmek (2026-12-26)
D-026'daki alıntı yöntemi ulusal mevzuatta üç biçimde denendi. Aynı 60 cevaplanabilir ve 54 cevapsız soru (cevapsızlarda "bulunamadı" oranı):

| Yöntem | Doğru maddeye atıf | Doğru ret | Yanlış yere "bulunamadı" | Kayıt |
|---|---|---|---|---|
| Cevabı model yazıyor (D-026'ya kadar) | 51/60 | 52/54 | 3 | `2026-12-26_ulusal_model` |
| Reranker'ın en iyi kuralı alıntılanıyor | 57/60 | 51/54 | 0 | `2026-12-26_ulusal_alinti` |
| Kuralı yalnızca model seçiyor | 52/60 | 51/54 | 1 | `2026-12-26_ulusal_secim` |

- **Neden seçim:** kanunlarda benzer kurallar yan yanadır ve reranker hepsine 1,0'a yakın puan verir; "tezli" sorusunda "tezsiz" kuralı başa geçti.
- **Neden yalnızca model değil:** model, açıkça zayıf bir kurala geçtiğinde neredeyse hep yanıldı (yeni 40 soruda 32 doğru atıf).
- **Karar (`settle_choice`):** modelin seçimi, en iyi puanlı kuralı içeriyorsa ya da onunla başa başsa (olasılık oranı en az yarısı) geçerlidir. Değilse
  en iyi kural alınır; onun puanı da 0,90'ın altındaysa cevabı eskisi gibi model yazar. Eşikler bu kayıtlara bakılarak seçildi; bağımsız ölçüm
  `ulusal_ayrilmis2_*` sorularıyla yapılır: `bash scripts/son_test.sh`.
- Seçilen üniversitenin ilgili bir maddesi varsa ulusal kural onun yerine alıntılanmaz.
- Geçici maddeye dayanan cevaba "belirli bir dönemi kapsar" uyarısı eklenir. Eski af maddeleri hâlâ öne çıkabiliyor.
- Kapatmak için `config/app.yaml` → `national_rules: false`. AR deneyleri modelin yazdığı cevaplarla ölçüldüğü için bu ayarı kullanmaz.

**D-028 bağımsız ölçümü** (`2026-12-26_son_ulusal`, `2026-12-26_son_firat`): görülmemiş 40 kanun ve YÖK sorusunun 37'sinde doğru maddeye atıf var,
yanlış yere "bulunamadı" yok; 10 cevapsız sorunun 10'u reddedildi. Cevaplar yapay zekâyla tek tek okundu: 35'i tam doğru, 4'ü eksik ya da kısmen
ilgili, 1'i yanlış ("dikey geçişte not ortalaması etkiler mi" sorusunda modelin yazdığı cevap). Fırat soruları bozulmadı: 60/60 ve 21/21.
Ana setin soruları maddelerden üretildiği için gerçek öğrenci sorularında oran daha düşük olabilir.

## D-029 · Miktar sorusuna miktarsız kural gösterilmez (2026-12-27)
Sitede "vize notu o dersin notunu yüzden kaç etkiler" sorusuna bütünleme kuralı (md. 28/4) gösterildi; doğrusu md. 25/3'tür. D-027 miktarı yalnızca
aynı maddede arıyordu. Artık en iyi kuralda miktar yoksa önce aynı maddede, sonra yakın puanlı (en az 0,8 katı) başka maddede aranır; o da yoksa
alıntı yapılmaz ve cevabı model iki maddeyi okuyarak yazar. "Kaç etkiler, notuna etkisi, kaçı alınır" ifadeleri "başarı notuna katkısı" terimiyle
genişletildi. Kayıtlı soru setlerinde yalnızca iki Fırat sorusunun sorgusu değişir. Gerçek modelle ölçülmedi.

## D-030 · Fırat Senato Esasları (2026-12-27)
"Dersi geçmek için finalden en az kaç almam gerekiyor" sorusuna sınava girme şartları (md. 27/2) gösterildi. Yönetmelik bu sınırı yazmaz, md. 31 ile
Senato'ya bırakır. Sayı (final en az 50) Senato Esasları md. 22/7'dedir; belge katman 3'e `usul_esas` olarak eklendi.
- **Sürüm:** üniversitenin "Yönetmelikler ve Yönergeler" sayfasındaki 9/10/2025 tarihli belge kullanıldı. İlk denenen Aralık 2024 dosyası kaldırılmıştı
  (404); onda dönemlik kredi sınırları vardı, yeni sürümde ders sayısı var. Geçme sınırları iki sürümde de aynıdır.
- **Güncellik riski:** belgenin içindeki karar no ve tarih alanları boştur; yeni sürüm çıkınca adres değişir, sistem bunu kendiliğinden fark etmez.
  Tıp ve Diş Hekimliği fakülteleri kapsam dışıdır.
- Ayrıştırıcı, dar kenar boşluğu dışında kalan yinelenen sayfa başlıklarını atar. Alıntı adayı üniversite maddesi 3'ten 4'e çıktı.
- Kurulum ve denetim: `bash scripts/firat_ekle.sh`; ölçüm: `bash scripts/firat_test.sh`.

**Ölçüm (2026-12-27):** 10 yeni soruda 7 (`2026-12-27_firat_senato`), eski 60 Fırat sorusunda 59 beklenen bilgi (`2026-12-27_firat_senato_sonrasi`).
Cevapsız 21 sorunun 19'u reddedildi; kalan ikisi vize tarihini soruyor ve yeni belgede ilgili kural var (md. 3/8: 5.–12. hafta).

## D-031 · Kısaltmanın değeri ve yönetmelik önceliği (2026-12-27)
- **Değer:** "Finalden en az kaç" sorusuna md. 4/4 ("YSAS'ın altında … başarısız") gösterildi, YSAS'ın 50 olduğu yazılmadı. Alıntılanan kural bir
  kısaltma kullanıyorsa ve aynı belge ona değer veriyorsa ("… (YSAS)=50"), o parça da atıfıyla gösterilir. "100 puan üzerinden" miktar sayılmaz.
- **Öncelik:** Senato Esasları yönetmeliği yineler ya da ona gönderme yapar. Yönetmelik kuralının puanı en az 0,9 katıysa yönetmelik gösterilir.
  İkinci alıntı yalnızca aynı belgeden eklenir.
- **Denetim:** ölçümde kaydedilen kural puanlarıyla yeniden hesaplandı: alıntılanan 62 sorunun 62'sinde beklenen bilgi var. Sorular görülmüştür ve
  bu hesap modeli çalıştırmaz; "çan eğrisi" ve "en az kaç ders" için eklenen eşanlamlılar da gerçek modelle ölçülmedi.

## D-032 · Arayüz yenileme (2026-12-27)
Arayüz işlevsel ama düzdü; öğrencinin rahat kullanacağı kartlı ve animasyonlu bir tasarıma geçildi. Uç noktalar ve veri akışı değişmedi.
- **İlk sürüm geri bildirimi:** ortalanmış dar sütun, serif başlık, hap biçimli düğmeler ve işletim sistemine göre açılan koyu tema beğenilmedi
  (kenarlar boş, fazla koyu, kalıp görünüm). Aynı gün aşağıdaki düzene geçildi.
- **Düzen:** geniş ekranda solda sabit menü, içerik tam genişlikte. Ana sayfada soru kutusu ve konulara göre örnek sorular; yanda belge listesinden
  hesaplanan kapsam özeti (belge ve madde sayısı, katman dağılımı) ve "Nasıl çalışır?" kutusu.
- **Renkler:** anlamsal değişkenler (`web/src/index.css`) Tailwind'e `tailwind.config.js` üzerinden bağlandı. Açık tema varsayılandır; koyu tema
  menüdeki düğmeyle açılır ve tarayıcıda saklanır, işletim sistemi ayarı izlenmez. Katman renkleri: 1 turuncu, 2 mavi, 3 mor, 4 yeşil.
- **Yazı tipi ve simgeler:** sistem yazı tipi; simgeler satır içi SVG (`components/Icon.tsx`). Yeni bağımlılık ve dış istek yok.
- **Animasyon:** yalnızca CSS (sayfa geçişi, kartların sırayla girişi, iskelet yükleme, atıf tıklanınca kaynak kartı vurgusu).
  `prefers-reduced-motion` açıkken kapanır.
- **Davranış eklemeleri:** soru kutusu ilk sorudan sonra alta sabitlenir, yanıt üretilirken "Durdur" düğmesi isteği iptal eder, belge sayfasında
  madde listesi (arama ile), mevzuat tarayıcıda katman filtreleri düğme olarak. Örnek sorular altı konuya çıkarıldı; bunlar ölçülmüş soru değildir.
- **Doğrulama:** `npm run build` ve `npm run lint` geçti. Ana sayfa, mevzuat tarayıcı ve belge sayfası gerçek API ve gerçek belgelerle (36 belge)
  açılıp gözle kontrol edildi. Cevap ekranı yalnızca geçici bir sahte API ile (yer tutucu metin, depoya girmedi) görüldü; gerçek modelle denenmedi.
  `docs/img/` ekran görüntüleri eski arayüze aittir, gerçek veriyle yeniden alınmalı.

## D-033 · Fırat yönergeleri ve yeni harç kararı (2026-12-27)
- **Harç kararı:** sistemdeki 2025-2026 kararının yerine 15/8/2026 tarihli 2026-2027 kararı (sayı 11625) eklendi. Eskisi `superseded` listesindedir:
  dosyası ve indeksi durur (AR deneylerinin etiketleri ona bakar), ama cevaplarda kullanılmaz. Karar her yıl yenilenir ve **elle** değiştirilir.
  Yıllık karar, giriş yılı seçilse de gizlenmez.
- **Yönergeler:** öğrencinin en çok soracağı 7 belge eklendi (çift anadal ve yandal, muafiyet ve intibak, staj, haklı ve geçerli nedenler, azami süre,
  yatay geçiş, başka üniversitenin yaz okulu). Üniversitenin sayfasında öğrenciyle ilgili yaklaşık 60 belge var; eski sürümler, lisansüstü ve Tıp
  Fakültesi belgeleri alınmadı.
- **Bilinen çelişki:** muafiyet başvurusu için yönetmelik md. 9/1 bir ay, yönerge md. 5/1 iki hafta der. Norm hiyerarşisinde yönetmelik üsttedir.
- Ulusal liste 20/12/2026'da taranmıştı: 35 belge alındı, öğrenciyle ilgisi olmayanlar elendi (`data/discovery_report.json`).

**Ölçüm (2026-12-27, `2026-12-27_firat_yonerge`, `2026-12-27_firat_yonerge_sonrasi`):** 14 yeni sorunun 9'unda beklenen bilgi cevapta; 3 cevap yanlış ya da
konu dışı (y03, y07, y14), 2 soruda yanlış yere "bulunamadı" (y04, y13). Senato soruları 10/10. Eski 60 sorunun 59'u, cevapsız 21 sorunun 18'i. Yeni belge
eski bir cevabı bozdu: "mezun olmak için ortalama" sorusuna çift anadal şartı (70) gösterildi.

## D-034 · Tek konulu yönergeler, taranmış karar, farklı süreler (2026-12-27)
D-033 ölçümündeki yanlışların nedenleri ve çözümleri:
- **Konu dışı yönerge:** çift anadal, yaz okulu, yatay geçiş ve staj belgeleri yalnızca soru o konudan söz ediyorsa kullanılır (`sources.yaml` → `only_about`).
- **Aynı adlı maddeler:** yatay geçiş yönergesinde "Başvuru şartları" üç kez geçer; hangisi olduğunu bölüm başlığı söyler. Kural puanlanırken bu
  durumda bölüm adı da verilir. Eşanlamlılarda uzun ifade ("başka üniversiteye yatay geçiş"), içindeki kısa ifadenin yerine geçer.
- **Taranmış harç kararı:** OCR "%" işaretini "9o" ya da "“e" okumuş, 3., 13., 15., 19., 20. ve 21. maddeler önceki maddenin içinde kalmıştı. İşaret, madde başlıkları
  ve yanlış okunan fıkra numaraları onarılır (`tidy_ocr_units`); iki yüzde işareti PDF görüntüsünden doğrulandı. Diğer OCR hataları (ör. "almacak") kalabilir.
- **Farklı süreler:** iki üniversite belgesi aynı iş için farklı süre veriyorsa (muafiyet: yönetmelik bir ay, yönerge iki hafta) ikisi de gösterilir ve
  kısa olana uyulması söylenir.
- **Doğrulanamayan cevap:** modelin yazdığı cevaptan geriye bir şey kalmazsa ve uyan bir üniversite kuralı varsa "bulunamadı" yerine o kural gösterilir.
- Başvuru sorularında başvuru şartı, mezuniyet şartından önce yazılır.
- **Ölçüm:** `bash scripts/firat_test.sh kisa` (33 soru). İçindeki `firat_yonerge_ayrilmis_12` bu düzeltmelerden sonra yazıldı.

**Ölçüm (`2026-12-27_firat_konu`, 33 soru; cevaplar yapay zekâyla tek tek okundu):** görülmemiş 12 sorunun 9'u doğru; staj sırasında ders (z05) ve ilk
dönemde yatay geçiş (z10) sorularına ilgisiz kural, yakının ölümü (z08) sorusuna eksik cevap verildi. Bilinen 14 yönerge sorusunun 11'i doğru (yanlış ya da kusurlu:
y04, y07, y13), bozulan 4 eski sorunun 4'ü düzeldi, cevapsız 3 sorunun 3'ü reddedildi. Otomatik sayım 25/30'dur: y07 ve y13'ü yanlışlıkla doğru, z11'i
yanlışlıkla yanlış saydı (doğru cevap ikinci bir maddedeydi; veri setine eklendi).

Ölçümden sonra düzeltilenler, **gerçek modelle ölçülmedi**:
- Model bir cevapta Çinceye geçti ve denetim bunu yakalamadı (y13). Başka alfabeyle yazılmış cümleler artık atılıyor.
- Yönerge soruya daha iyi uyuyorsa yönetmelik kuralının yanında o da gösterilir (z08).
- "Bölüm değiştirmek" sorguda "kurum içi yatay geçiş" olur (y04); z05 ve z10 için eşanlamlı eklendi.
- **Açık:** "azami sürem doldu, tek dersim kaldı" sorusunda doğru bent (md. 7/1-d, sınırsız sınav hakkı) yerine komşu bentler gösteriliyor (y07).

## D-035 · Kural seçimini kayıttan ayarlamak (2026-12-27)
Görülmemiş 12 yönerge sorusunda 9 doğru (D-034) az bulundu. Her ayar için testi yeniden çalıştırmak yerine 153 Fırat sorusunda bütün kuralların puanı ve modelin
seçimi bir kez kaydedildi (`scripts/firat_kayit.sh` → `eval/results/firat_kural_kaydi`); ayarlar bu kayıttan hesaplandı.
- **Görülmemiş 30 + 6 soru** (`firat_ayrilmis3_*`, ayarlardan önce yazıldı; D-034 sistemi): 30 sorunun 25'i doğru, 2'si yanlış (c11, c30), 3'üne yanlış yere
  "bulunamadı" (c04, c13, c25); cevapsız 6 sorunun 6'sı reddedildi. Doğruların 24'ü alıntı (kayıttan hesap), 1'i modelin yazdığı cevap (c03).
- **Denenip işe yaramayanlar:** 4 yerine 6, 8 ya da 10 maddenin kurallarını puanlamak sonucu değiştirmedi. Sorguyu eşanlamlı eklemeden puanlamak ve iki puanın
  ortalaması daha kötüydü. Kuralı her soruda modele seçtirmek 6 ila 10 doğru cevabı bozdu.
- **Karar:** en iyi üniversite kuralının puanı 0,90'ın altındaysa model de seçer; seçimi `settle_choice` koşuluna uyarsa kullanılır. Kayıtta 1 soruyu düzeltti
  (c11), hiçbirini bozmadı. Eşik ulusal kurallardakiyle aynıdır. c11 bu kurala bakılırken görüldü; bağımsız kanıt sayılmaz.
- Reranker "GNO" kısaltmasını bilmediği için puanlamada "genel not ortalaması (GNO)" yazılır; alıntıda metin değişmez. c04, c13 ve c25 için eşanlamlı eklendi.
  Bu ikisi gerçek modelle ölçülmedi: `bash scripts/firat_test.sh son`. Bu ölçümde artık hiçbir soru "görülmemiş" değildir.
- **Ayrıştırma:** azami süre yönergesinde çizgisiz yazılmış "MADDE 10 (1)" ayrı madde oldu; staj yönergesindeki "5 / 13" sayfa numaraları metinden çıkarıldı.

**Son denetim (`2026-12-27_firat_son`, 126 + 27 soru, hepsi daha önce görülmüş):** otomatik sayımda 125/126 beklenen bilgi, 25/27 doğru ret; kaynaksız cevap yok, cevap
başına ortalama 5,7 saniye. Cevaplar yapay zekâyla okundu; otomatik sayımın doğru saydığı üç cevap doğru değildir, gerçek sayı **122/126**'dır:
- c30 (çift anadalda uzayan süre için katkı payı): yandal kuralı gösterildi. y07 (tek dersi kalan öğrenci): komşu bentler gösterildi.
- firat-20 (yüksek lisans için ALES): model bu kez doğru kuralın (md. 5/1) yerine tamamlama ve doktora kurallarını seçti; önceki ölçümde doğruydu.
- z06 (stajdan vazgeçme): yönergenin sonundaki boş taahhüt formu alıntılandı. Boş formlar artık kural sayılmaz; bu düzeltmenin yalnızca birim testi var.
- z10'da doğru kural var ama önünde ilgisiz bir kural duruyor. Reddedilmeyen iki cevapsız soru vize tarihini soruyor ve cevapta ilgili kural var (md. 3/8).
