#!/bin/bash
# Fırat Üniversitesi soruları (D-025, D-026). İndirme ve indeksleme yapmaz; önce firat_ekle.sh çalışmış olmalı.
# Gerekli: Docker, Ollama (qwen2.5:7b). Kullanım (repo kökünden): bash scripts/firat_test.sh
# Kısa ölçüm (D-034: yönerge soruları ve onlardan etkilenen eski sorular, 33 soru): bash scripts/firat_test.sh kisa
# Son ölçüm (D-035: bütün Fırat soruları, 126 + 27): bash scripts/firat_test.sh son
set -uo pipefail
for p in /opt/homebrew/bin /usr/local/bin; do [ -d "$p" ] && PATH="$p:$PATH"; done
cd "$(dirname "$0")/.." || exit 1
LOG="$PWD/firat_test.log"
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
cat $DS/firat_yonerge_14.jsonl $DS/firat_senato_10.jsonl > "$TMP/y.jsonl"

if [ "${1:-}" = son ]; then
  cat $DS/firat_yonerge_14.jsonl $DS/firat_yonerge_ayrilmis_12.jsonl $DS/firat_senato_10.jsonl \
    $DS/firat_ayrilmis3_30.jsonl "$TMP/c.jsonl" > "$TMP/s.jsonl"
  cat $DS/firat_ayrilmis3_cevapsiz_6.jsonl "$TMP/n.jsonl" > "$TMP/sn.jsonl"
  echo "=== [$(date '+%H:%M:%S')] Son ölçüm: $(cat "$TMP/s.jsonl" "$TMP/sn.jsonl" | wc -l | tr -d ' ') soru"
  $UYANIK uv run mevzuatai smoke-answer --answerable "$TMP/s.jsonl" \
    --unanswerable "$TMP/sn.jsonl" --name firat_son || hata "son ölçüm"
  echo; echo ">>> FIRAT SORULARI BİTTİ: $(date)"
  exit 0
fi
if [ "${1:-}" = kisa ]; then
  { cat $DS/firat_yonerge_14.jsonl $DS/firat_yonerge_ayrilmis_12.jsonl
    grep -E '"id": "firat-(09|a12|a16|a20)"' "$TMP/c.jsonl"; } > "$TMP/k.jsonl"
  grep -E '"id": "firat-(ana-6|bna-1|bna-2)"' "$TMP/n.jsonl" > "$TMP/kn.jsonl"
  echo "=== [$(date '+%H:%M:%S')] Kısa ölçüm: $(cat "$TMP/k.jsonl" "$TMP/kn.jsonl" | wc -l | tr -d ' ') soru"
  $UYANIK uv run mevzuatai smoke-answer --answerable "$TMP/k.jsonl" \
    --unanswerable "$TMP/kn.jsonl" --name firat_konu || hata "kısa ölçüm"
  echo; echo ">>> FIRAT SORULARI BİTTİ: $(date)"
  exit 0
fi
echo "=== [$(date '+%H:%M:%S')] 1/2 Yeni belgeler (14) ve Senato Esasları (10)"
$UYANIK uv run mevzuatai smoke-answer --answerable "$TMP/y.jsonl" \
  --unanswerable $DS/firat_cevapsiz_5.jsonl --name firat_yonerge || hata "yeni belge soruları"
echo "=== [$(date '+%H:%M:%S')] 2/2 81 Fırat sorusu (60 cevaplanabilir + 21 cevapsız)"
$UYANIK uv run mevzuatai smoke-answer --answerable "$TMP/c.jsonl" \
  --unanswerable "$TMP/n.jsonl" --name firat_yonerge_sonrasi || hata "Fırat soruları"
echo; echo ">>> FIRAT SORULARI BİTTİ: $(date)"
