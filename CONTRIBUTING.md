# Contributing to ProbeScope

Thanks for helping! Please read this first because the project handles sensitive kinds of data.

## Ground rules

1. **Privacy defaults are not negotiable.** No raw MAC storage, no cross-day device linking, no per-device location plotting, no active attacks (deauth, evil twin, probe responses). PRs that add these will be closed.
2. **Tests must not need hardware or internet.** Use pcap replay or the synthetic generator (`probescope/demo.py`). Never commit captures of real people: only synthetic data.
3. **Keep it passive and local.** No telemetry, no cloud calls.

## Development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
make lint test
```

* Style: `ruff check` and `ruff format` (line length 120).
* Add tests for every behaviour change; security-relevant code (parsing, sanitising, SQL, HTML output) needs negative tests.
* Update `README.md`/`docs/` and `CHANGELOG.md` when behaviour changes.
* If you change a diagram, edit `docs/img/*.svg` and run `make docs-images`.

## Pull requests

Small, focused PRs with a clear description. Fill in the PR template, including the privacy checklist.

## Reporting bugs

Use the issue templates. **Never attach real captures or databases** – describe the problem or use synthetic data.
