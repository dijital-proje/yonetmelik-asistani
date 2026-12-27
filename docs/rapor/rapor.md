# Yönetmelik Asistanı: Türk Yükseköğretim Mevzuatı için Madde Düzeyinde Kaynak Gösteren Soru-Cevap Sistemi

**Proje raporu (taslak)**

| | |
|---|---|
| Ekip | Dilara Ertuğrul, Abdulkerim Yılmaz, Furkan Coşkun |
| Öğrenci numaraları | [EKİP DOLDURACAK] |
| Üniversite, bölüm, ders | [EKİP DOLDURACAK] |
| Danışman | [EKİP DOLDURACAK] |
| Tarih | Aralık 2026 |
| Kaynak kod | <https://github.com/dijital-proje/yonetmelik-asistani> |

## Özet

Üniversite öğrencileri haklarını ve yükümlülüklerini belirleyen kurallara ulaşmakta zorlanır: hükümler kanunlara, Cumhurbaşkanı
kararlarına, yönetmeliklere ve usul-esaslara dağılmıştır ve mevzuatın dili öğrencinin günlük dilinden farklıdır. Bu projede,
soruları yalnızca resmî mevzuat metnine dayanarak cevaplayan ve her cümlenin yanında belge, madde ve mümkünse fıkra gösteren bir
soru-cevap sistemi geliştirildi. Sistem, erişimle zenginleştirilmiş üretim (RAG) yaklaşımını Türk mevzuatının madde yapısına uyarlar
ve bütünüyle yerel çalışan açık modeller kullanır.

Derlem 35 belge ve 963 maddeden oluşur. Madde sınırlarına uyan bölütleme, sabit uzunluklu bölütlemeye göre doğru maddeyi ilk beş
sonuçta bulma oranını (recall@5) 0,428'den 0,980'e çıkardı; tam sistemde bu oran 0,986, ortalama karşılıklı sıra (MRR) 0,953'tür.
Öğrenci diliyle yazılmış 20 soruluk küçük sette değerler daha düşüktür (0,883 ve 0,850). Hibrit aramanın katkısı ve cümle doğrulama
katmanının uydurmayı azalttığı gösterilemedi. Sistemin asıl zayıflığı, mevzuatta karşılığı olmayan soruların bir kısmını ilgisiz bir
maddeyle cevaplamasıdır: eşik seçiminde görülmemiş 32 sorunun 28'i doğru biçimde reddedildi, 4'ü reddedilmedi. Sisteme sonradan bir
üniversite yönetmeliği (Fırat Üniversitesi, 49 madde) eklendi; uygun kuralın aynen alıntılandığı son sürümde, önceden görülmemiş 20 sorunun
18'i doğru cevaplandı, 2'sinde cevap bulunamadı, 8 cevapsız sorunun tamamı reddedildi.

**Anahtar kelimeler:** erişimle zenginleştirilmiş üretim, hukuki doğal dil işleme, Türkçe bilgi erişimi, yükseköğretim mevzuatı, dijital dönüşüm

## 1. Giriş

### 1.1 Problem

Bir öğrencinin "Yüksek lisansım en çok kaç dönem sürebilir?" sorusunun cevabı tek bir yönetmelik maddesindedir; ancak öğrencinin
hangi belgeye ve hangi maddeye bakacağını bilmesi gerekir. Üç güçlük öne çıkar:

1. **Dağınıklık.** Kurallar farklı sitelerde, farklı biçimlerde (HTML, PDF, taranmış görüntü) yayımlanır ve birbirine atıf yapar.
2. **Dil farkı.** Öğrenci "kaydım silinir mi" der, mevzuat "ilişik kesme" der. Anahtar kelime araması bu farkı kapatmaz.
3. **Güven.** Genel amaçlı dil modelleri akıcı ama dayanaksız cevap üretebilir. Kullanıcı kaynağı göremezse hatayı fark edemez.

### 1.2 Amaç ve katkılar

Amaç; yalnızca resmî metne dayanan, iddiasını madde düzeyinde kaynakla gösteren ve dayanağı yoksa bunu söyleyen bir asistan geliştirmek
ve tasarım seçimlerinin etkisini ölçmektir. Projenin çıktıları:

