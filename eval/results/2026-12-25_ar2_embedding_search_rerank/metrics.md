# AR-2 · Embedding × arama × reranker

Veri: {'yapay_zeka': 327, 'duman': 25}. **taslak** = LLM ile üretilmiş, henüz iki etiketleyiciyle doğrulanmamış sorular (gerçek sonuç olarak raporlanmamalı); **duman** = geliştirici tarafından tek kişi kontrol edilen 25 soru; **yapay_zeka** = yapay zekâ etiketleyicinin maddelerle karşılaştırıp eleyip düzelttiği sorular (insan doğrulaması değildir); **dogrulanmis** = iki etiketleyicinin onayladığı sorular.

| varyant | alt_kume | n | recall@1 | recall@5 | recall@10 | hit@5 | mrr | ndcg@10 | ms |
|---|---|---|---|---|---|---|---|---|---|
| bge-m3|dense|- | yapay_zeka | 278 | 0.802 | 0.977 | 0.989 | 0.986 | 0.888 | 0.911 | 61.011 |
| bge-m3|dense|- | duman | 20 | 0.692 | 0.900 | 0.900 | 1.000 | 0.892 | 0.850 | 28.350 |
| bge-m3|dense|rerank | yapay_zeka | 278 | 0.901 | 0.984 | 0.989 | 0.993 | 0.954 | 0.959 | 2359.813 |
| bge-m3|dense|rerank | duman | 20 | 0.642 | 0.900 | 0.917 | 1.000 | 0.863 | 0.840 | 2056.550 |
| bge-m3|hybrid|- | yapay_zeka | 278 | 0.768 | 0.977 | 0.980 | 0.986 | 0.870 | 0.894 | 33.151 |
| bge-m3|hybrid|- | duman | 20 | 0.275 | 0.825 | 0.908 | 0.850 | 0.533 | 0.625 | 32.600 |
| bge-m3|hybrid|rerank | yapay_zeka | 278 | 0.897 | 0.986 | 0.989 | 0.993 | 0.953 | 0.958 | 2010.968 |
| bge-m3|hybrid|rerank | duman | 20 | 0.642 | 0.883 | 0.900 | 1.000 | 0.850 | 0.822 | 2033.900 |
| multilingual-e5-large|dense|- | yapay_zeka | 278 | 0.730 | 0.933 | 0.969 | 0.942 | 0.835 | 0.864 | 46.878 |
| multilingual-e5-large|dense|- | duman | 20 | 0.658 | 0.883 | 0.925 | 1.000 | 0.871 | 0.831 | 27.600 |
| multilingual-e5-large|dense|rerank | yapay_zeka | 278 | 0.872 | 0.987 | 0.991 | 0.993 | 0.937 | 0.947 | 1967.529 |
| multilingual-e5-large|dense|rerank | duman | 20 | 0.658 | 0.917 | 0.933 | 1.000 | 0.900 | 0.863 | 2032.250 |
| multilingual-e5-large|hybrid|- | yapay_zeka | 278 | 0.719 | 0.960 | 0.978 | 0.968 | 0.837 | 0.869 | 31.655 |
| multilingual-e5-large|hybrid|- | duman | 20 | 0.400 | 0.800 | 0.892 | 0.850 | 0.590 | 0.654 | 32.200 |
| multilingual-e5-large|hybrid|rerank | yapay_zeka | 278 | 0.894 | 0.984 | 0.989 | 0.993 | 0.951 | 0.956 | 1967.871 |
| multilingual-e5-large|hybrid|rerank | duman | 20 | 0.658 | 0.900 | 0.917 | 1.000 | 0.887 | 0.845 | 1930.400 |
| bm25|sparse|- | yapay_zeka | 278 | 0.655 | 0.890 | 0.935 | 0.899 | 0.766 | 0.802 | 3.065 |
| bm25|sparse|- | duman | 20 | 0.275 | 0.625 | 0.692 | 0.650 | 0.422 | 0.482 | 2.750 |
| bm25|sparse|rerank | yapay_zeka | 278 | 0.890 | 0.977 | 0.982 | 0.986 | 0.945 | 0.950 | 1898.198 |
| bm25|sparse|rerank | duman | 20 | 0.642 | 0.908 | 0.925 | 1.000 | 0.854 | 0.837 | 1903.650 |
