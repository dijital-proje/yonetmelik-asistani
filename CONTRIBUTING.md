# Katkı rehberi

## Kurulum

```bash
cp .env.example .env
uv sync --extra ml        # yalnızca lint/birim test için `uv sync` yeterli
uv run pre-commit install
cd web && npm ci
```

## Çalışma akışı

1. Üzerinde çalışacağın issue'yu kendine ata (yoksa önce issue aç).
2. `main`'den dal aç. Dal adı: `<tür>/<issue-no>-<kısa-açıklama>`
   - örnek: `feat/12-eval-regression`, `fix/18-pdf-highlight`, `docs/20-architecture`
3. Küçük, açıklayıcı commit'ler at ([Conventional Commits](https://www.conventionalcommits.org/)):
   `feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`
4. Göndermeden önce yerelde çalıştır: `make test` (web değiştiyse `cd web && npm run build`).
5. Pull request aç, açıklamada `Closes #<issue-no>` yaz. CI yeşil olmalı ve en az **bir ekip
   arkadaşının onayı** gerekir. `main`'e doğrudan push kapalıdır.
6. PR'ı **squash merge** ile birleştir; dal otomatik silinir.

## Kurallar

- **Dil:** Kod, değişken adları ve kod yorumları İngilizce; arayüz, dokümantasyon ve rapor Türkçe.
- **Dürüstlük:** Mevzuat metni, madde numarası, tarih veya cevap asla uydurulmaz. İndirilemeyen ya da
  ayrıştırılamayan belge `docs/PROGRESS.md` ve `data/manifest.jsonl` içinde açıkça kaydedilir.
- **Gizli bilgiler:** Anahtar ve parolalar yalnızca `.env` içinde; asla commit'lenmez.
- **Testler:** Her modülün birim testi olur. Ağ, ML modeli veya Docker isteyen testler
  `network` / `ml` / `integration` işaretleriyle ayrılır (CI bunları atlar).
- **Kararlar:** Önemli teknik kararları gerekçesi ve alternatifleriyle `docs/DECISIONS.md`'ye yaz.
- **İlerleme:** Bir kilometre taşını bitirince `docs/PROGRESS.md`'yi güncelle.
- **Docker:** Yalnızca `mevzuatai-` önekli container/volume'lerle çalış; makinedeki diğer
  container'lara dokunma.
