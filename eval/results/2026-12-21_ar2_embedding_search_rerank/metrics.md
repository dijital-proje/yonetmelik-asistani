# AR-2 · Embedding × arama × reranker

Veri: {'taslak': 466, 'duman': 25}. **taslak** = LLM ile üretilmiş, henüz iki etiketleyiciyle doğrulanmamış sorular (gerçek sonuç olarak raporlanmamalı); **duman** = geliştirici tarafından tek kişi kontrol edilen 25 soru; **dogrulanmis** = iki etiketleyicinin onayladığı sorular.

| varyant | alt_kume | n | recall@1 | recall@5 | recall@10 | hit@5 | mrr | ndcg@10 | ms |
|---|---|---|---|---|---|---|---|---|---|
| bge-m3|dense|- | taslak | 406 | 0.595 | 0.844 | 0.882 | 0.914 | 0.778 | 0.770 | 50.660 |
| bge-m3|dense|- | duman | 20 | 0.692 | 0.900 | 0.900 | 1.000 | 0.892 | 0.850 | 27.500 |
| bge-m3|dense|rerank | taslak | 406 | 0.751 | 0.887 | 0.904 | 0.966 | 0.897 | 0.862 | 2054.010 |
| bge-m3|dense|rerank | duman | 20 | 0.642 | 0.900 | 0.917 | 1.000 | 0.863 | 0.840 | 1904.900 |
| bge-m3|hybrid|- | taslak | 406 | 0.626 | 0.851 | 0.890 | 0.926 | 0.804 | 0.791 | 32.978 |
| bge-m3|hybrid|- | duman | 20 | 0.275 | 0.825 | 0.908 | 0.850 | 0.533 | 0.625 | 32.850 |
| bge-m3|hybrid|rerank | taslak | 406 | 0.751 | 0.892 | 0.914 | 0.970 | 0.897 | 0.865 | 2015.473 |
| bge-m3|hybrid|rerank | duman | 20 | 0.642 | 0.883 | 0.900 | 1.000 | 0.850 | 0.822 | 2040.300 |
| multilingual-e5-large|dense|- | taslak | 406 | 0.575 | 0.812 | 0.853 | 0.884 | 0.750 | 0.745 | 28.182 |
| multilingual-e5-large|dense|- | duman | 20 | 0.658 | 0.883 | 0.925 | 1.000 | 0.871 | 0.831 | 27.750 |
| multilingual-e5-large|dense|rerank | taslak | 406 | 0.736 | 0.890 | 0.906 | 0.968 | 0.889 | 0.858 | 2102.793 |
| multilingual-e5-large|dense|rerank | duman | 20 | 0.658 | 0.917 | 0.933 | 1.000 | 0.900 | 0.863 | 2048.950 |
| multilingual-e5-large|hybrid|- | taslak | 406 | 0.594 | 0.845 | 0.871 | 0.919 | 0.773 | 0.768 | 31.874 |
| multilingual-e5-large|hybrid|- | duman | 20 | 0.400 | 0.800 | 0.892 | 0.850 | 0.590 | 0.654 | 33.350 |
| multilingual-e5-large|hybrid|rerank | taslak | 406 | 0.738 | 0.894 | 0.915 | 0.975 | 0.891 | 0.862 | 2053.337 |
| multilingual-e5-large|hybrid|rerank | duman | 20 | 0.658 | 0.900 | 0.917 | 1.000 | 0.887 | 0.845 | 1986.650 |
| bm25|sparse|- | taslak | 406 | 0.515 | 0.781 | 0.833 | 0.850 | 0.690 | 0.700 | 5.498 |
| bm25|sparse|- | duman | 20 | 0.275 | 0.625 | 0.692 | 0.650 | 0.422 | 0.482 | 4.350 |
| bm25|sparse|rerank | taslak | 406 | 0.728 | 0.878 | 0.895 | 0.953 | 0.876 | 0.845 | 1952.007 |
| bm25|sparse|rerank | duman | 20 | 0.642 | 0.908 | 0.925 | 1.000 | 0.854 | 0.837 | 1926.350 |
