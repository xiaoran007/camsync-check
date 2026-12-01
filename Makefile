SHELL := /bin/sh
.DEFAULT_GOAL := help

DOCKER ?= docker
BOARD ?= uno_r4_wifi
PORT ?=
ARDUINO_CLI ?= arduino-cli
export BOARD PORT ARDUINO_CLI
COMPOSE = $(DOCKER) compose -f "$(CURDIR)/.devcontainer/compose.yaml"
RUN = $(COMPOSE) run --rm --no-deps --user "$$(id -u):$$(id -g)" firmware

.PHONY: help image dev firmware firmware-quick firmware-fine ports upload upload-quick upload-fine monitor test

help:
	@printf '%s\n' \
	  'make image                  Build the firmware environment' \
	  'make dev                    Open a shell in that environment' \
	  'make firmware [BOARD=...]   Compile firmware inside the container' \
	  'make firmware-quick         Compile the standalone 20 us visual target' \
	  'make upload-quick PORT=...  Upload the visual target from the host' \
	  'make firmware-fine          Compile the standalone 5 us visual target' \
	  'make upload-fine PORT=...   Upload the 5 us visual target from the host' \
	  'make ports                  List connected boards on the host' \
	  'make upload PORT=...        Upload the existing firmware from the host' \
	  'make monitor PORT=...       Open the host serial monitor at 115200 baud' \
	  'make test                   Run the automated Python test suite'

image:
	$(COMPOSE) build firmware

dev: image
	$(RUN) bash

firmware: image
	$(RUN) pio run -d firmware -e "$(BOARD)"

firmware-quick: image
	$(RUN) pio run -d firmware -e uno_r4_wifi_quick

firmware-fine: image
	$(RUN) pio run -d firmware -e uno_r4_wifi_fine

ports upload upload-quick upload-fine monitor:
	@.venv/bin/python scripts/board.py $@

test:
	.venv/bin/python -m unittest discover -s tests -v
