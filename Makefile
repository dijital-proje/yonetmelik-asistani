.PHONY: help up down logs test lint typecheck ingest parse graph index eval eval-regression api web dataset

UV ?= uv
EXP ?= ablation

help:
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  %-16s %s\n", $$1, $$2}'

up: ## Docker servislerini başlat (postgres, qdrant, api, web)
	@test -f .env || cp .env.example .env
	docker compose up -d --build
	@echo "API: http://localhost:8000/api/health  Web: http://localhost:5173"

down: ## Bu projenin servislerini durdur (diğer container'lara dokunmaz)
	docker compose down

logs:
	docker compose logs -f --tail=100

lint: ## ruff
	$(UV) run ruff check src tests

typecheck: ## mypy
	$(UV) run mypy

test: lint typecheck ## ruff + mypy + pytest (ağ/ML/entegrasyon testleri hariç)
	$(UV) run pytest -m "not network and not ml and not integration"

test-all: ## Tüm testler (ağ, ML modelleri ve docker servisleri gerekir)
	$(UV) run pytest

ingest: ## M1: kaynakları keşfet ve indir
	$(UV) run mevzuatai ingest

parse: ## M2: indirilen belgeleri ayrıştır
	$(UV) run mevzuatai parse

graph: ## M3: atıf grafını çıkar
	$(UV) run mevzuatai graph

index: parse graph ## M4: bölütle ve indeksle
	$(UV) run mevzuatai index

eval: ## M10: deney çalıştır (make eval EXP=ar1)
	$(UV) run mevzuatai eval $(EXP)

eval-regression: ## M8: belge/sürüm değişince regresyon değerlendirmesi
	$(UV) run mevzuatai eval-regression

api: ## API'yi host'ta çalıştır (MPS GPU için önerilir)
	$(UV) run uvicorn mevzuatai.api.main:app --reload --port 8000

web: ## Web geliştirme sunucusu
	cd web && npm run dev
