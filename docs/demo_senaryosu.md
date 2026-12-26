# Demo senaryosu (5 dakika)

Bir kişi anlatır, bir kişi bilgisayarı kullanır. Üniversite yönetmeliğinden alıntı birkaç saniyede gelir; modelin yazdığı cevap yaklaşık 10, onarım gerekirse 20 saniye sürer; bu arada anlatmaya devam edin.

## Önce: hazırlık (sunumdan en az 20 dakika önce)

Docker Desktop ve Ollama açık olsun. Repo klasöründe:

```bash
docker compose up -d postgres qdrant
make api        # 1. terminal, açık kalsın
make web        # 2. terminal, açık kalsın
```

- [ ] <http://localhost:5173> açılıyor, sağ üstte "Model: qwen2.5:7b (yerel)" yazıyor.
- [ ] Formda **Fırat Üniversitesi** seçili (tek üniversite olduğu için kendiliğinden gelir).
- [ ] **Aşağıdaki dört soruyu ve yedek soruyu bir kez sorun.** İlk soru modelleri belleğe yüklediği için uzun sürer. Cevaplar beklenenden farklıysa o soruyu atlayın.
- [ ] Yönetici girişi çalışıyor (kullanıcı yoksa: `uv run mevzuatai create-admin --username admin`).
- [ ] Sayfayı yenileyin; tarayıcı yakınlaştırması %125, bildirimler kapalı, bilgisayar prizde.
- [ ] Yedek: `docs/img/` klasöründeki ekran görüntüleri ayrı bir sekmede hazır.

## Akış

| Süre | Ekranda | Söylenecek |
|---|---|---|
| 0:00–0:30 | Ana sayfa | "Yönetmelikler dağınık ve dili ağır. Genel sohbet botları da kaynak göstermeden cevap verebiliyor. Biz yalnızca resmî metne dayanan ve kaynağını gösteren bir asistan yaptık. Model bu bilgisayarda çalışıyor." |
| 0:30–1:10 | **Soru 1:** "Ara sınavın geçme notuma etkisi en fazla yüzde kaç olabilir?" | "%40'tan az, %60'tan fazla olamaz: Fırat Üniversitesi yönetmeliği, md. 25, 3. fıkra. Bu cevabı yapay zekâ yazmadı, kuralın kendisi gösteriliyor. Kural netse yorum katmıyoruz." |
| 1:10–1:55 | **Soru 2:** "Tez izleme komitesi kaç öğretim üyesinden oluşur?" → atıfa tıkla → **PDF'te aç** | "Üç öğretim üyesi, dayanağı md. 20, 2. fıkra. Tıklayınca resmî PDF'in 7. sayfası açılıyor ve madde vurgulanıyor. Madde numarasını model değil kod yazıyor; olmayan bir maddeye atıf yapamaz." |
| 1:55–2:35 | **Soru 3:** Giriş yılı **2019** → "Yüksek lisansa başvurmak için ALES puanı en az kaç olmalı?" | "En az 55. Bu madde 2019'dan sonra değiştiği için kartta uyarı çıkıyor. Eski metin elimizde yok; uydurmak yerine bunu söylüyoruz." |
| 2:35–3:10 | Giriş yılını sıfırla. **Soru 4:** "Üniversitenin yemekhanesinde öğle yemeği ücreti ne kadar?" | "Mevzuatta bunun karşılığı yok, sistem de öyle diyor. Bu her zaman çalışmıyor; birazdan sayısını vereceğiz." |
| 3:10–3:50 | **Yönetici** → panolar | "Hangi konular soruluyor, hangileri cevapsız kalıyor görülüyor. Kayıtta kullanıcı kimliği yok, kişisel bilgi kalıpları maskeleniyor." |
| 3:50–4:40 | Sonuç slaydı ya da `docs/rapor/sonuclar.md` | "En büyük kazanç metni maddelere göre bölmekten geldi: doğru maddeyi ilk beşte bulma oranı 0,43'ten 0,98'e çıktı. Hibrit arama beklediğimiz katkıyı vermedi. Fırat yönetmeliğinde hiç görmediği 20 sorunun 18'ini doğru cevapladı, 2'sinde 'bulunamadı' dedi. Zayıf yanımız ulusal mevzuat: cevabı olmayan 32 yeni sorunun 4'ünü ilgisiz maddeyle cevaplamıştı; sonra eşiği yükselttik." |
| 4:40–5:00 | Ana sayfa | "Sırada üniversitenin yönergeleri, başka üniversiteler ve 'bu kaynak soruyu gerçekten yanıtlıyor mu' denetimi var. Teşekkürler." |

