#!/bin/bash
# Ulusal mevzuat: cevabı model yazsın mı, kural aynen mi gösterilsin? (D-028) İndirme ve indeksleme yapmaz.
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

echo "=== [$(date '+%H:%M:%S')] 1/2 Bugünkü yöntem"
$UYANIK uv run mevzuatai smoke-answer --answerable $DS/ulusal_60.jsonl \
  --unanswerable $DS/ulusal_cevapsiz_54.jsonl --name ulusal_model || hata "bugünkü yöntem"
echo "=== [$(date '+%H:%M:%S')] 2/2 Kuralı aynen gösteren yöntem"
$UYANIK uv run mevzuatai smoke-answer --answerable $DS/ulusal_60.jsonl \
  --unanswerable $DS/ulusal_cevapsiz_54.jsonl --quote-all --name ulusal_alinti || hata "alıntı"
echo; echo ">>> ULUSAL TEST BİTTİ: $(date)"
