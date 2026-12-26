#!/bin/bash
# Fırat Üniversitesi yönetmeliğini ekler ve ölçer (D-025): indir -> ayrıştır -> indeksle -> yeni sorular -> eski sorular.
# Yalnızca üniversite belgesini indirir; diğer 35 belge yeniden indirilmez. Yeniden çalıştırmak güvenlidir.
# Gerekli: Docker, Ollama (qwen2.5:7b). Çalışırken `make api` kapalı olsun (bellek).
# Kullanım (repo kökünden): bash scripts/firat_ekle.sh
set -uo pipefail
for p in /opt/homebrew/bin /usr/local/bin; do [ -d "$p" ] && PATH="$p:$PATH"; done
cd "$(dirname "$0")/.." || exit 1
LOG="$PWD/firat_ekle.log"
exec > >(tee "$LOG") 2>&1
export PYTHONUTF8=1 PYTHONWARNINGS=ignore HF_HUB_DISABLE_PROGRESS_BARS=1
trap 'echo ">>> DURDURULDU. Aynı komutla yeniden başlatabilirsin."; exit 130' INT
adim() { echo; echo "=== [$(date '+%H:%M:%S')] $1"; }
hata() { echo "!!! BAŞARISIZ: $1 (log: $LOG)"; exit 1; }
UYANIK=""; command -v caffeinate >/dev/null && UYANIK="caffeinate -i"

adim "1/5 Hazırlık"
git log --oneline -1
uv sync -q --extra ml || hata "uv sync"
docker compose up -d postgres qdrant || hata "Docker Desktop açık mı?"
hazir=0
for _ in $(seq 1 30); do
  if curl -s -m 2 http://localhost:6333/ >/dev/null && docker exec mevzuatai-postgres pg_isready -U mevzuatai >/dev/null 2>&1; then hazir=1; break; fi
  sleep 2
done
[ "$hazir" = 1 ] || hata "qdrant/postgres hazır olmadı"
curl -s -m 5 http://localhost:11434/api/tags | grep -q 'qwen2.5:7b' || hata "Ollama kapalı ya da qwen2.5:7b yok"

adim "2/5 Yönetmeliği indir (Resmî Gazete)"
uv run mevzuatai ingest --local || hata "indirme"

adim "3/5 Ayrıştır, atıf grafı, indeksle"
make index || hata "indeksleme"
uv run python - <<'PY' || hata "yönetmelik beklenen gibi ayrıştırılmadı"
import sys
from mevzuatai.core.config import get_settings
from mevzuatai.parse.pipeline import load_parsed

docs = load_parsed(get_settings())
firat = [d for d in docs if d.document.institution == "Fırat Üniversitesi"]
if len(firat) != 1:
    sys.exit(f"Fırat belgesi sayısı: {len(firat)}")
d = firat[0]
nums = [a.number for a in d.articles]
md = {a.number: " ".join(a.text.split()) for a in d.articles}
checks = {
    "49 madde": nums == [str(i) for i in range(1, 50)],
    "md. 25 vize oranı": "40" in md.get("25", "") and "60" in md.get("25", ""),
    "md. 22 devam": "70" in md.get("22", "") and "80" in md.get("22", ""),
    "md. 38 mezuniyet": "2,00" in md.get("38", ""),
    "katman 3": d.document.layer == 3,
    "düzey": d.document.student_levels == ["onlisans", "lisans"],
    "RG tarihi": str(d.document.rg_date) == "2024-07-08",
    "36 belge": len(docs) == 36,
}
for k, ok in checks.items():
    print("✔" if ok else "✘", k)
if not all(checks.values()):
    print("maddeler:", nums)
    sys.exit(1)
PY
echo ">>> FIRAT EKLENDİ. Kalan adımlar yalnızca ölçüm."

adim "4/5 Fırat soruları: düzeltmelerde kullanılan 20 + 5, sonra hiç görülmemiş 20 + 8"
$UYANIK uv run mevzuatai smoke-answer --answerable eval/datasets/firat_20.jsonl \
  --unanswerable eval/datasets/firat_cevapsiz_5.jsonl --name firat_gelistirme || hata "Fırat soruları"
$UYANIK uv run mevzuatai smoke-answer --answerable eval/datasets/firat_ayrilmis_20.jsonl \
  --unanswerable eval/datasets/firat_ayrilmis_cevapsiz_8.jsonl --name firat_ayrilmis || hata "ayrılmış Fırat soruları"
echo ">>> FIRAT SORULARI BİTTİ. Son adım eski soruları denetler (~25 dk)."

adim "5/5 Eski sorular bozuldu mu? (352 soru)"
$UYANIK uv run mevzuatai eval ret || hata "eski sorular"
cat "$(ls -td eval/results/*_ret_esigi_universiteli | head -1)/metrics.md"

echo; echo ">>> FIRAT TESTİ BİTTİ: $(date)"
