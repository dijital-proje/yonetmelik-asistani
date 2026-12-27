#!/bin/bash
# Son kontrol: yeni ulusal mevzuat soruları ve bütün Fırat soruları (D-028). İndirme ve indeksleme yapmaz.
# Gerekli: Docker, Ollama (qwen2.5:7b). Kullanım (repo kökünden): bash scripts/son_test.sh
set -uo pipefail
for p in /opt/homebrew/bin /usr/local/bin; do [ -d "$p" ] && PATH="$p:$PATH"; done
cd "$(dirname "$0")/.." || exit 1
LOG="$PWD/son_test.log"
exec > >(tee "$LOG") 2>&1
export PYTHONUTF8=1 PYTHONWARNINGS=ignore HF_HUB_DISABLE_PROGRESS_BARS=1
trap 'echo ">>> DURDURULDU"; exit 130' INT
hata() { echo "!!! BAŞARISIZ: $1 (log: $LOG)"; exit 1; }
UYANIK=""; command -v caffeinate >/dev/null && UYANIK="caffeinate -i"
DS=eval/datasets

docker compose up -d postgres qdrant || hata "Docker Desktop açık mı?"
for _ in $(seq 1 30); do curl -s -m 2 http://localhost:6333/ >/dev/null && break; sleep 2; done
curl -s -m 5 http://localhost:11434/api/tags | grep -q 'qwen2.5:7b' || hata "Ollama kapalı ya da qwen2.5:7b yok"

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
cat $DS/firat_20.jsonl $DS/firat_ayrilmis_20.jsonl $DS/firat_ayrilmis2_20.jsonl > "$TMP/c.jsonl"
cat $DS/firat_cevapsiz_5.jsonl $DS/firat_ayrilmis_cevapsiz_8.jsonl $DS/firat_ayrilmis2_cevapsiz_8.jsonl > "$TMP/n.jsonl"

echo "=== [$(date '+%H:%M:%S')] 1/2 Hiç denenmemiş kanun ve YÖK soruları (40 + 10)"
$UYANIK uv run mevzuatai smoke-answer --answerable $DS/ulusal_ayrilmis2_40.jsonl \
  --unanswerable $DS/ulusal_ayrilmis2_cevapsiz_10.jsonl --name son_ulusal || hata "ulusal sorular"
echo "=== [$(date '+%H:%M:%S')] 2/2 Fırat soruları bozuldu mu? (60 + 21)"
$UYANIK uv run mevzuatai smoke-answer --answerable "$TMP/c.jsonl" \
  --unanswerable "$TMP/n.jsonl" --name son_firat || hata "Fırat soruları"
echo; echo ">>> SON TEST BİTTİ: $(date)"