- Türk mevzuat yapısını (bölüm, madde, geçici/ek madde, fıkra, bent, değişiklik notu) çözen kural tabanlı bir ayrıştırıcı,
- 809 kenarlı bir atıf ve değişiklik grafı,
- atıfta madde numarası uydurulmasını yapısal olarak engelleyen bir üretim ve doğrulama katmanı,
- 327 soruluk TR-YOKMevzuat-QA değerlendirme seti ve etiketleme araçları,
- beş deney ve bir bileşen çıkarma (ablation) çalışması,
- öğrenci arayüzü, yönetici paneli ve geri bildirim döngüsü.

## 2. İlgili çalışmalar

**Erişimle zenginleştirilmiş üretim.** Lewis ve arkadaşları [1], üretici bir dil modelini yoğun vektör indeksinden getirilen metinlerle
besleyen RAG yaklaşımını önerdi. Bu yapı bilginin modeli yeniden eğitmeden güncellenmesine ve kullanılan kaynağın gösterilmesine
olanak verir; mevzuat gibi değişen ve dayanak isteyen bir alan için iki özellik de önemlidir.

**Hukuk alanında güvenilirlik.** RAG kullanmak tek başına yeterli değildir. Magesh ve arkadaşları [2], RAG kullanan ticari hukuk
araştırma araçlarının yanıtlarının %17 ile %33'ünde uydurma bulunduğunu bildirdi. Pipitone ve Houir Alami [3], hukuki RAG'de getirme adımını ayrı
ölçmek için uzmanlarca etiketlenmiş 6.858 soruluk LegalBench-RAG setini yayımladı. Bu çalışmada da getirme ve üretim ayrı ölçülmüştür.

**Yetersiz bağlam.** Joren ve arkadaşları [4], getirilen metin soruyu yanıtlamaya yetmediğinde dil modellerinin çekimser kalmak yerine
sıklıkla yanlış cevap verdiğini gösterdi. Bölüm 5.6'da görüleceği gibi bizim sistemimizin temel hatası da budur.

**Türkçe bilgi erişimi.** Can ve arkadaşları [5], Türkçe metinlerde sözcüğü sabit uzunlukta kesmenin, sözlük tabanlı gövdelemeye yakın
başarı verdiğini buldu; bu çalışmanın BM25 bileşeni sözcüklerin ilk beş harfini kullanır. RAGTurk [6] Türkçe RAG bileşenlerini
karşılaştırır ve çapraz kodlayıcıyla yeniden sıralamayı güçlü bir varsayılan olarak önerir.

**Türkçe hukuk metinleri.** Öztürk ve arkadaşları [7] emsal karar bulma için BERTurk-Legal modelini geliştirdi. Civelek [8], Türkçe hukuk
kitaplarından pasaj getirmede BM25 ile BERT'in birlikte kullanılmasının sonuçları iyileştirdiğini bildirdi. Bu projeye en yakın
çalışma, Resmî Gazete üzerinde yerleşim duyarlı bir RAG sistemi kuran Sarıyıldız ve Yağcı'nınkidir [9]; o sistem yanıt üretimini bulutta
yapar. Bizim çalışmamız yükseköğretim mevzuatına odaklanması, üretimi de yerelde yapması ve atıf numarasını modele yazdırmaması
yönünden ayrılır.

## 3. Yöntem

### 3.1 Derlem

Belge listesi elle yazılmadı; YÖK'ün mevzuat sayfaları ve mevzuat.gov.tr araması taranarak keşfedildi. Öğrenciyle ilgisiz ya da
yinelenen 77 aday gerekçesi kaydedilerek elendi. Kalan 35 belgenin 5'i kanun ve Cumhurbaşkanı kararı (katman 1), 30'u YÖK yönetmelik
ve usul-esaslarıdır (katman 2). Her dosyanın adresi, indirme tarihi ve sha256 özeti saklanır; özet değişince yeni sürüm oluşur.

Vize oranı, devamsızlık ve bütünleme gibi konular üniversite yönetmeliklerinde düzenlenir. Bu nedenle deneylerden sonra Fırat Üniversitesi
Ön Lisans ve Lisans Eğitim-Öğretim Yönetmeliği [17] (49 madde, katman 3) eklendi. Üniversite belgeleri yalnızca öğrenci o üniversiteyi
seçtiğinde aranır. AR-1–AR-5 ve bileşen çıkarma deneyleri 35 ulusal belgeyle yapılmıştır.

