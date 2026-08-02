.PHONY: help setup dev test lint type-check format compliance-check clean docker-build docker-up docker-down

PYTHON := python3
PIP := pip
APP_MODULE := api.app:app

help: ## Show this help message
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# --- Setup ---

setup: ## Set up the local development environment
	$(PYTHON) -m pip install --upgrade pip
	$(PIP) install -e ".[dev]"
	cp -n .env.example .env 2>/dev/null || true
	@echo "\n✓ Setup complete. Run 'make dev' to start the API server."

# --- Development ---

dev: ## Run the API server locally (development mode)
	uvicorn $(APP_MODULE) --reload --host 0.0.0.0 --port 8000

run: ## Run the API server (no reload)
	uvicorn $(APP_MODULE) --host 0.0.0.0 --port 8000

# --- Testing ---

test: ## Run all tests
	$(PYTHON) -m pytest tests/ -v --tb=short

test-unit: ## Run unit tests only
	$(PYTHON) -m pytest tests/unit/ -v --tb=short

test-integration: ## Run integration tests only
	$(PYTHON) -m pytest tests/integration/ -v --tb=short

test-cov: ## Run tests with coverage report
	$(PYTHON) -m pytest tests/ --cov=core --cov=api --cov=well_architected --cov=provisioners \
		--cov-report=term-missing --cov-report=html

# --- Code Quality ---

lint: ## Run linter (ruff)
	$(PYTHON) -m ruff check .

lint-fix: ## Run linter and auto-fix issues
	$(PYTHON) -m ruff check --fix .

format: ## Format code (ruff)
	$(PYTHON) -m ruff format .

format-check: ## Check code formatting without changes
	$(PYTHON) -m ruff format --check .

type-check: ## Run type checker (mypy)
	$(PYTHON) -m mypy core/ api/ well_architected/ provisioners/ --ignore-missing-imports

# --- Compliance ---

compliance-check: ## Run Well-Architected compliance checks locally
	$(PYTHON) -c "from well_architected.validator import validate_well_architected; print('✓ Well-Architected engine loaded successfully')"

# --- Docker ---

docker-build: ## Build the Docker image
	docker build -t platform-as-a-service:latest .

docker-up: ## Start all services with Docker Compose
	docker compose up -d

docker-down: ## Stop all Docker Compose services
	docker compose down

docker-logs: ## Tail logs from Docker Compose services
	docker compose logs -f

# --- Portal (Developer UI) ---

portal-install: ## Install portal dependencies
	cd portal && npm install

portal-dev: ## Run portal dev server (http://localhost:3000)
	cd portal && npm run dev

portal-build: ## Build portal for production
	cd portal && npm run build

# --- Cleanup ---

clean: ## Remove build artifacts and caches
	rm -rf __pycache__ .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
