# Ablation · temel → +madde → +hibrit → +eşanlamlı → +reranker → +atıf → +doğrulama

Veri: {'taslak': 466, 'duman': 25}. **taslak** = LLM ile üretilmiş, henüz iki etiketleyiciyle doğrulanmamış sorular (gerçek sonuç olarak raporlanmamalı); **duman** = geliştirici tarafından tek kişi kontrol edilen 25 soru; **dogrulanmis** = iki etiketleyicinin onayladığı sorular.

| varyant | alt_kume | n | recall@1 | recall@5 | recall@10 | hit@5 | mrr | ndcg@10 | ms | n_cevaplanabilir | n_cevapsiz | cevap | altin_atif | atif_kesinligi | sayi_uydurma | dogru_ret | sure |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| temel (fixed, dense) | taslak | 406 | 0.182 | 0.347 | 0.409 | 0.392 | 0.294 | 0.303 | 26.988 | – | – | – | – | – | – | – | – |
| temel (fixed, dense) | duman | 20 | 0.392 | 0.575 | 0.650 | 0.650 | 0.560 | 0.552 | 24.850 | – | – | – | – | – | – | – | – |
| +madde bölütleme | taslak | 406 | 0.608 | 0.847 | 0.878 | 0.916 | 0.786 | 0.776 | 25.732 | – | – | – | – | – | – | – | – |
| +madde bölütleme | duman | 20 | 0.767 | 0.900 | 0.925 | 1.000 | 0.942 | 0.893 | 26.750 | – | – | – | – | – | – | – | – |
| +hibrit | taslak | 406 | 0.645 | 0.860 | 0.895 | 0.933 | 0.817 | 0.803 | 31.904 | – | – | – | – | – | – | – | – |
| +hibrit | duman | 20 | 0.417 | 0.858 | 0.858 | 0.950 | 0.672 | 0.688 | 33.050 | – | – | – | – | – | – | – | – |
| +eşanlamlılar | taslak | 406 | 0.626 | 0.851 | 0.890 | 0.926 | 0.804 | 0.791 | 31.357 | – | – | – | – | – | – | – | – |
| +eşanlamlılar | duman | 20 | 0.275 | 0.825 | 0.908 | 0.850 | 0.533 | 0.625 | 29.050 | – | – | – | – | – | – | – | – |
| +reranker | taslak | 406 | 0.751 | 0.892 | 0.914 | 0.970 | 0.897 | 0.865 | 2003.241 | – | – | – | – | – | – | – | – |
| +reranker | duman | 20 | 0.642 | 0.883 | 0.900 | 1.000 | 0.850 | 0.822 | 2003.050 | – | – | – | – | – | – | – | – |
| +atıf genişletme | taslak | 406 | 0.751 | 0.892 | 0.959 | 0.970 | 0.897 | 0.882 | 2069.431 | – | – | – | – | – | – | – | – |
| +atıf genişletme | duman | 20 | 0.642 | 0.883 | 0.925 | 1.000 | 0.850 | 0.831 | 1966.450 | – | – | – | – | – | – | – | – |
| +atıf genişletme (doğrulamasız üretim) | taslak | – | – | – | – | – | – | – | – | 40 | 10 | 0.950 | 0.816 | 0.695 | 0.089 | 0.800 | 24.840 |
| +atıf genişletme (doğrulamasız üretim) | duman | – | – | – | – | – | – | – | – | 20 | 5 | 0.950 | 0.895 | 0.754 | 0.018 | 1.000 | 18.821 |
| +doğrulama (hibrit) | taslak | – | – | – | – | – | – | – | – | 40 | 10 | 0.950 | 0.763 | 0.678 | 0.053 | 0.800 | 10.207 |
| +doğrulama (hibrit) | duman | – | – | – | – | – | – | – | – | 20 | 5 | 0.950 | 0.895 | 0.763 | 0.018 | 1.000 | 8.378 |
