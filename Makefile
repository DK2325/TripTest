# TripTest task runner. Works with GNU make from bash (Linux, macOS, Git Bash) and from
# PowerShell or cmd on Windows, where make runs recipes through cmd.exe. To stay portable:
#   - environment for a recipe is set with target-specific `export`, never `VAR=x command`;
#   - recipes use only commands that exist in both shells (python, docker, npm, cd, &&);
#   - options go on the command line, which make exports to recipes in every shell:
#       make up-bugs BUGS=BUG-03      make test-ui HEADLESS=false      make test-api XDIST=
# Activate the virtualenv first so `python` is the project's interpreter (see README).

PY      ?= python
PYTEST  ?= $(PY) -m pytest
COMPOSE ?= docker compose
REPORTS ?= reports
XDIST   ?= -n auto
ALLURE  ?= --alluredir=$(REPORTS)/allure-results

.PHONY: help up up-bugs down clean seed logs ps install lint format \
        test-unit test-smoke test-api test-db test-edge test-contract test-ui \
        test-regression test-all test-bughunt newman \
        perf-load perf-spike perf-soak perf-slow perf-smoke allure ai-testgen openapi

help:  ## list targets
	@$(PY) tools/make_help.py $(MAKEFILE_LIST)

# ---------------------------------------------------------------- environment
up: export BUG_MODE = false
up:  ## build and start the stack (clean build)
	$(COMPOSE) up -d --build --wait

up-bugs: export BUG_MODE = true
up-bugs:  ## start the stack with seeded bugs on (all, or BUGS=BUG-03,BUG-07)
	$(COMPOSE) up -d --build --wait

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

ps:  ## show container status
	$(COMPOSE) ps

install:  ## install test-framework dependencies
	$(PY) -m pip install -r requirements-dev.txt

lint:  ## ruff lint + format check
	$(PY) -m ruff check . && $(PY) -m ruff format --check .

format:  ## fix lint and format
	$(PY) -m ruff check . --fix && $(PY) -m ruff format .

# ---------------------------------------------------------------- test suites
test-unit:  ## unit tests (no services needed)
	$(PYTEST) -m unit $(ALLURE)

test-smoke:  ## critical path, < 30s
	$(PYTEST) -m smoke $(XDIST) $(ALLURE)

test-api:  ## API tests (excluding edge cases)
	$(PYTEST) -m "api and not edge" $(XDIST) $(ALLURE)

test-db:  ## MySQL row verification
	$(PYTEST) -m db $(XDIST) $(ALLURE)

test-edge:  ## failure injection, boundaries, races, IDOR, time zones
	$(PYTEST) -m edge $(XDIST) $(ALLURE)

test-contract:  ## JSON-schema contracts
	$(PYTEST) -m contract $(XDIST) $(ALLURE)

test-ui:  ## Selenium (make test-ui HEADLESS=false to watch)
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
perf-load:  ## JMeter: 20 agents for 2 minutes
	$(PY) performance/run_jmeter.py load

perf-spike:  ## JMeter: 5 agents, +60 for 30 s
	$(PY) performance/run_jmeter.py spike

perf-soak:  ## JMeter: 10 agents for 10 minutes
	$(PY) performance/run_jmeter.py soak

perf-slow:  ## JMeter: supplier 1 s slower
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
