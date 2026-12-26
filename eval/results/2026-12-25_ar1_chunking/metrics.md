# AR-1 · Bölütleme stratejisi

Veri: {'yapay_zeka': 327, 'duman': 25}. **taslak** = LLM ile üretilmiş, henüz iki etiketleyiciyle doğrulanmamış sorular (gerçek sonuç olarak raporlanmamalı); **duman** = geliştirici tarafından tek kişi kontrol edilen 25 soru; **yapay_zeka** = yapay zekâ etiketleyicinin maddelerle karşılaştırıp eleyip düzelttiği sorular (insan doğrulaması değildir); **dogrulanmis** = iki etiketleyicinin onayladığı sorular.

`sayi_uydurma_net` sonradan, kayıtlı cevaplardan (`raw.jsonl`) hesaplandı (D-023); model yeniden çalıştırılmadı.

| varyant | alt_kume | n | recall@1 | recall@5 | recall@10 | hit@5 | mrr | ndcg@10 | ms | n_cevaplanabilir | n_cevapsiz | tip_dagilimi | cevap | altin_atif | atif_kesinligi | sayi_uydurma | sayi_uydurma_net | dogru_ret | sure |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| fixed | yapay_zeka | 278 | 0.216 | 0.423 | 0.505 | 0.439 | 0.323 | 0.363 | 2097.950 | – | – | – | – | – | – | – | – | – | – |
| fixed | duman | 20 | 0.300 | 0.575 | 0.675 | 0.650 | 0.493 | 0.516 | 1971.850 | – | – | – | – | – | – | – | – | – | – |
| paragraph | yapay_zeka | 278 | 0.835 | 0.980 | 0.993 | 0.989 | 0.916 | 0.932 | 1538.212 | – | – | – | – | – | – | – | – | – | – |
| paragraph | duman | 20 | 0.642 | 0.808 | 0.942 | 0.900 | 0.815 | 0.811 | 1455.750 | – | – | – | – | – | – | – | – | – | – |
| article | yapay_zeka | 278 | 0.897 | 0.986 | 0.993 | 0.993 | 0.953 | 0.959 | 1920.234 | – | – | – | – | – | – | – | – | – | – |
| article | duman | 20 | 0.642 | 0.883 | 0.925 | 1.000 | 0.850 | 0.831 | 1943.650 | – | – | – | – | – | – | – | – | – | – |
| fixed (üretim) | yapay_zeka | – | – | – | – | – | – | – | – | 40 | 10 | cok_madde: 2, tarihe_bagli: 6, tek_madde: 32 | 0.925 | 0.405 | 0.351 | 0.086 | 0.009 | 0.700 | 14.923 |
| fixed (üretim) | duman | – | – | – | – | – | – | – | – | 20 | 5 | tek_madde: 20 | 1.000 | 0.500 | 0.450 | 0.000 | 0.000 | 1.000 | 13.241 |
| paragraph (üretim) | yapay_zeka | – | – | – | – | – | – | – | – | 40 | 10 | cok_madde: 2, tarihe_bagli: 6, tek_madde: 32 | 0.975 | 0.897 | 0.722 | 0.041 | 0.000 | 0.700 | 11.584 |
| paragraph (üretim) | duman | – | – | – | – | – | – | – | – | 20 | 5 | tek_madde: 20 | 1.000 | 0.750 | 0.633 | 0.000 | 0.000 | 1.000 | 10.180 |
| article (üretim) | yapay_zeka | – | – | – | – | – | – | – | – | 40 | 10 | cok_madde: 2, tarihe_bagli: 6, tek_madde: 32 | 0.950 | 0.921 | 0.739 | 0.116 | 0.000 | 0.600 | 12.112 |
| article (üretim) | duman | – | – | – | – | – | – | – | – | 20 | 5 | tek_madde: 20 | 0.950 | 0.895 | 0.781 | 0.018 | 0.000 | 1.000 | 10.689 |
