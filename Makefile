.PHONY: install test run serve

install:
	python -m pip install -r requirements-dev.txt
	python -m playwright install chromium

test:
	python -m pytest -q

run:
	python -m bugrepro run tickets/*.json

serve:
	python -m bugrepro serve
