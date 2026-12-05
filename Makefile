.PHONY: help build run test bench clean lint docker-build docker-run docker-test pr-curve

IMAGE_NAME=yubi-voice-audit
IMAGE_TAG=latest

help:
	@echo "Targets:"
	@echo "  build          - Install deps locally (poetry)"
	@echo "  run            - Run end-to-end demo on sample data"
	@echo "  test           - Run full test suite"
	@echo "  bench          - Run latency + throughput benchmarks"
	@echo "  pr-curve       - Run PR-curve threshold analysis"
	@echo "  docker-build   - Build production container"
	@echo "  docker-run     - Build + run demo inside container (ONE COMMAND)"
	@echo "  docker-test    - Run full test suite inside container"
	@echo "  lint           - Run ruff + mypy"
	@echo "  clean          - Remove caches"

build:
	poetry install

run:
	poetry run python -m src.api.cli run-demo

test:
	poetry run pytest tests/ -v

test-invariants:
	poetry run pytest tests/invariants/ -v -m invariant

test-adversarial:
	poetry run pytest tests/adversarial/ -v -m adversarial

bench:
	poetry run python benchmarks/latency_bench.py
	poetry run python benchmarks/throughput_bench.py

pr-curve:
	poetry run python benchmarks/pr_curve_analysis.py

lint:
	poetry run ruff check src tests
	poetry run mypy src --ignore-missing-imports

docker-build:
	docker build -t $(IMAGE_NAME):$(IMAGE_TAG) .

docker-run: docker-build
	docker run --rm $(IMAGE_NAME):$(IMAGE_TAG)

docker-test: docker-build
	docker run --rm $(IMAGE_NAME):$(IMAGE_TAG) pytest tests/ -v

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	rm -rf .mypy_cache .ruff_cache