**Yedek soru:** "Yandal sertifikası diploma yerine geçer mi?" (Beklenen: geçmez, sertifika verilir; Fırat yönetmeliği md. 16/f. 1.)

Beklenen cevaplar 26 Aralık 2026 deney kayıtlarından alındı. Soru 3'ün **giriş yılı seçili hâli kayıtlarda yok**; provada mutlaka deneyin.

## Canlı sormayın

| Soru | Neden |
|---|---|
| Kınama cezası hangi davranışlarda verilir? | Öğrenci yerine personel cezasını anlatıyor |
| İlişiği kesilen öğrenciler için af var mı? | Süresi geçmiş bir geçici maddeyi anlatıyor |
| Örgün programda derslerin yüzde kaçı uzaktan verilebilir? | Hüküm varken "bulunamadı" diyor |
| Doktora yeterlik sınavına yılda kaç kez girebilirim? | İlgisiz bir geçici maddeyle cevap veriyor |
| Dört yıllık lisansı en fazla kaç yılda bitirmeliyim? | "Yedi yıl" doğru, ama ikinci cümle bozuk |

Biri sorarsa saklamayın: "Bunu biliyoruz, raporun sınırlılıklar bölümünde yazıyor" deyin.

## Gelebilecek sorular

- **ChatGPT'den farkı ne?** Yalnızca indirdiğimiz resmî metinden cevap verir, her cümlenin maddesini gösterir ve yerel çalışır.
- **Hiç uydurmaz mı?** Hayır, böyle bir iddiamız yok. Atıftaki madde her zaman gerçektir ama soruyla ilgisiz olabilir.
- **Test sorularını kim etiketledi?** Taslakları yerel model üretti, 327 soruluk seti zaman kısıtı nedeniyle yapay zekâ aracı etiketledi; insan doğrulaması yapılmadı. 25 soruluk küçük seti geliştirici kontrol etti.
- **Neden 7 milyar parametreli model?** 18 GB bellekli bir dizüstünde embedding ve reranker ile birlikte sığıyor. Daha büyük model ayardan seçilebilir.
- **Mevzuat değişince ne oluyor?** Belgeler yeniden indirilince değişen dosya özetinden anlaşılır, yeni sürüm oluşur ve testler yeniden koşturulur.
- **Hangi üniversiteler var?** Şimdilik yalnızca Fırat Üniversitesinin ön lisans ve lisans yönetmeliği. Senato esasları ve yönergeler yok; tek ders gibi oraya bırakılan konularda cevap veremez.
- **Cevap neden resmî dilde?** Model sadeleştirirken kuralı bozabiliyordu; bu yüzden net kuralları aynen gösteriyoruz.

## Bir şey ters giderse

| Belirti | Çözüm |
|---|---|
| Cevap gelmiyor | Ollama açık mı: `ollama list`. Açıksa 30 saniye bekleyin |
| "Sunucu hatası" | 1. terminalde hata var mı bakın, `make api` ile yeniden başlatın |
| Kaynak bulunmuyor, bağlantı hatası | `docker compose up -d postgres qdrant` |
| Hiçbiri olmadı | Ekran görüntülerinden devam edin |
