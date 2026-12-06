.PHONY: install lint test demo docs-images clean

install:
	pip install -e ".[dev]"

lint:
	ruff check .
	ruff format --check .

test:
	python -m pytest -q

demo:
	probescope demo --db /tmp/probescope-demo.db
	probescope report --db /tmp/probescope-demo.db --out report/ --tiles dark

docs-images:
	python scripts/render_docs.py

clean:
	rm -rf .pytest_cache .ruff_cache report charts map.html build dist *.egg-info
