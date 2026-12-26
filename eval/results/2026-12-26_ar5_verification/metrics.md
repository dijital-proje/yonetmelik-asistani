# AR-5 · Doğrulama katmanı

Veri: {'yapay_zeka': 327, 'duman': 25}. **taslak** = LLM ile üretilmiş, henüz iki etiketleyiciyle doğrulanmamış sorular (gerçek sonuç olarak raporlanmamalı); **duman** = geliştirici tarafından tek kişi kontrol edilen 25 soru; **yapay_zeka** = yapay zekâ etiketleyicinin maddelerle karşılaştırıp eleyip düzelttiği sorular (insan doğrulaması değildir); **dogrulanmis** = iki etiketleyicinin onayladığı sorular.

Metrikler: `cevap` = cevaplanabilir sorularda cevap verme oranı; `altin_atif` = cevapların altın maddeye atıf yapma oranı; `atif_kesinligi` = atıfların altın kümede olma oranı; `sayi_uydurma` = atıf yapılan maddede geçmeyen bir sayı içeren cümle oranı (uydurma için deterministik vekil ölçü); `dogru_ret` = cevapsız sorularda 'bulunamadı' deme oranı; `sure` = soru başına saniye.

`sayi_uydurma_net` sonradan, kayıtlı cevaplardan (`raw.jsonl`) hesaplandı (D-023); model yeniden çalıştırılmadı.

| varyant | alt_kume | n_cevaplanabilir | n_cevapsiz | tip_dagilimi | cevap | altin_atif | atif_kesinligi | sayi_uydurma | sayi_uydurma_net | dogru_ret | sure |
|---|---|---|---|---|---|---|---|---|---|---|---|
| doğrulama yok | yapay_zeka | 40 | 10 | cok_madde: 2, tarihe_bagli: 6, tek_madde: 32 | 0.975 | 0.897 | 0.686 | 0.107 | 0.000 | 0.600 | 7.665 |
| doğrulama yok | duman | 20 | 5 | tek_madde: 20 | 0.950 | 0.895 | 0.737 | 0.018 | 0.000 | 1.000 | 6.776 |
| kural | yapay_zeka | 40 | 10 | cok_madde: 2, tarihe_bagli: 6, tek_madde: 32 | 0.900 | 0.778 | 0.637 | 0.000 | 0.000 | 0.700 | 9.377 |
| kural | duman | 20 | 5 | tek_madde: 20 | 0.900 | 0.889 | 0.750 | 0.000 | 0.000 | 1.000 | 7.798 |
| LLM hakem | yapay_zeka | 40 | 10 | cok_madde: 2, tarihe_bagli: 6, tek_madde: 32 | 0.950 | 0.868 | 0.700 | 0.132 | 0.000 | 0.600 | 12.497 |
| LLM hakem | duman | 20 | 5 | tek_madde: 20 | 0.950 | 0.842 | 0.728 | 0.018 | 0.000 | 1.000 | 10.283 |
| hibrit | yapay_zeka | 40 | 10 | cok_madde: 2, tarihe_bagli: 6, tek_madde: 32 | 0.950 | 0.947 | 0.743 | 0.114 | 0.000 | 0.600 | 9.665 |
| hibrit | duman | 20 | 5 | tek_madde: 20 | 0.950 | 0.895 | 0.763 | 0.018 | 0.000 | 1.000 | 7.949 |
