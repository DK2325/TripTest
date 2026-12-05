# docs

| Document | What it answers |
|---|---|
| [TEST_PLAN.md](TEST_PLAN.md) | What is tested, why (ranked risks), at which layer, with which techniques, and when a release may ship |
| [DECISIONS.md](DECISIONS.md) | Design decisions D1-D30 with the alternatives and the reason for each choice |
| [SEEDED_BUGS.md](SEEDED_BUGS.md) | The ten bugs `BUG_MODE=true` switches on, where they live and why they are realistic |
| [BUG_DETECTION_MATRIX.md](BUG_DETECTION_MATRIX.md) | Which tests catch each bug, with all bugs on and with each bug alone |
| [BUG_REPORTS/](BUG_REPORTS/README.md) | Five bug reports written as they would be filed, with real evidence |
| [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md) | JMeter results: p90/p95, throughput, error rate, spike, soak, slow supplier, recommendations |
| [DEMO_SCRIPT.md](DEMO_SCRIPT.md) | A rehearsed three-minute screen-share walkthrough with a live seeded-bug catch, and fallbacks |
| [INTERVIEW_PREP.md](INTERVIEW_PREP.md) | 25 questions with answers pointing into this repository |
| [ROADMAP.md](ROADMAP.md) | How the project was built, phase by phase |
| [acceptance/](acceptance/) | Acceptance criteria written before code (travel-date change, the TDD feature) |
| [openapi/](openapi/) | OpenAPI specs exported from the services (`python tools/export_openapi.py`), input for `tools/ai_testgen` |
| [screenshots/](screenshots/) | README images: portal, Allure (clean and bug build), Newman, JMeter; `python tools/capture_screenshots.py` recaptures them |
