# Tools

| Tool | What it does |
|---|---|
| `ai_testgen/` | Acceptance criteria + OpenAPI spec -> test-case table (markdown + CSV) and pytest skeleton drafts, using an LLM on Groq |
| `bug_hunt_report.py` | Reads a junit file from a `BUG_MODE=true` run and reports which seeded bugs were caught (`catches` markers); exit 1 unless all ten were |
| `bug_isolation.py` | Restarts the services with one seeded bug at a time and runs only the tests that target it, proving each is caught on its own |
| `export_openapi.py` | Saves each running service's OpenAPI spec to `docs/openapi/` |
| `capture_screenshots.py` | Captures the README screenshots (portal via the page objects; Allure, Newman and JMeter reports) into `docs/screenshots/` |
| `make_help.py` | Prints the Makefile targets for `make help` without grep or awk, so it works in PowerShell and cmd |

## ai_testgen

```bash
cp .env.example .env               # then set GROQ_API_KEY (free key: https://console.groq.com/keys)
make up && python tools/export_openapi.py
python -m tools.ai_testgen docs/acceptance/booking_modification.md \
    --spec docs/openapi/booking-service.json --path-filter /bookings
# -> tools/ai_testgen/drafts/booking-modification/{test_cases.md, test_cases.csv,
#    test_booking_modification_draft.py, generation.json}
python -m tools.ai_testgen --list-models      # models your key can use
```

- **Provider**: Groq's OpenAI-compatible endpoint (`https://api.groq.com/openai/v1`), plain HTTP
  through `httpx`. `GROQ_API_KEY` comes from the environment or `.env`; `GROQ_MODEL` overrides
  the default `openai/gpt-oss-120b`. Llama chat models were not offered on the free plan when
  this was built; on plans that have them, set e.g. `GROQ_MODEL=llama-3.3-70b-versatile`.
- **Rate limits**: 429 and 5xx are retried up to 5 times, honouring `Retry-After`, otherwise
  exponential back-off capped at 30 s. 401 and 404 (unknown model) fail fast with a message
  saying what to change. A missing key stops before any network call, with setup steps.
- **Output is validated, not trusted**: the model must return JSON matching a strict schema
  (ids `TC-nn`, priority P1-P3, a fixed set of types, 1-10 steps). An invalid answer gets one
  repair round-trip with the validation error, then the tool stops. Markdown, CSV and pytest
  files are rendered by plain code from the validated data, so the model never writes files.
- **Drafts stay drafts**: `drafts/` is git-ignored and outside `testpaths`. Each skeleton is
  `pytest.skip`ped with the case's steps and expected result in its docstring; a person adopts a
  case by moving it into `tests/` and writing the real steps.
- **Committed sample**: [`ai_testgen/samples/booking-modification/`](ai_testgen/samples/booking-modification/)
  is one real run against the travel-date-change acceptance criteria, with the model and
  token counts in `generation.json`. The review notes in its README record what the model got
  right and wrong.
- Tests: `tests/unit/test_ai_testgen.py` (Groq replaced by `httpx.MockTransport`).
