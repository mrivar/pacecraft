# Shortcuts for the commands run by hand. `make` lists them. Each is one script of build/, so the same works without
# make (Windows): the command is on the target's line. They find the project folder themselves: this folder, its
# parent when pacecraft is a submodule (then `make -C engine <target>` from the project), or SPORTS_ROOT.

PYTHON ?= python3
PAGE ?= index
PORT ?= 8040
SCENARIO ?= no_hr
REF ?= /tmp/pacecraft-ref

.DEFAULT_GOAL := help
.PHONY: help refresh rebuild build validate plan serve open guide check-save check check-pages show-scenario show-demo demo-studio format-config scan demo

help:  ## this list
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-14s %s\n", $$1, $$2}'
	@echo "  variables: PAGE=$(PAGE) (open), PORT=$(PORT) (serve), REF=$(REF) (check-save, check)"

refresh:  ## pull the script connectors, then extract, metrics, build (the agent pulls the MCP ones first)
	$(PYTHON) build/refresh.py

rebuild:  ## pull nothing: validate, measure the runs again, build (after changing config.json)
	$(PYTHON) build/refresh.py --rebuild

build:  ## only the pages, from the data as it is
	$(PYTHON) build/build.py

validate:  ## check config.json and data/ against schemas/
	$(PYTHON) build/validate.py

plan:  ## this project's refresh, connector by connector
	$(PYTHON) build/connectors.py plan

serve:  ## the pages on http://127.0.0.1:PORT with the Refresh and Settings buttons (docs/server.md)
	$(PYTHON) build/serve.py --port $(PORT)

open:  ## open a page in the web browser: make open PAGE=load
	$(PYTHON) build/open_page.py $(PAGE).html

guide:  ## what you can ask the agent
	$(PYTHON) build/guide.py --list

check-save:  ## keep the current outputs as a reference, before changing the engine
	$(PYTHON) build/check_same.py --save $(REF)

check:  ## compare the outputs with that reference, after rebuilding
	$(PYTHON) build/check_same.py --against $(REF)

check-pages:  ## every page with data missing or an unusual plan (a minute or two)
	$(PYTHON) build/check_pages.py

show-scenario:  ## keep and open one of those demo athletes: make show-scenario SCENARIO=no_hr
	$(PYTHON) build/check_pages.py --show $(SCENARIO)

show-demo:  ## make and open a demo athlete of your own: make show-demo WITH="runs=1 hr=none" (no WITH: the options)
	$(PYTHON) build/check_pages.py $(if $(WITH),--with $(WITH),--options)

demo-studio:  ## pick a demo athlete on a page and see its pages (http://127.0.0.1:8050)
	$(PYTHON) demo/studio.py

format-config:  ## rewrite config.json in the Settings dialog's layout, changing no value
	$(PYTHON) build/settings.py --format

scan:  ## look for personal data before publishing: make scan DENY=<your private list>
	$(PYTHON) build/scan_personal.py . $(if $(DENY),--deny $(DENY))

demo:  ## make the demo athlete and build its pages (demo/index.html)
	$(PYTHON) demo/make_demo.py
	SPORTS_ROOT=demo $(PYTHON) build/refresh.py
