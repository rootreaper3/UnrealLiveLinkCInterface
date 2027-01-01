# OSINT lab convenience targets
COMPOSE ?= docker compose
AIRGAP  := -f docker-compose.yml -f docker-compose.airgap.yml

.PHONY: help build up up-full up-airgap down shell verify flags progress generate clean

help:            ## show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  %-12s %s\n",$$1,$$2}'

build:           ## build target + workstation images
	$(COMPOSE) build

up:              ## start targets (DNS, web, paste) in the background
	$(COMPOSE) up -d target-dns target-web target-paste

up-full:         ## start targets plus SpiderFoot (:5001) and CyberChef (:8000)
	$(COMPOSE) --profile full up -d

up-airgap:       ## start targets with no internet access at all
	$(COMPOSE) $(AIRGAP) up -d target-dns target-web target-paste

down:            ## stop and remove all lab containers
	$(COMPOSE) --profile full down

shell:           ## open the analyst workstation shell
	$(COMPOSE) run --rm workstation

verify:          ## check that the targets answer correctly (from the host)
	./scripts/verify-lab.sh

flags:           ## regenerate target content + flag hashes locally
	python3 target/generate.py

progress:        ## show which challenges have been solved
	python3 challenges/check_flag.py --progress

clean: down      ## also remove volumes, generated site and progress
	$(COMPOSE) --profile full down -v
	rm -rf target/site workspace/.progress.json
