.PHONY: dev dev-build down logs migrate seed test dev-local tailwind-watch tofu-fmt tofu-validate

COMPOSE := docker compose -f app/docker-compose.yml
DEV_FERNET_KEY := v1b7r9S8Y0b5H6t9K2m4P6q8R0u2W4y6Z8a0C2e4G6I=

## Start local Postgres + live-reloading Django + live Tailwind --watch (zero rebuild on template/CSS edits)
dev:
	$(COMPOSE) up

## Build/rebuild local dev images and start stack
dev-build:
	$(COMPOSE) up --build

## Stop local dev stack
down:
	$(COMPOSE) down

## Follow web and tailwind logs
logs:
	$(COMPOSE) logs -f web tailwind

## Run Django migrations inside Docker Compose
migrate:
	$(COMPOSE) exec web python manage.py migrate

## Seed idempotent synthetic Spanish/EU school demo data
seed:
	$(COMPOSE) exec web python manage.py seed_demo_data

## Run full Django & security test suite (uses local venv if present, else Docker Compose)
test:
	@if [ -x app/.venv/bin/pytest ]; then \
		cd app && DEBUG=True AUTH_MODE=dev FIELD_ENCRYPTION_KEYS=$(DEV_FERNET_KEY) .venv/bin/pytest; \
	else \
		$(COMPOSE) exec web pytest; \
	fi

## Run natively with SQLite fallback (DEBUG=True, no Docker required)
dev-local:
	cd app && DEBUG=True AUTH_MODE=dev FIELD_ENCRYPTION_KEYS=$(DEV_FERNET_KEY) .venv/bin/python manage.py runserver 0.0.0.0:8000

## Run native Tailwind CSS --watch (if local standalone binary is installed in .tailwind-bin/)
tailwind-watch:
	cd app && ../.tailwind-bin/tailwindcss -i ./static/css/input.css -o ./static/css/app.css --watch

## Format OpenTofu stacks
tofu-fmt:
	tofu fmt -recursive infra/

## Validate OpenTofu stacks
tofu-validate:
	cd infra/base && tofu init -backend=false && tofu validate
	cd infra/runtime && tofu init -backend=false && tofu validate
