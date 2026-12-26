# AR-5 · Doğrulama katmanı

Veri: {'taslak': 466, 'duman': 25}. **taslak** = LLM ile üretilmiş, henüz iki etiketleyiciyle doğrulanmamış sorular (gerçek sonuç olarak raporlanmamalı); **duman** = geliştirici tarafından tek kişi kontrol edilen 25 soru; **dogrulanmis** = iki etiketleyicinin onayladığı sorular.

Metrikler: `cevap` = cevaplanabilir sorularda cevap verme oranı; `altin_atif` = cevapların altın maddeye atıf yapma oranı; `atif_kesinligi` = atıfların altın kümede olma oranı; `sayi_uydurma` = atıf yapılan maddede geçmeyen bir sayı içeren cümle oranı (uydurma için deterministik vekil ölçü); `dogru_ret` = cevapsız sorularda 'bulunamadı' deme oranı; `sure` = soru başına saniye.

| varyant | alt_kume | n_cevaplanabilir | n_cevapsiz | cevap | altin_atif | atif_kesinligi | sayi_uydurma | dogru_ret | sure |
|---|---|---|---|---|---|---|---|---|---|
| doğrulama yok | taslak | 40 | 10 | 0.950 | 0.816 | 0.693 | 0.089 | 0.800 | 7.969 |
| doğrulama yok | duman | 20 | 5 | 0.950 | 0.895 | 0.737 | 0.018 | 1.000 | 6.859 |
| kural | taslak | 40 | 10 | 0.825 | 0.667 | 0.598 | 0.000 | 0.900 | 9.117 |
| kural | duman | 20 | 5 | 0.900 | 0.889 | 0.750 | 0.000 | 1.000 | 11.042 |
| LLM hakem | taslak | 40 | 10 | 0.925 | 0.730 | 0.644 | 0.054 | 0.800 | 22.426 |
| LLM hakem | duman | 20 | 5 | 0.950 | 0.842 | 0.728 | 0.018 | 1.000 | 16.975 |
| hibrit | taslak | 40 | 10 | 0.950 | 0.763 | 0.678 | 0.053 | 0.800 | 12.578 |
| hibrit | duman | 20 | 5 | 0.950 | 0.895 | 0.763 | 0.018 | 1.000 | 9.473 |