### 3.2 Ayrıştırma

Metin öncelikle resmî HTML'den alınır, çünkü paragraf sınırları orada korunur; PDF, sayfa ve vurgulama konumu için kullanılır. Taranmış
bir belgeye Tesseract ile OCR uygulandı (ortalama güven %93). Sonuç 963 madde ve 2.672 fıkra/paragraftır. Sekiz belgede madde sayısı,
orijinal PDF'ten farklı bir kod yoluyla yapılan bağımsız sayımla karşılaştırıldı; tek fark ayrıştırıcının lehine çözüldü.

### 3.3 Atıf grafı

"2547 sayılı Kanunun 44 üncü maddesi", "bu Yönetmeliğin 12 nci maddesi" gibi kalıplar düzenli ifadelerle çıkarılıp hedef maddeye
bağlanır. Graf 323 atıf, 32 dayanak, 406 değiştirme ve 48 yürürlükten kaldırma kenarı içerir. Atıf ve dayanak kenarlarının 259/355'i
derlemdeki bir maddeye çözüldü; kalanların çoğu derlem dışı kanunlara gider. Hatalar düzeltildikten sonra çekilen bağımsız 50 kenarlık
örnekte doğruluk %90'dır.

### 3.4 Getirme

1. Soru, küçük bir eşanlamlılar sözlüğüyle mevzuat terimlerine genişletilir.
2. Yoğun arama (`bge-m3` [10]) ve BM25 [11] kırkar aday getirir; sıralamalar RRF [12] ile birleştirilir.
3. İlk 24 madde `bge-reranker-v2-m3` çapraz kodlayıcısıyla yeniden sıralanır, ilk 8'i alınır.
4. Bu maddelerin atıf yaptığı en fazla 4 madde eklenir.

Öğrencinin giriş yılı verilirse o tarihte yürürlükte olmayan belgeler elenir, o tarihten sonra değişmiş maddeler uyarıyla işaretlenir.

### 3.5 Üretim ve doğrulama

En fazla altı kaynak madde, normlar hiyerarşisine göre sıralanıp yerel `qwen2.5:7b` modeline [13] verilir. Model yalnızca `[K1, f.2]` gibi kısa
etiketler üretir; okunur atıfı kod yazar. Böylece atıfta var olmayan bir madde görünemez.

Cevap cümlelere bölünür. Bir cümledeki bütün sayılar atıf yapılan fıkrada geçiyor ve içerik köklerinin en az %60'ı orada bulunuyorsa
cümle kabul edilir; kalanlar aynı modele hakem olarak sorulur. Dil modelinin hakemliğinde yanlılıklar ve sınırlı akıl yürütme bilinen
sorunlardır [14]; önce kural uygulanmasının nedeni budur. Desteklenmeyen cümle çıkarılır, gerekirse cevap bir kez yeniden üretilir.

Üniversite yönetmeliğinde bir madde birbirinden bağımsız birçok kural içerebilir. Bu yüzden en iyi üç üniversite maddesinin fıkraları (uzunsa
bent ya da cümleleri) reranker ile ayrıca puanlanır. En iyi kuralın puanı en az 0,50 ise ve ulusal hükümler belirgin biçimde daha uygun değilse,
cevap dil modeline yazdırılmaz; kuralın kendi metni atıfıyla gösterilir.

En iyi reranker puanı 0,40'ın altındaysa ya da model kaynakta cevap bulamazsa sistem "Mevzuatta bu konuda hüküm bulunamadı" der.

## 4. Sistem

Arka uç Python ve FastAPI, arayüz React ve TypeScript ile yazıldı; vektörler Qdrant'ta, günlükler PostgreSQL'de tutulur. Ayrıntılı
şema [`docs/ARCHITECTURE.md`](../ARCHITECTURE.md) dosyasındadır.

![Soru, kaynaklı cevap ve kaynak kartları](../img/soru-cevap.png)

*Şekil 1. Öğrenci ekranı. Atıfa tıklanınca ilgili kaynak kartı öne çıkar.*

