#!/bin/bash
# Fırat Üniversitesi belgelerini ve yılın harç kararını ekler (D-025, D-030, D-033): indir -> ayrıştır -> denetle -> indeksle.
# Ölçüm: bash scripts/firat_test.sh. Yalnızca üniversite belgelerini indirir; diğer 35 belge yeniden indirilmez. Yeniden çalıştırmak güvenlidir.
# Gerekli: Docker. Çalışırken `make api` kapalı olsun (bellek).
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

adim "1/4 Hazırlık"
git log --oneline -1
uv sync -q --extra ml || hata "uv sync"
docker compose up -d postgres qdrant || hata "Docker Desktop açık mı?"
hazir=0
for _ in $(seq 1 30); do
  if curl -s -m 2 http://localhost:6333/ >/dev/null && docker exec mevzuatai-postgres pg_isready -U mevzuatai >/dev/null 2>&1; then hazir=1; break; fi
  sleep 2
done
[ "$hazir" = 1 ] || hata "qdrant/postgres hazır olmadı"

adim "2/4 Belgeleri indir (Resmî Gazete, firat.edu.tr)"
uv run mevzuatai ingest --local || hata "indirme"
ls data/raw/www-firat-universitesi-onlisans-ve-lisans-egitim-ogret/*.pdf >/dev/null 2>&1 \
  || hata "Senato Esasları indirilemedi (adres değişmiş olabilir, bkz. config/sources.yaml)"

adim "3/4 Ayrıştır ve denetle"
ESKI="$(mktemp)"; trap 'rm -f "$ESKI"' EXIT
OZET='
import json, sys
from mevzuatai.core.config import get_settings
from mevzuatai.parse.pipeline import load_parsed
json.dump({d.document.id: [a.text for a in d.articles] for d in load_parsed(get_settings())}, open(sys.argv[1], "w"))
'
uv run python -c "$OZET" "$ESKI" || hata "eski belgeler okunamadı"
make parse || hata "ayrıştırma"
uv run python - "$ESKI" <<'PY' || hata "belgeler beklenen gibi ayrıştırılmadı; indeks değiştirilmedi"
import json
import sys
from mevzuatai.core.config import get_settings
from mevzuatai.parse.pipeline import load_parsed

docs = load_parsed(get_settings())
by_id = {d.document.id: d for d in docs}
d = by_id["www-firat-universitesi-on-lisans-ve-lisans-egitim-ogre"]
harc = next(x for i, x in by_id.items() if "2026-2027" in i)
e = by_id["www-firat-universitesi-onlisans-ve-lisans-egitim-ogret"]
es = {a.number: " ".join(a.text.split()) for a in e.articles}
eski = json.load(open(sys.argv[1]))
# Taranmış belgeler: OCR düzeltmesi (D-034) metinlerini değiştirir.
OCR = {i for i, x in by_id.items() if x.document.ocr_used}
# D-035: azami süre md. 10 ayrıldı, staj yönergesinden "5 / 13" sayfa numaraları çıktı.
OCR |= {i for i in by_id if "lisans-azami" in i or "isletmede-meslek" in i}
degisen = [i for i, t in eski.items() if i in by_id and i != e.document.id and i not in OCR and t != [a.text for a in by_id[i].articles]]
# Yönergelerdeki madde sayıları (belgelerden okundu); en az %80'i ayrıştırılmış olmalı.
BEKLENEN = {
    "firat-universitesi-cift-anadal": 17, "firat-universitesi-muafiyet": 13, "firat-universitesi-isletmede": 26,
    "firat-universitesi-hakli": 11, "firat-universitesi-onlisans-ve-lisans-azami": 14,
    "firat-universitesi-onlisans-ve-lisans-programlari": 27, "firat-universitesi-ogrencilerinin": 1, "2026-2027": 23,
}
az = []
for anahtar, n in BEKLENEN.items():
    bulunan = [x for i, x in by_id.items() if anahtar in i]
    k = len(bulunan[0].articles) if bulunan else 0
    print(f"  {anahtar}: {k} madde (beklenen {n})")
    if k < 0.8 * n:
        az.append(anahtar)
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
    "45 belge": len(docs) == 45,
    "harç kararı 21 madde": [a.number for a in harc.articles if a.number.isdigit()] == [str(i) for i in range(1, 22)],
    "harç kararı yüzde işareti": "% 40" in harc.articles[0].text and "% 25" in harc.articles[2].text,
    f"eksik ayrıştırılan yok {az}": not az,
    "Senato Esasları 22 madde": [a.number for a in e.articles] == [str(i) for i in range(1, 23)],
    "Senato md. 22 sınırlar": "YSAS" in es.get("22", "") and "50" in es.get("22", ""),
    "Senato md. 4 final oranı": "40" in es.get("4", "") and "60" in es.get("4", ""),
    "Senato katman ve düzey": e.document.layer == 3 and e.document.student_levels == ["onlisans", "lisans"],
    f"diğer belgeler değişmedi {degisen}": not degisen,
}
if "Sayfa" in " ".join(es.values()):
    print("! sayfa başlığı metne karışmış olabilir")
for k, ok in checks.items():
    print("✔" if ok else "✘", k)
if not all(checks.values()):
    print("maddeler:", nums, [a.number for a in e.articles])
    sys.exit(1)
PY

adim "4/4 İndeksle"
make graph || hata "atıf grafı"
uv run mevzuatai index || hata "indeksleme"
echo; echo ">>> BELGELER EKLENDİ: $(date). Ölçüm: bash scripts/firat_test.sh"
