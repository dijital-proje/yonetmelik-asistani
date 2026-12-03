# Teknik Kararlar

Biçim: **Karar** — gerekçe — alternatifler.

## D-001 · Repo kökü = çalışma klasörü (2026-12-03)
Ekip isteğiyle proje doğrudan `Dijital Proje/` klasörüne kuruldu; brief'teki `mevzuatai/` alt klasörü açılmadı. Python paketi yine `src/mevzuatai/`.

## D-002 · Ollama host üzerinde, Docker'da değil (2026-12-03)
macOS'ta Docker container'ları Apple Silicon GPU'suna (Metal) erişemez; Ollama container içinde yalnızca CPU ile çalışır ve 7B model için çok yavaştır. Host'ta Ollama 0.32.5 ve `qwen2.5:7b` zaten kurulu. API container'ı `host.docker.internal:11434` üzerinden erişir. Compose'da `ollama` servisi `--profile ollama` ile Linux/GPU sunucular için opsiyonel bırakıldı.
Alternatif: Ollama container (CPU) — reddedildi, yavaş.

## D-003 · Docker izolasyonu (2026-12-03)
Makinede başka projelere ait (durmuş) container ve volume'lar var. Compose proje adı `mevzuatai`, tüm kaynaklar `mevzuatai-` önekli; Postgres host portu `5433` (5432 Postgres.app'te). Diğer Docker kaynaklarına dokunulmaz.

## D-004 · Varsayılan LLM: qwen2.5:7b (2026-12-03)
18 GB birleşik bellek; bge-m3 (~2.3 GB) + reranker (~2.3 GB) ile birlikte 7B Q4 model (~4.7 GB) sığar. Qwen2.5 Türkçe'de llama3.2:3b'den belirgin şekilde iyi. 14B model bellek baskısı yaratır. `config/models.yaml` ile değiştirilebilir.
