# Ret eşiği · mevzuatta karşılığı olmayan sorular

`ret_orani` cevapsız sorularda yüksek, cevaplanabilir sorularda sıfıra yakın olmalıdır. Cevaplanabilir sorularda yalnızca eşiğin yol açtığı ret sayılır. **geliştirme** = eşik seçilirken görülen sorular; **ayrılmış** = eşik seçilirken görülmemiş sorular (asıl sonuç).

| varyant | alt_kume | soru_turu | n | reddedilen | ret_orani | recall@5 |
|---|---|---|---|---|---|---|
| eşik 0.02 | ayrılmış | cevapsız | 32 | 27 | 0.844 | – |
| eşik 0.2 | ayrılmış | cevapsız | 32 | 28 | 0.875 | – |
| eşik 0.02 | ayrılmış | cevaplanabilir | 208 | 0 | 0 | 0.990 |
| eşik 0.2 | ayrılmış | cevaplanabilir | 208 | 0 | 0 | 0.990 |
| eşik 0.02 | geliştirme | cevapsız | 22 | 17 | 0.773 | – |
| eşik 0.2 | geliştirme | cevapsız | 22 | 21 | 0.955 | – |
| eşik 0.02 | geliştirme | cevaplanabilir | 90 | 0 | 0 | 0.957 |
| eşik 0.2 | geliştirme | cevaplanabilir | 90 | 0 | 0 | 0.957 |
