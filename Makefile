# TripTest task runner. On Windows run from Git Bash with GNU make
# (`winget install ezwinports.make`) or copy the command under each target.

PY      ?= python
PYTEST  ?= $(PY) -m pytest
COMPOSE ?= docker compose
REPORTS ?= reports
XDIST   ?= -n auto
ALLURE  ?= --alluredir=$(REPORTS)/allure-results

.PHONY: help up up-bugs down clean seed logs ps install lint format \
        test-unit test-smoke test-api test-db test-edge test-contract test-ui \
        test-regression test-all test-bughunt bug-report newman \
        perf-load perf-spike perf-soak perf-slow allure ai-testgen openapi

help:  ## list targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "%-16s %s\n", $$1, $$2}'

# ---------------------------------------------------------------- environment
up:  ## build and start the stack (clean build)
	BUG_MODE=false $(COMPOSE) up -d --build --wait

up-bugs:  ## start the stack with all seeded bugs switched on
	BUG_MODE=true $(COMPOSE) up -d --build --wait

down:  ## stop the stack
	$(COMPOSE) down

clean:  ## stop the stack and delete the MySQL volume
	$(COMPOSE) down -v

seed:  ## reset agents, wallets and inventory to seed data
	$(COMPOSE) exec -T booking-service python -m booking_service.seed
	$(COMPOSE) exec -T wallet-service python -m wallet_service.seed
	$(COMPOSE) exec -T supplier-service python -m supplier_service.seed

logs:  ## follow service logs
	$(COMPOSE) logs -f --tail=100

ps:
	$(COMPOSE) ps

install:  ## install test-framework dependencies
	$(PY) -m pip install -r requirements-dev.txt

lint:  ## ruff lint + format check
	$(PY) -m ruff check . && $(PY) -m ruff format --check .

format:
	$(PY) -m ruff check . --fix && $(PY) -m ruff format .

# ---------------------------------------------------------------- test suites
test-unit:  ## unit tests (no services needed)
	$(PYTEST) -m unit $(ALLURE)

test-smoke:  ## critical path, < 30s
	$(PYTEST) -m smoke $(XDIST) $(ALLURE)

test-api:
	$(PYTEST) -m "api and not edge" $(XDIST) $(ALLURE)

test-db:
	$(PYTEST) -m db $(XDIST) $(ALLURE)

test-edge:
	$(PYTEST) -m edge $(XDIST) $(ALLURE)

test-contract:
	$(PYTEST) -m contract $(XDIST) $(ALLURE)

test-ui:  ## Selenium; HEADLESS=false to watch
	$(PYTEST) -m ui --reruns 1 --reruns-delay 1 $(ALLURE)

test-regression:  ## everything except UI
	$(PYTEST) -m "not ui" $(XDIST) $(ALLURE) --junitxml=$(REPORTS)/junit.xml

test-all: test-regression test-ui newman  ## full regression incl. UI and Newman

test-bughunt:  ## run against BUG_MODE=true; expected to FAIL; writes bug_hunt report
	-$(PYTEST) -m "not ui" $(XDIST) $(ALLURE) --junitxml=$(REPORTS)/bughunt-junit.xml
	$(PY) tools/bug_hunt_report.py $(REPORTS)/bughunt-junit.xml

newman:  ## Postman collection via Newman (+ htmlextra report)
	cd postman && npm ci --silent && npm run test:local

# ---------------------------------------------------------------- performance
perf-load:
	$(PY) performance/run_jmeter.py load

perf-spike:
	$(PY) performance/run_jmeter.py spike

perf-soak:
	$(PY) performance/run_jmeter.py soak

perf-slow:
	$(PY) performance/run_jmeter.py slow_supplier

perf-smoke:  ## 20-second JMeter run: proves the plan works
	$(PY) performance/run_jmeter.py smoke

# ---------------------------------------------------------------- reports & tools
allure:  ## open the Allure report (needs allure CLI)
	allure serve $(REPORTS)/allure-results

openapi:  ## export OpenAPI specs of the running services to docs/openapi
	$(PY) tools/export_openapi.py

ai-testgen:  ## AC + OpenAPI -> test cases via Groq (needs GROQ_API_KEY)
	$(PY) -m tools.ai_testgen docs/acceptance/booking_modification.md --spec docs/openapi/booking-service.json
