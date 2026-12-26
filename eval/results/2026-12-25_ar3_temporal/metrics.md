# AR-3 · Tarihe duyarlı getirme

Veri: {'yapay_zeka': 44}. **taslak** = LLM ile üretilmiş, henüz iki etiketleyiciyle doğrulanmamış sorular (gerçek sonuç olarak raporlanmamalı); **duman** = geliştirici tarafından tek kişi kontrol edilen 25 soru; **yapay_zeka** = yapay zekâ etiketleyicinin maddelerle karşılaştırıp eleyip düzelttiği sorular (insan doğrulaması değildir); **dogrulanmis** = iki etiketleyicinin onayladığı sorular.

`degisiklik_uyarisi_orani`: altın maddenin, referans tarihinden sonra değiştiği için uyarıyla işaretlendiği soruların oranı. Bu alt kümedeki tüm maddeler referans tarihinden sonra değiştiğinden ideal değer 1,0'dır. Eski madde metinleri sistemde olmadığından (D-009) tarih filtresi getirme sırasını değil, uyarıları ve mülga madde elemeyi etkiler.

| varyant | alt_kume | n | recall@5 | mrr | degisiklik_uyarisi_orani |
|---|---|---|---|---|---|
| tarih filtresi kapalı | yapay_zeka | 44 | 0.989 | 0.947 | 0.000 |
| tarih filtresi açık | yapay_zeka | 44 | 0.989 | 0.962 | 0.977 |
