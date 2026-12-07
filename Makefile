# talenthub — project Makefile. Run from the repo root: ~/Documents/talenthub
#
# IMPORTANT: the indented lines under each target MUST start with a real TAB
# character, not spaces. PyCharm uses tabs for Makefile recipes automatically;
# if you later see `missing separator` from make, it's a space where a tab is.

.PHONY: help redis migrate core edge run stop test test-core test-edge health demo

help:
	@echo "talenthub commands:"
	@echo "  make redis      start the Redis container (PONG check)"
	@echo "  make migrate    makemigrations + migrate on the core DB"
	@echo "  make core       run DRF core service on :8000"
	@echo "  make edge       run FastAPI edge service on :8001"
	@echo "  make run        run BOTH (edge in bg, core in fg; Ctrl-C stops both)"
	@echo "  make stop       stop both services"
	@echo "  make test       run both test suites (core + edge)"
	@echo "  make test-core  run only the DRF/Django tests"
	@echo "  make test-edge  run only the FastAPI tests"
	@echo "  make health     curl both live endpoints"
	@echo "  make demo       run the websocket live-push demo (cand1)"

# ---- infrastructure ----
redis:
	@docker start talenthub-redis 2>/dev/null || docker run -d --name talenthub-redis -p 6379:6379 redis:7-alpine
	@echo "redis ping ->" $$(docker exec talenthub-redis redis-cli ping)

migrate:
	@cd core_api && .venv/bin/python manage.py makemigrations
	@cd core_api && .venv/bin/python manage.py migrate

# ---- run services ----
core:
	@cd core_api && .venv/bin/python manage.py runserver 8000

edge:
	@cd edge_api && .venv/bin/uvicorn app.main:app --port 8001

# run both: FastAPI in the background, Django in the foreground.
# Ctrl-C stops the foreground Django and this recipe then kills edge.
run:
	@echo "==> edge_api (FastAPI :8001) in background"
	@( cd edge_api && exec .venv/bin/uvicorn app.main:app --port 8001 ) & \
	EDGE_PID=$$!; \
	echo "==> core_api (Django :8000) in foreground — Ctrl-C to stop both"; \
	( cd core_api && .venv/bin/python manage.py runserver 8000 ); \
	echo "==> stopping edge_api (pid $$EDGE_PID)"; kill $$EDGE_PID 2>/dev/null; wait $$EDGE_PID 2>/dev/null; true

stop:
	@pkill -f "manage.py runserver 8000" 2>/dev/null; echo "stopped core (if it was running)"
	@pkill -f "uvicorn app.main:app --port 8001" 2>/dev/null; echo "stopped edge (if it was running)"

# ---- tests ----
test-core:
	@cd core_api && .venv/bin/python -m pytest -q

test-edge:
	@cd edge_api && .venv/bin/python -m pytest tests/ -q

test: test-core test-edge

# ---- misc ----
health:
	@echo -n "core  :8000  -> "; curl -s -o /dev/null -w "HTTP %{http_code}\n" http://127.0.0.1:8000/api/jobs/jobs/
	@echo -n "edge  :8001  -> "; curl -s http://127.0.0.1:8001/health; echo

demo:
	@cd edge_api && .venv/bin/python ws_demo.py

test-core-accounts:
	@cd core_api && .venv/bin/python -m pytest accounts/ -q

test-core-jobs:
	@cd core_api && .venv/bin/python -m pytest jobs/ -q

test-core-applications:
	@cd core_api && .venv/bin/python -m pytest applications/ -q


.PHONY: ci e2e

ci:
	@echo "==> 1/3 ruff (both services)"
	@cd core_api && .venv/bin/python -m ruff check .
	@cd edge_api && .venv/bin/python -m ruff check .
	@echo "==> 2/3 test suites"
	@make test
	@echo "==> 3/3 end-to-end at the service seam"
	@make e2e

e2e:
	@echo "==> ensuring Redis is up"
	@make redis
	@echo "starting both services for the e2e run..."
	@( cd core_api && exec .venv/bin/python manage.py runserver 127.0.0.1:8000 ) & \
	( cd edge_api && exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001 ) & \
	sleep 10; \
	( cd edge_api && .venv/bin/python e2e_seam.py ); \
	RC=$$?; \
	pkill -f "manage.py runserver 127.0.0.1:8000" 2>/dev/null; \
	pkill -f "uvicorn app.main:app --host 127.0.0.1 --port 8001" 2>/dev/null; \
	exit $$RC