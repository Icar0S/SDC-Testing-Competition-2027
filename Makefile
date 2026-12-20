# One obvious command per task. Run `make help` (or just `make`) to list them.
#
# Variables you can override:  make eval-local STRATEGY=never_fails ARGS="--limit 100"
#
# Windows: run make from any terminal (PowerShell, cmd, Git Bash). It needs Git for
# Windows, and make itself (`scoop install make` or `choco install make`).

.DEFAULT_GOAL := help

# ---- Windows: run every recipe with Git Bash's tools ---------------------------
# From PowerShell or cmd, the first "bash" on PATH is usually WSL's
# (C:\Windows\System32\bash.exe). It would run our scripts inside Linux, where
# uv, git-lfs and this checkout's .venv do not exist, and there is no awk for
# `make help`. Git for Windows ships the bash these recipes are tested with:
# SHELL makes make use it for recipes that need a shell, and PATH covers the
# simple ones that make starts directly (`bash scripts/...`, `awk ...`). Same
# result from PowerShell, cmd or Git Bash.
empty :=
space := $(empty) $(empty)
ifeq ($(OS),Windows_NT)
  GIT_ROOT ?= $(patsubst %/mingw64/libexec/git-core,%,$(shell git --exec-path))
  ifeq ($(wildcard $(subst $(space),\$(space),$(GIT_ROOT)/bin/bash.exe)),)
    $(error Git Bash was not found in "$(GIT_ROOT)". Install Git for Windows \
      (https://git-scm.com/download/win), or pass GIT_ROOT=<folder where Git is installed>)
  endif
  SHELL := $(GIT_ROOT)/bin/bash.exe
  export PATH := $(GIT_ROOT)/bin;$(GIT_ROOT)/mingw64/bin;$(GIT_ROOT)/usr/bin;$(PATH)
endif

UV        ?= uv
RUN       := $(UV) run
IMAGE     ?= curvecut:latest
CONTAINER ?= curvecut
PORT      ?= 50051
STRATEGY  ?= conv_stack
TARGET    ?= localhost:$(PORT)
ARGS      ?=
PAPER_IMAGE ?= curvecut-paper

# Git Bash on Windows rewrites arguments that look like POSIX paths; turn it off.
export MSYS_NO_PATHCONV := 1

.PHONY: help install lock proto lint format test selfcheck serve \
        docker-build docker-run docker-stop docker-check-offline \
        sensodat-up sensodat-down eval-local eval-grpc eval-official official-name \
        verify-ground-truth sync-proto plot paper clean

help: ## Show this list of commands
	@awk 'BEGIN {FS = ":.*## "; print "Usage: make <command> [VARIABLE=value]\n\nCommands:"} \
	     /^[a-zA-Z_-]+:.*## / {printf "  %-22s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo ""
	@echo "Variables: STRATEGY=$(STRATEGY)  PORT=$(PORT)  IMAGE=$(IMAGE)  TARGET=$(TARGET)  ARGS=\"...\""

install: ## Create .venv and install every dependency from uv.lock
	$(UV) sync --locked

lock: ## Re-resolve dependencies (uv.lock) and re-export tool/requirements.lock
	$(UV) lock
	$(UV) export --package sdc-minimizer --no-dev --no-emit-workspace --frozen \
		--output-file tool/requirements.lock

proto: ## Regenerate the gRPC stubs from proto/interface_2027.proto
	$(RUN) python scripts/generate_proto.py

sync-proto: ## Compare our vendored .proto with upstream (needs internet)
	bash scripts/sync_proto.sh --check

lint: ## Check code style and common bugs with ruff (changes nothing)
	$(RUN) ruff check .
	$(RUN) ruff format --check .

format: ## Auto-format the code and apply safe ruff fixes
	$(RUN) ruff format .
	$(RUN) ruff check --fix .

test: ## Run the unit tests (pass pytest options with ARGS="-k server")
	$(RUN) pytest $(ARGS)

selfcheck: ## End-to-end check of the tool in-process, no dataset or Docker needed
	$(RUN) python -m sdc_minimizer selfcheck --strategy $(STRATEGY)

serve: ## Run the gRPC server locally without Docker (STRATEGY=..., PORT=...)
	$(RUN) python -m sdc_minimizer serve --strategy $(STRATEGY) --port $(PORT)

docker-build: ## Build the competition Docker image from tool/
	docker build -t $(IMAGE) tool

docker-run: ## Run the image on port 50051 in the foreground (Ctrl+C stops it)
	docker run --rm --name $(CONTAINER) -p $(PORT):50051 -e SDC_STRATEGY=$(STRATEGY) $(IMAGE)

docker-stop: ## Stop the container started by docker-run
	docker stop $(CONTAINER)

docker-check-offline: ## Prove the image works with networking disabled (--network none)
	bash scripts/check_offline.sh $(IMAGE)

sensodat-up: ## Download SensoDat, load it into MongoDB (Docker), export the cache
	bash scripts/setup_sensodat.sh

sensodat-down: ## Stop the MongoDB container (the data stays in a Docker volume)
	docker stop sdc-mongo

eval-local: ## Evaluate a strategy in-process with 5-fold CV (STRATEGY=..., ARGS=...)
	$(RUN) python -m evaluation.run_local --strategy $(STRATEGY) $(ARGS)

eval-grpc: ## Evaluate the running tool over gRPC, like the evaluator (TARGET=...)
	$(RUN) python -m evaluation.run_grpc --target $(TARGET) $(ARGS)

official-name: ## Build the upstream evaluator and ask the running tool for its name
	bash scripts/run_official_evaluator.sh name

eval-official: ## Build the upstream evaluator and run it against the running tool
	bash scripts/run_official_evaluator.sh

verify-ground-truth: ## Check our OOB labels against the upstream evaluator's own code
	bash scripts/fetch_upstream.sh
	$(RUN) python -m evaluation.ground_truth verify

plot: ## Draw one test as a PNG (ARGS="--test-id ..."; installs matplotlib on first use)
	$(RUN) --group viz python scripts/plot_test.py --strategy $(STRATEGY) $(ARGS)

paper: ## Build the tool paper, docs/paper/build/main.pdf (TeX Live in Docker)
	docker build -q -t $(PAPER_IMAGE) - < docs/paper/Dockerfile
	docker run --rm --mount type=bind,source="$(CURDIR)/docs/paper",target=/paper -w /paper \
		$(PAPER_IMAGE) latexmk -pdf -outdir=build -interaction=nonstopmode -halt-on-error main.tex

clean: ## Remove caches and results (keeps data/, .venv and Docker volumes)
	rm -rf .pytest_cache .ruff_cache results docs/paper/build
	find . -path ./.venv -prune -o -path ./.cache -prune -o -name __pycache__ -type d -print \
		| xargs rm -rf