![PDF'te vurgulanan madde](../img/pdf-vurgu.png)

*Şekil 2. Kaynak kartından açılan resmî PDF; atıf yapılan maddenin başlığı vurgulanır.*

Yönetici paneli çok sorulan konuları, cevaplanamayan soruları ve düşük puanlı cevapları gösterir. Yöneticinin düzelttiği cevaplar aday
değerlendirme sorusu olarak kaydedilir. Belgeler değiştiğinde `make eval-regression` indeksi yeniler, testleri koşar ve önceki sonuçla kıyaslar.

## 5. Deneyler ve bulgular

Bu bölüm özet niteliğindedir; bütün tablolar ve ham çıktıların yerleri [`sonuclar.md`](sonuclar.md) dosyasındadır.

### 5.1 Değerlendirme verisi ve ölçütler

- **Ana set (327 soru).** Maddelerden yerel modelle 466 taslak soru üretildi. Taslaklar kaynak maddeleriyle karşılaştırılarak etiketlendi:
  122'si kabul edildi, 205'i düzeltildi, 139'u elendi. Zaman kısıtı nedeniyle etiketleme bir yapay zekâ aracıyla yapıldı (Bölüm 7).
  278 soru cevaplanabilir, 49'unun mevzuatta karşılığı yoktur.
- **Duman seti (25 soru).** Geliştiricinin öğrenci diliyle yazıp maddelerini kontrol ettiği 20 cevaplanabilir ve 5 cevapsız soru.

Getirme deneylerinde 278 + 20 soru, üretim deneylerinde ana setten seçilen 40 cevaplanabilir ve 10 cevapsız soru ile duman setinin tamamı
kullanıldı. Köşeli parantezler, aynı sorular üzerindeki farkın %95 bootstrap güven aralığıdır.

### 5.2 Bileşenlerin katkısı

| Adım | recall@5 ana | MRR ana | recall@5 duman | MRR duman |
|---|---|---|---|---|
| Sabit bölütleme, yoğun arama | 0,428 | 0,326 | 0,575 | 0,560 |
| + madde bölütleme | 0,980 | 0,892 | 0,900 | 0,942 |
| + hibrit (BM25) | 0,977 | 0,888 | 0,858 | 0,672 |
| + eşanlamlılar | 0,977 | 0,870 | 0,825 | 0,533 |
| + yeniden sıralama | 0,986 | 0,953 | 0,883 | 0,850 |
| + atıf genişletme | 0,986 | 0,953 | 0,883 | 0,850 |

En büyük katkı madde bölütlemesindendir: recall@5 farkı ana sette +0,55 [0,50; 0,61], duman setinde +0,33 [0,13; 0,55]. Yeniden sıralama
ana sette MRR'yi 0,08 [0,06; 0,11] artırdı. Hibrit aramanın yararı gösterilemedi; duman setinde MRR'yi düşürdü. Bu, BM25 ile BERT'in
birlikte daha iyi olduğunu bildiren Civelek'in [8] bulgusundan ayrılır; derlem, model ve soru türü farklı olduğu için iki sonuç doğrudan
karşılaştırılamaz. Eşanlamlılar sözlüğü de yeniden sıralama olmadan iki sette MRR'yi düşürdü. Atıf genişletme ilk beşi değiştirmedi,
recall@10'u ana sette 0,989'dan 0,993'e çıkardı.

### 5.3 Embedding modeli

Yeniden sıralama olmadan `bge-m3`, `multilingual-e5-large` [15] modelinden iyidir (MRR farkı +0,052 [0,025; 0,081]). Yeniden sıralama
eklenince bütün varyantların MRR'si 0,937–0,954 arasında toplanır, yani embedding seçimi büyük ölçüde önemsizleşir. Karşılığı sorgu başına yaklaşık iki saniyedir.

### 5.4 Tarihe duyarlılık

Tarih filtresi açıkken, referans tarihinden sonra değişmiş maddeler 44 sorunun 43'ünde uyarıyla işaretlendi. Resmî kaynaklar eski metinleri
bu biçimde sunmadığından sistem eski hükmü gösteremez, yalnızca değişikliği haber verir.

### 5.5 Çelişki tespiti

Yerel model 36 madde çiftinin 16'sında çelişki gördü. Etiketli 33 çiftte 1 doğru ve 13 yanlış alarm vardı (kesinlik 0,07). Ayrıntılandıran hükümleri
çelişki sanıyor; bu hâliyle yalnızca insan incelemesine aday üretebilir. Sette yalnızca iki gerçek çelişki bulunduğundan oranlar göstergedir.

### 5.6 Cevap kalitesi, doğrulama ve cevapsız sorular

Varsayılan sistem cevaplanabilir soruların %95'ini cevapladı. Bu cevaplar ana sette %94,7, duman setinde %89,5 oranında doğru maddelerden
en az birine atıf yaptı (AR-5; aynı yapılandırma AR-1 çalıştırmasında ana sette %92,1 verdi). Atfın doğru olması cevabın eksiksiz olduğunu göstermez; cevap metinlerinin doğruluğu ayrıca puanlanmadı.

Doğrulama katmanının uydurmayı azalttığı **gösterilemedi**: ölçütteki yanlış sayımlar ayıklanınca doğrulamasız sistemde de uydurma sayı kalmadı.
Ölçüt yalnızca sayısal hataları görür.

Asıl sorun, mevzuatta karşılığı olmayan sorulardır. Örneğin "Ders programı ne zaman ilan edilir?" sorusuna sistem, değişim programı
ilan tarihlerini ders programı tarihi gibi verdi. Cümle kaynakta geçtiği için doğrulama bunu yakalamaz. Ret eşiği 0,02'den 0,20'ye
çıkarılarak iyileştirme denendi:

| Cevapsız sorular | Eski eşik | Yeni eşik |
|---|---|---|
| Eşik seçilirken görülen (22) | 17 doğru ret | 21 doğru ret |
| **Seçimde görülmemiş (32)** | 28 doğru ret | **28 doğru ret** |

Yeni eşik 298 cevaplanabilir sorunun hiçbirini reddetmedi, ama görülmemiş sorularda iyileşme de sağlamadı. İlk satırdaki artış, eşik o sorulara
bakılarak seçildiği için kanıt sayılmaz. Eşik daha sonra Fırat Üniversitesi denemesinde 0,40'a yükseltildi: aynı 54 cevapsız sorunun 52'si
reddedildi, 298 cevaplanabilir sorudan biri de cevapsız kaldı. Bu değer aynı sorulara bakılarak seçildiği için bağımsız bir ölçüm değildir. Joren ve arkadaşlarının [4] "yeterli bağlam" yaklaşımı bu sorunun doğal devamıdır.

### 5.7 Üniversite yönetmeliği

Fırat Üniversitesi yönetmeliği için sorular öğrenci diliyle yazıldı ve cevaplar yönetmelik metniyle tek tek karşılaştırıldı. Karşılaştırmayı
yapay zekâ aracı yaptı. Her düzeltmeden sonra, düzeltmede kullanılmamış yeni sorularla ölçüm yapıldı:

| Sürüm (önceden görülmemiş sorular) | Doğru | Yanlış ya da yanıltıcı | Bulunamadı | Cevapsız sorularda doğru ret |
|---|---|---|---|---|
| Cevabı dil modeli yazıyor (20 + 8) | 12 | 6 | 2 | 5/8 |
| **Uygun kural aynen alıntılanıyor (20 + 8)** | **18** | **0** | **2** | **8/8** |

İki satırın soruları farklıdır; ikinci setin daha kolay olma olasılığı dışlanamaz. Aynı sürüm, düzeltmelerde kullanılan 40 sorunun 36'sını doğru
cevapladı; 2 soru cevapsız kaldı, 2 cevap yanlış ya da eksikti. İlk sürümde hataların çoğu doğru madde bulunduğu hâlde modelin onu yanlış
aktarmasından doğuyordu; alıntı bu hata türünü ortadan kaldırır. Bedeli, cevabın resmî dilde kalmasıdır. Tablodaki ölçümden sonra bu hatalar
için küçük düzeltmeler yapıldı (D-027).

## 6. Dijital dönüşüm katkısı

| Bugünkü durum | Sistemin sunduğu |
|---|---|
| Öğrenci doğru belgeyi kendisi bulur | Soru doğal dille sorulur, ilgili madde ve resmî PDF sayfası açılır |
| Aynı sorular öğrenci işlerine tekrar tekrar gelir | Sık sorulanlar kaynaklı cevaplanabilir, birime özgü konular öğrenci işlerine yönlendirilir |
| Hangi kuralın anlaşılmadığı bilinmez | Panolar en çok sorulan ve cevaplanamayan konuları gösterir |
| Mevzuat değişikliği elle izlenir | Dosya özeti değişince yeni sürüm oluşur, testler yeniden koşar |

Bu katkılar tasarım düzeyindedir. Gerçek kullanıcılarla deneme yapılmadığından zaman kazancı ya da memnuniyet hakkında ölçülmüş bir sonuç yoktur.

## 7. Sınırlılıklar

- **Etiketler insan doğrulamasından geçmedi.** Ana set tek bir yapay zekâ etiketleyiciyle, tek geçişte etiketlendi; etiketleyiciler arası uyum hesaplanamaz.
- **Ana set kolaylaşmış olabilir.** Sorular maddelerden üretildi, bozuk olanlar elendi ve 205'i yeniden yazıldı. Duman setindeki düşük değerler bunu düşündürür.
- **Örneklem küçüktür.** Üretimde 40 + 20, cevapsızlarda toplam 54 soru vardır. Deneyler bir kez çalıştırıldı.
- **Kapsam dardır.** Üniversite düzeyinde yalnızca Fırat Üniversitesinin ön lisans ve lisans yönetmeliği vardır; Senato esasları, yönergeler ve fakülte belgeleri yoktur. Yönetmelik değişiklikleri elle izlenir. Ayrı bir öğrenci disiplin yönetmeliği kaynaklarda bulunamadı.
- **Bilinen hatalı cevaplar vardır.** "Kınama cezası hangi davranışlarda verilir?" sorusunda öğrenci yerine personel hükümleri, af sorusunda süresi geçmiş bir geçici madde anlatılıyor. Doğru madde bulunsa da model yanlış kaynağı seçebiliyor.
- **Dil her zaman akıcı değildir.** 7 milyar parametreli yerel model zaman zaman bozuk cümle kuruyor.
- **Güven skoru kalibre edilmedi**; yüksek skor doğru cevap garantisi değildir.

## 8. KVKK ve etik

- **Yerel işleme.** Varsayılan kurulumda soru bilgisayardan ya da sunucudan dışarı çıkmaz. Harici model yalnızca yönetici açarsa kullanılır ve arayüzde belirtilir.
- **Veri azaltma.** 6698 sayılı Kanun'un 4. maddesi işlemenin amaçla bağlantılı, sınırlı ve ölçülü olmasını ister [16]. Soru günlüğünde kullanıcı kimliği tutulmaz;
  e-posta, T.C. kimlik numarası, telefon, öğrenci numarası ve "adım …" kalıpları kayıttan önce maskelenir. Maskeleme kalıp tabanlıdır,
  serbest metindeki her adı yakalamaz. Gerçek kullanımdan önce saklama süresi ve aydınlatma metni belirlenmelidir.
- **Sorumluluk.** Her cevapta bunun resmî görüş olmadığı yazar ve öğrenci işlerine yönlendirilir.
- **Kaynaklara saygı.** Tarayıcı robots.txt'ye uyar ve istekler arasında bekler; mevzuat dosyaları depoda yeniden yayımlanmaz.
- **Araç kullanımı beyanı.** [EKİP DOLDURACAK: Dersin yapay zekâ araçları kuralına göre geliştirme, etiketleme ve raporlamada kullanılan araçlar.]

## 9. Sonuç ve gelecek çalışmalar

Mevzuatın kendi yapısına, yani maddeye uyan bölütleme, denenen bütün bileşenlerden daha fazla kazanç sağladı. Yerel ve açık modellerle, kaynağı
tıklanıp resmî metinde görülebilen bir asistan kurulabildi. Buna karşılık sistem ne zaman susması gerektiğini her zaman bilmiyor; gerçek
kullanıma açılmadan önce çözülmesi gereken ilk sorun budur.

Öncelikli adımlar:

1. Cevaptan önce kaynağın soruyu gerçekten yanıtlayıp yanıtlamadığını denetlemek ve yeni, görülmemiş sorularla ölçmek,
2. etiketlerin rastgele bir bölümünü iki insan etiketleyiciyle doğrulamak,
3. Fırat Üniversitesinin yönergelerini ve başka üniversitelerin yönetmeliklerini eklemek,
4. geçici maddelerin süre bilgisini modellemek,
5. gerçek öğrencilerle kullanıcı denemesi yapmak.

## Kaynaklar

1. Lewis, P., Perez, E., Piktus, A., ve ark. (2020). Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. *Advances in Neural Information Processing Systems 33 (NeurIPS 2020)*. arXiv:2005.11401.
2. Magesh, V., Surani, F., Dahl, M., Suzgun, M., Manning, C. D., Ho, D. E. (2025). Hallucination-Free? Assessing the Reliability of Leading AI Legal Research Tools. *Journal of Empirical Legal Studies*, 22, 216–242. doi:10.1111/jels.12413.
3. Pipitone, N., Houir Alami, G. (2024). LegalBench-RAG: A Benchmark for Retrieval-Augmented Generation in the Legal Domain. arXiv:2408.10343.
4. Joren, H., Zhang, J., Ferng, C.-S., Juan, D.-C., Taly, A., Rashtchian, C. (2025). Sufficient Context: A New Lens on Retrieval Augmented Generation Systems. *ICLR 2025*. arXiv:2411.06037.
5. Can, F., Kocberber, S., Balcik, E., Kaynak, C., Ocalan, H. C., Vursavas, O. M. (2008). Information Retrieval on Turkish Texts. *Journal of the American Society for Information Science and Technology*, 59(3), 407–421. doi:10.1002/asi.20750.
6. Köse, S. K., Baytekin, M. C., Aktaş, B., Görür, B. K., Munis, E. A., Yılmaz, D., Kartal, M. Y., Toraman, Ç. (2026). RAGTurk: Best Practices for Retrieval Augmented Generation in Turkish. arXiv:2602.03652.
7. Öztürk, C. E., Özçelik, Ş. B., Koç, A. (2023). A Transformer-Based Prior Legal Case Retrieval Method. *31st Signal Processing and Communications Applications Conference (SIU)*. doi:10.1109/SIU59756.2023.10223938.
8. Civelek, S. (2024). *Passage Retrieval on Turkish Legal Texts Using BERT*. Yüksek lisans tezi, Orta Doğu Teknik Üniversitesi.
9. Sarıyıldız, S., Yağcı, M. (2026). A Layout-Aware Hybrid Retrieval-Augmented Generation Framework for Mitigating Hallucination in Turkish Texts: Evidence from the Turkish Official Gazette. *Applied Sciences*, 16(21), 10554. doi:10.3390/app162110554. (Ön baskı: doi:10.20944/preprints202610.0038.v1.)
10. Chen, J., Xiao, S., Zhang, P., Luo, K., Lian, D., Liu, Z. (2024). M3-Embedding: Multi-Linguality, Multi-Functionality, Multi-Granularity Text Embeddings Through Self-Knowledge Distillation. *Findings of ACL 2024*, 2318–2335. doi:10.18653/v1/2024.findings-acl.137.
11. Robertson, S., Zaragoza, H. (2009). The Probabilistic Relevance Framework: BM25 and Beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389. doi:10.1561/1500000019.
12. Cormack, G. V., Clarke, C. L. A., Büttcher, S. (2009). Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods. *SIGIR '09*, 758–759. doi:10.1145/1571941.1572114.
13. Qwen Team (2024). Qwen2.5 Technical Report. arXiv:2412.15115.
14. Zheng, L., Chiang, W.-L., Sheng, Y., ve ark. (2023). Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena. *NeurIPS 2023 Datasets and Benchmarks Track*. arXiv:2306.05685.
15. Wang, L., Yang, N., Huang, X., Yang, L., Majumder, R., Wei, F. (2024). Multilingual E5 Text Embeddings: A Technical Report. arXiv:2402.05672.
16. 6698 sayılı Kişisel Verilerin Korunması Kanunu. Resmî Gazete, 7 Nisan 2016, Sayı 29677.
17. Fırat Üniversitesi Ön Lisans ve Lisans Eğitim-Öğretim Yönetmeliği. Resmî Gazete, 8 Temmuz 2024, Sayı 32596. <https://www.resmigazete.gov.tr/eskiler/2024/07/20240708-2.htm>
