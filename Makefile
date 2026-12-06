PYTHON := $(shell if [ ! -f /.dockerenv ] && [ -x .venv/bin/python ]; then echo .venv/bin/python; else echo python3; fi)

.PHONY: setup analyze propose select build validate replay report all test clean-runs

setup:
	python3 -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install -r requirements.txt
	@if [ ! -d work/click/.git ]; then \
		mkdir -p work && git clone https://github.com/pallets/click.git work/click; \
	fi
	git -C work/click checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1

ensure-click:
	@if [ ! -d work/click/.git ]; then \
		mkdir -p work && git clone https://github.com/pallets/click.git work/click; \
	fi
	@git -C work/click checkout -q cf19179e8e2fd54c601378cec9e0d21bb12b6fb1

analyze: ensure-click
	$(PYTHON) -m factory analyze

propose: ensure-click
	$(PYTHON) -m factory propose

select: ensure-click
	$(PYTHON) -m factory select

build: ensure-click
	$(PYTHON) -m factory build

generate: analyze propose select build

validate: ensure-click
	$(PYTHON) -m factory validate

replay: ensure-click
	$(PYTHON) -m factory all --replay

report:
	$(PYTHON) -m factory report

all: ensure-click
	$(PYTHON) -m factory all

test:
	$(PYTHON) -m pytest -q tests

clean-runs:
	rm -rf out/runs/*
