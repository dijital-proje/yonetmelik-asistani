# Demo senaryosu (5 dakika)

Bir kişi anlatır, bir kişi bilgisayarı kullanır. Bir cevap yaklaşık 10 saniye, onarım gerekirse 20 saniye sürer; bu arada anlatmaya devam edin.

## Önce: hazırlık (sunumdan en az 20 dakika önce)

Docker Desktop ve Ollama açık olsun. Repo klasöründe:

```bash
docker compose up -d postgres qdrant
make api        # 1. terminal, açık kalsın
make web        # 2. terminal, açık kalsın
```

- [ ] <http://localhost:5173> açılıyor, sağ üstte "Model: qwen2.5:7b (yerel)" yazıyor.
- [ ] **Aşağıdaki dört soruyu bir kez sorun.** İlk soru modelleri belleğe yüklediği için uzun sürer. Cevaplar beklenenden farklıysa o soruyu atlayın.
- [ ] Yönetici girişi çalışıyor (kullanıcı yoksa: `uv run mevzuatai create-admin --username admin`).
- [ ] Sayfayı yenileyin; tarayıcı yakınlaştırması %125, bildirimler kapalı, bilgisayar prizde.
- [ ] Yedek: `docs/img/` klasöründeki ekran görüntüleri ayrı bir sekmede hazır.

## Akış

| Süre | Ekranda | Söylenecek |
|---|---|---|
| 0:00–0:30 | Ana sayfa | "Yönetmelikler dağınık ve dili ağır. Genel sohbet botları da kaynak göstermeden cevap verebiliyor. Biz yalnızca resmî metne dayanan ve kaynağını gösteren bir asistan yaptık. Model bu bilgisayarda çalışıyor." |
| 0:30–1:45 | **Soru 1:** "Tez izleme komitesi kaç öğretim üyesinden oluşur?" → atıfa tıkla → **PDF'te aç** | "Üç öğretim üyesi, dayanağı md. 20, 2. fıkra. Tıklayınca resmî PDF'in 7. sayfası açılıyor ve madde vurgulanıyor. Madde numarasını model değil kod yazıyor; olmayan bir maddeye atıf yapamaz." |
| 1:45–2:30 | **Soru 2:** Giriş yılı **2019** → "Yüksek lisansa başvurmak için ALES puanı en az kaç olmalı?" | "En az 55. Bu madde 2019'dan sonra değiştiği için kartta uyarı çıkıyor. Eski metin elimizde yok; uydurmak yerine bunu söylüyoruz." |
| 2:30–3:10 | Giriş yılını sıfırla. **Soru 3:** "Üniversitenin yemekhanesinde öğle yemeği ücreti ne kadar?" | "Mevzuatta bunun karşılığı yok, sistem de öyle diyor. Bu her zaman çalışmıyor; birazdan sayısını vereceğiz." |
| 3:10–3:50 | **Yönetici** → panolar | "Hangi konular soruluyor, hangileri cevapsız kalıyor görülüyor. Kayıtta kullanıcı kimliği yok, kişisel bilgi kalıpları maskeleniyor." |
| 3:50–4:40 | Sonuç slaydı ya da `docs/rapor/sonuclar.md` | "En büyük kazanç metni maddelere göre bölmekten geldi: doğru maddeyi ilk beşte bulma oranı 0,43'ten 0,98'e çıktı. Hibrit arama beklediğimiz katkıyı vermedi. En önemli eksik: mevzuatta cevabı olmayan 32 yeni sorunun 4'ünü ilgisiz maddeyle cevapladı." |
| 4:40–5:00 | Ana sayfa | "Sırada üniversitemizin kendi yönetmelikleri ve 'bu kaynak soruyu gerçekten yanıtlıyor mu' denetimi var. Teşekkürler." |

**Yedek soru:** "Yandal sertifikası diploma yerine geçer mi?" (Beklenen: geçmez, md. 18/f. 2.)

Beklenen cevaplar 26 Aralık 2026 deney kayıtlarından alındı. Soru 2'nin **giriş yılı seçili hâli kayıtlarda yok**; provada mutlaka deneyin.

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
- **Bizim üniversitenin yönetmeliği var mı?** Henüz yok; altyapı hazır, yönetici panelinden yüklenebilir.

## Bir şey ters giderse

| Belirti | Çözüm |
|---|---|
| Cevap gelmiyor | Ollama açık mı: `ollama list`. Açıksa 30 saniye bekleyin |
| "Sunucu hatası" | 1. terminalde hata var mı bakın, `make api` ile yeniden başlatın |
| Kaynak bulunmuyor, bağlantı hatası | `docker compose up -d postgres qdrant` |
| Hiçbiri olmadı | Ekran görüntülerinden devam edin |
