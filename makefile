include common.mk

# Our directories
API_DIR = server
DB_DIR = data
SEC_DIR = security
REQ_DIR = .

FORCE:

prod: all_tests github

github: FORCE
	- git commit -a
	git push origin master

all_tests: FORCE
	python3 -m unittest discover -s scripts/tests
	cd $(API_DIR); make tests
	pytest $(PYTESTFLAGS) places/tests data/tests security/tests sql_db/tests deployment/tests
	# cd $(DB_DIR); make tests

dev_env: FORCE
	pip install -r $(REQ_DIR)/requirements-dev.txt

docs: FORCE
	cd $(API_DIR); make docs

local_db:
	docker compose exec -e PYTHON=python api bash data/places/load.sh

API_URL ?= http://127.0.0.1:8000
.PHONY: check_setup
check_setup:
	python3 scripts/check_setup.py --api-url "$(API_URL)"

local_build:
	docker compose up -d mongo
	docker compose up --build --no-deps api

# detaches api container logs from terminal
local_build_quiet:
	docker compose up -d mongo
	docker compose up -d mariadb
	docker compose up --build --no-deps -d api

clean: 
	docker compose down
