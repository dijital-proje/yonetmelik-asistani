#!/bin/bash
# Fırat sorularının kural puanlarını kaydeder (D-035). Cevap vermez, ayar için veri toplar. Kesilirse aynı komutla sürer.
# Gerekli: Docker, Ollama (qwen2.5:7b); önce firat_ekle.sh çalışmış olmalı. Kullanım: bash scripts/firat_kayit.sh
set -uo pipefail
for p in /opt/homebrew/bin /usr/local/bin; do [ -d "$p" ] && PATH="$p:$PATH"; done
cd "$(dirname "$0")/.." || exit 1
LOG="$PWD/firat_kayit.log"
exec > >(tee "$LOG") 2>&1
export PYTHONUTF8=1 PYTHONWARNINGS=ignore HF_HUB_DISABLE_PROGRESS_BARS=1 TQDM_DISABLE=1
trap 'echo ">>> DURDURULDU. Aynı komut kaldığı yerden sürer."; exit 130' INT
hata() { echo "!!! BAŞARISIZ: $1 (log: $LOG)"; exit 1; }
UYANIK=""; command -v caffeinate >/dev/null && UYANIK="caffeinate -i"
docker compose up -d postgres qdrant || hata "Docker Desktop açık mı?"
for _ in $(seq 1 30); do curl -s -m 2 http://localhost:6333/ >/dev/null && break; sleep 2; done
curl -s -m 5 http://localhost:11434/api/tags | grep -q 'qwen2.5:7b' || hata "Ollama kapalı ya da qwen2.5:7b yok"
OUT=eval/results/firat_kural_kaydi; mkdir -p "$OUT"
$UYANIK uv run python scripts/kural_kaydi.py "$OUT/kayit.jsonl" || hata "kayıt"
echo; echo ">>> KAYIT BİTTİ: $(date)"
