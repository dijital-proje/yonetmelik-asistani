# AR-3 · Tarihe duyarlı getirme

Veri: {'taslak': 60}. **taslak** = LLM ile üretilmiş, henüz iki etiketleyiciyle doğrulanmamış sorular (gerçek sonuç olarak raporlanmamalı); **duman** = geliştirici tarafından tek kişi kontrol edilen 25 soru; **dogrulanmis** = iki etiketleyicinin onayladığı sorular.

`degisiklik_uyarisi_orani`: altın maddenin, referans tarihinden sonra değiştiği için uyarıyla işaretlendiği soruların oranı. Bu alt kümedeki tüm maddeler referans tarihinden sonra değiştiğinden ideal değer 1,0'dır. Eski madde metinleri sistemde olmadığından (D-009) tarih filtresi getirme sırasını değil, uyarıları ve mülga madde elemeyi etkiler.

| varyant | alt_kume | n | recall@5 | mrr | degisiklik_uyarisi_orani |
|---|---|---|---|---|---|
| tarih filtresi kapalı | taslak | 60 | 0.983 | 0.935 | 0.000 |
| tarih filtresi açık | taslak | 60 | 0.983 | 0.935 | 0.983 |
