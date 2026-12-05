# Roadmap

Each phase ends with: run it, all tests green, one or more conventional commits.

| # | Phase | Deliverables | Status |
|---|---|---|---|
| 0 | Foundation | Project spec, roadmap, repo layout, lint config, `.env.example`, `.gitignore` | done |
| 1 | System under test | booking / wallet / supplier services, MySQL schema + seed, docker-compose, Makefile, BUG_MODE with 10 seeded bugs | done |
| 2 | Frontend | React agent portal: login, search, results (filter/sort), booking form, fare-change dialog, history + cancel + refund preview, wallet | done |
| 3 | Test framework foundation | `tests/core` (clients, config, MySQL helper, logger), `tests/data` (Faker factories, mock JSON), fixtures, markers, smoke suite < 30s, xdist | done |
| 4 | API + DB tests | positive/negative tests for every endpoint, parametrized validation, MySQL row verification | done |
| 5 | Edge cases + contracts | fare change, sold out, supplier timeout/500/malformed JSON, idempotency, refund boundaries, last-seat race, IDOR, timezones, pagination; JSON-schema contracts for all services | done |
| 6 | Unit tests | booking logic with supplier and wallet clients mocked (pytest-mock) | done |
| 7 | TDD feature | acceptance criteria → red → green → refactor for "modify travel date with fare difference" | done |
| 8 | Selenium UI | Page Object Model, explicit waits, headless, failure screenshots, API-seeded data, E2E + negative cases | done |
| 9 | Postman / Newman | folders, local + ci environments, pre-request + test scripts, chained variables, CSV data-driven run, htmlextra report | done |
| 10 | JMeter | load, spike, short soak, slow-supplier run, HTML dashboard, `PERFORMANCE_REPORT.md` | done |
| 11 | CI/CD | GitHub Actions: push gate, regression (main + nightly), manual performance, manual bug hunt; Allure, Newman and JMeter artifacts | done |
| 12 | AI-first tool | `tools/ai_testgen`: acceptance criteria + OpenAPI → test-case table + pytest drafts via Groq | done |
| 13 | Documentation + review | README, TEST_PLAN, BUG_DETECTION_MATRIX, bug reports, interview prep, full review, status report | done |
