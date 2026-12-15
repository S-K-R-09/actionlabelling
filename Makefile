# actlabel - common tasks. Requires Python >= 3.11 and FFmpeg/ffprobe on PATH.
VENV ?= .venv
PY   := $(VENV)/bin/python

.PHONY: install test selftest demo clean

$(VENV):
	python3 -m venv $(VENV)

install: $(VENV)      ## create .venv and install actlabel (editable) + pytest
	$(PY) -m pip install -q --upgrade pip
	$(PY) -m pip install -q -e ".[test]"
	@echo "activate with: source $(VENV)/bin/activate"

test: install         ## unit + pipeline tests (browser test runs if Chrome + playwright exist)
	$(PY) -m pytest -q tests

selftest: install     ## synthetic episodes -> proposals -> agreement -> exports -> server -> PASS
	PATH=$(CURDIR)/$(VENV)/bin:$$PATH scripts/selftest.sh

demo: install         ## build ./demo-project from synthetic episodes and open the UI on :8070
	$(VENV)/bin/actlabel demo demo-raw
	$(VENV)/bin/actlabel init demo-project
	$(VENV)/bin/actlabel ingest demo-project demo-raw
	$(VENV)/bin/actlabel propose demo-project
	$(VENV)/bin/actlabel serve demo-project --annotator $${USER:-me}

clean:
	rm -rf $(VENV) *.egg-info .pytest_cache demo-raw demo-project
