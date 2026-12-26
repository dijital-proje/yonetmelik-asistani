# Ablation · temel → +madde → +hibrit → +eşanlamlı → +reranker → +atıf → +doğrulama

Veri: {'yapay_zeka': 327, 'duman': 25}. **taslak** = LLM ile üretilmiş, henüz iki etiketleyiciyle doğrulanmamış sorular (gerçek sonuç olarak raporlanmamalı); **duman** = geliştirici tarafından tek kişi kontrol edilen 25 soru; **yapay_zeka** = yapay zekâ etiketleyicinin maddelerle karşılaştırıp eleyip düzelttiği sorular (insan doğrulaması değildir); **dogrulanmis** = iki etiketleyicinin onayladığı sorular.

`sayi_uydurma_net` sonradan, kayıtlı cevaplardan (`raw.jsonl`) hesaplandı (D-023); model yeniden çalıştırılmadı.

| varyant | alt_kume | n | recall@1 | recall@5 | recall@10 | hit@5 | mrr | ndcg@10 | ms | n_cevaplanabilir | n_cevapsiz | tip_dagilimi | cevap | altin_atif | atif_kesinligi | sayi_uydurma | sayi_uydurma_net | dogru_ret | sure |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| temel (fixed, dense) | yapay_zeka | 278 | 0.236 | 0.428 | 0.478 | 0.446 | 0.326 | 0.356 | 48.946 | – | – | – | – | – | – | – | – | – | – |
| temel (fixed, dense) | duman | 20 | 0.392 | 0.575 | 0.650 | 0.650 | 0.560 | 0.552 | 27.500 | – | – | – | – | – | – | – | – | – | – |
| +madde bölütleme | yapay_zeka | 278 | 0.806 | 0.980 | 0.989 | 0.989 | 0.892 | 0.914 | 27.356 | – | – | – | – | – | – | – | – | – | – |
| +madde bölütleme | duman | 20 | 0.767 | 0.900 | 0.925 | 1.000 | 0.942 | 0.893 | 27.950 | – | – | – | – | – | – | – | – | – | – |
| +hibrit | yapay_zeka | 278 | 0.797 | 0.977 | 0.984 | 0.986 | 0.888 | 0.909 | 32.576 | – | – | – | – | – | – | – | – | – | – |
| +hibrit | duman | 20 | 0.417 | 0.858 | 0.858 | 0.950 | 0.672 | 0.688 | 32.100 | – | – | – | – | – | – | – | – | – | – |
| +eşanlamlılar | yapay_zeka | 278 | 0.768 | 0.977 | 0.980 | 0.986 | 0.870 | 0.894 | 34.072 | – | – | – | – | – | – | – | – | – | – |
| +eşanlamlılar | duman | 20 | 0.275 | 0.825 | 0.908 | 0.850 | 0.533 | 0.625 | 33.350 | – | – | – | – | – | – | – | – | – | – |
| +reranker | yapay_zeka | 278 | 0.897 | 0.986 | 0.989 | 0.993 | 0.953 | 0.958 | 1920.921 | – | – | – | – | – | – | – | – | – | – |
| +reranker | duman | 20 | 0.642 | 0.883 | 0.900 | 1.000 | 0.850 | 0.822 | 1900.400 | – | – | – | – | – | – | – | – | – | – |
| +atıf genişletme | yapay_zeka | 278 | 0.897 | 0.986 | 0.993 | 0.993 | 0.953 | 0.959 | 1929.104 | – | – | – | – | – | – | – | – | – | – |
| +atıf genişletme | duman | 20 | 0.642 | 0.883 | 0.925 | 1.000 | 0.850 | 0.831 | 1908.450 | – | – | – | – | – | – | – | – | – | – |
| +atıf genişletme (doğrulamasız üretim) | yapay_zeka | – | – | – | – | – | – | – | – | 40 | 10 | cok_madde: 2, tarihe_bagli: 6, tek_madde: 32 | 0.975 | 0.897 | 0.694 | 0.100 | 0.000 | 0.600 | 10.858 |
| +atıf genişletme (doğrulamasız üretim) | duman | – | – | – | – | – | – | – | – | 20 | 5 | tek_madde: 20 | 0.950 | 0.895 | 0.754 | 0.018 | 0.000 | 1.000 | 10.174 |
| +doğrulama (hibrit) | yapay_zeka | – | – | – | – | – | – | – | – | 40 | 10 | cok_madde: 2, tarihe_bagli: 6, tek_madde: 32 | 0.950 | 0.947 | 0.743 | 0.114 | 0.000 | 0.600 | 10.124 |
| +doğrulama (hibrit) | duman | – | – | – | – | – | – | – | – | 20 | 5 | tek_madde: 20 | 0.950 | 0.895 | 0.763 | 0.018 | 0.000 | 1.000 | 7.891 |
