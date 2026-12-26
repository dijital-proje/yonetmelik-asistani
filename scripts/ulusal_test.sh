#!/bin/bash
# Ulusal mevzuat: model cevabı yazmaz, soruyu cevaplayan kuralı seçer. (D-028) İndirme ve indeksleme yapmaz.
# Gerekli: Docker, Ollama (qwen2.5:7b). Kullanım (repo kökünden): bash scripts/ulusal_test.sh
set -uo pipefail
for p in /opt/homebrew/bin /usr/local/bin; do [ -d "$p" ] && PATH="$p:$PATH"; done
cd "$(dirname "$0")/.." || exit 1
LOG="$PWD/ulusal_test.log"
exec > >(tee "$LOG") 2>&1
export PYTHONUTF8=1 PYTHONWARNINGS=ignore HF_HUB_DISABLE_PROGRESS_BARS=1
trap 'echo ">>> DURDURULDU"; exit 130' INT
hata() { echo "!!! BAŞARISIZ: $1 (log: $LOG)"; exit 1; }
UYANIK=""; command -v caffeinate >/dev/null && UYANIK="caffeinate -i"
DS=eval/datasets

docker compose up -d postgres qdrant || hata "Docker Desktop açık mı?"
for _ in $(seq 1 30); do curl -s -m 2 http://localhost:6333/ >/dev/null && break; sleep 2; done
curl -s -m 5 http://localhost:11434/api/tags | grep -q 'qwen2.5:7b' || hata "Ollama kapalı ya da qwen2.5:7b yok"

echo "=== [$(date '+%H:%M:%S')] 1/2 Hiç denenmemiş sorular (40 + 10)"
$UYANIK uv run mevzuatai smoke-answer --answerable $DS/ulusal_ayrilmis_40.jsonl \
  --unanswerable $DS/ulusal_ayrilmis_cevapsiz_10.jsonl --quote-all --name ulusal_secim_ayrilmis || hata "yeni sorular"
echo "=== [$(date '+%H:%M:%S')] 2/2 Önceki sorular (60 + 54)"
$UYANIK uv run mevzuatai smoke-answer --answerable $DS/ulusal_60.jsonl \
  --unanswerable $DS/ulusal_cevapsiz_54.jsonl --quote-all --name ulusal_secim || hata "önceki sorular"
echo; echo ">>> ULUSAL TEST BİTTİ: $(date)"
