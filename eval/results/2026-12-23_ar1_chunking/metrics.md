# AR-1 · Bölütleme stratejisi

Veri: {'taslak': 466, 'duman': 25}. **taslak** = LLM ile üretilmiş, henüz iki etiketleyiciyle doğrulanmamış sorular (gerçek sonuç olarak raporlanmamalı); **duman** = geliştirici tarafından tek kişi kontrol edilen 25 soru; **dogrulanmis** = iki etiketleyicinin onayladığı sorular.

| varyant | alt_kume | n | recall@1 | recall@5 | recall@10 | hit@5 | mrr | ndcg@10 | ms | n_cevaplanabilir | n_cevapsiz | cevap | altin_atif | atif_kesinligi | sayi_uydurma | dogru_ret | sure |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| fixed | taslak | 406 | 0.185 | 0.385 | 0.498 | 0.448 | 0.325 | 0.350 | 2139.722 | – | – | – | – | – | – | – | – |
| fixed | duman | 20 | 0.300 | 0.575 | 0.675 | 0.650 | 0.493 | 0.516 | 2108.450 | – | – | – | – | – | – | – | – |
| paragraph | taslak | 406 | 0.687 | 0.877 | 0.954 | 0.953 | 0.854 | 0.849 | 1622.938 | – | – | – | – | – | – | – | – |
| paragraph | duman | 20 | 0.642 | 0.808 | 0.942 | 0.900 | 0.815 | 0.811 | 1485.850 | – | – | – | – | – | – | – | – |
| article | taslak | 406 | 0.751 | 0.892 | 0.959 | 0.970 | 0.897 | 0.882 | 1965.227 | – | – | – | – | – | – | – | – |
| article | duman | 20 | 0.642 | 0.883 | 0.925 | 1.000 | 0.850 | 0.831 | 1925.950 | – | – | – | – | – | – | – | – |
| fixed (üretim) | taslak | – | – | – | – | – | – | – | – | 40 | 10 | 0.875 | 0.343 | 0.252 | 0.079 | 0.900 | 14.344 |
| fixed (üretim) | duman | – | – | – | – | – | – | – | – | 20 | 5 | 1.000 | 0.500 | 0.450 | 0.000 | 1.000 | 13.238 |
| paragraph (üretim) | taslak | – | – | – | – | – | – | – | – | 40 | 10 | 0.900 | 0.917 | 0.676 | 0.042 | 0.800 | 11.301 |
| paragraph (üretim) | duman | – | – | – | – | – | – | – | – | 20 | 5 | 1.000 | 0.750 | 0.633 | 0.000 | 1.000 | 10.071 |
| article (üretim) | taslak | – | – | – | – | – | – | – | – | 40 | 10 | 0.950 | 0.763 | 0.678 | 0.053 | 0.800 | 12.361 |
| article (üretim) | duman | – | – | – | – | – | – | – | – | 20 | 5 | 0.950 | 0.895 | 0.781 | 0.018 | 1.000 | 10.598 |
