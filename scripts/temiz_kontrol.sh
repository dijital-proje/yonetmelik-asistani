#!/bin/bash
# M11: temiz klonda uçtan uca kontrol (kurulum -> belge indirme -> indeks -> değerlendirme -> Docker api imajı).
# Mevcut veriye dokunmaz: geçici klasör, ayrı portlar ve kendi geçici container'larını kullanır, bitince siler.
# Gerekli: Docker, uv, Node, Tesseract (tur); internet. Ollama gerekmez.
# Kullanım (repo kökünden): bash scripts/temiz_kontrol.sh
set -uo pipefail
for p in /opt/homebrew/bin /usr/local/bin; do [ -d "$p" ] && PATH="$p:$PATH"; done
REPO="$(cd "$(dirname "$0")/.." && pwd)"
LOG="$REPO/temiz_kontrol.log"
TMP="$(mktemp -d)"
PG=mevzuatai-kontrol-postgres; QD=mevzuatai-kontrol-qdrant; API=mevzuatai-kontrol-api
exec > >(tee "$LOG") 2>&1

temizle() {
  docker rm -f "$PG" "$QD" "$API" >/dev/null 2>&1
  rm -rf "$TMP"
}
trap temizle EXIT
trap 'echo ">>> DURDURULDU"; exit 130' INT
adim() { echo; echo "=== [$(date '+%H:%M:%S')] $1"; }
hata() { echo "!!! BAŞARISIZ: $1 (log: $LOG)"; exit 1; }

adim "1/7 Temiz klon ($(git -C "$REPO" log --oneline -1))"
docker info >/dev/null 2>&1 || hata "Docker çalışmıyor"
docker rm -f "$PG" "$QD" "$API" >/dev/null 2>&1
git clone -q "$REPO" "$TMP/repo" || hata "git clone"
cd "$TMP/repo" || hata "klasör"
cp .env.example .env

adim "2/7 Bağımlılıklar, testler, web derlemesi"
uv sync -q --extra ml || hata "uv sync"
make test || hata "make test"
(cd web && npm ci --no-audit --no-fund && npm run build) || hata "web derlemesi"

adim "3/7 Geçici servisler (postgres 15433, qdrant 16333)"
docker run -d --name "$PG" -e POSTGRES_USER=mevzuatai -e POSTGRES_PASSWORD=mevzuatai \
  -e POSTGRES_DB=mevzuatai -p 15433:5432 postgres:16 >/dev/null || hata "postgres"
docker run -d --name "$QD" -p 16333:6333 qdrant/qdrant:v1.12.4 >/dev/null || hata "qdrant"
export MEVZUATAI_DATABASE_URL="postgresql+psycopg://mevzuatai:mevzuatai@localhost:15433/mevzuatai"
export MEVZUATAI_QDRANT_URL="http://localhost:16333"
hazir=0
for _ in $(seq 1 30); do
  if docker exec "$PG" pg_isready -U mevzuatai >/dev/null 2>&1 && curl -s -m 2 "$MEVZUATAI_QDRANT_URL/" >/dev/null; then hazir=1; break; fi
  sleep 2
done
[ "$hazir" = 1 ] || hata "servisler hazır olmadı"

adim "4/7 make ingest"
make ingest || hata "make ingest"

adim "5/7 make index (ayrıştırma + atıf grafı + indeks; en uzun adım)"
make index || hata "make index"

adim "6/7 Değerlendirme (duman testi + tarih deneyi)"
uv run mevzuatai smoke-retrieval || hata "duman testi"
make eval EXP=ar3 || hata "make eval"

adim "7/7 Docker api imajı"
docker build -q -f docker/api.Dockerfile -t mevzuatai-kontrol-api . >/dev/null || hata "api imajı derlenmedi"
docker run -d --name "$API" -p 18000:8000 mevzuatai-kontrol-api >/dev/null || hata "api container"
saglik=""
for _ in $(seq 1 30); do saglik="$(curl -s -m 2 http://localhost:18000/api/health)" && [ -n "$saglik" ] && break; sleep 2; done
echo "api sağlık: ${saglik:-cevap yok}"
docker rm -f "$API" >/dev/null 2>&1; docker rmi mevzuatai-kontrol-api >/dev/null 2>&1
[ -n "$saglik" ] || hata "api container cevap vermedi"

echo; echo ">>> TEMİZ KONTROL GEÇTİ: $(date)"
