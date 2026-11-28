.PHONY: up down logs test test-marketplace test-gateway status
up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f

test: test-marketplace test-gateway

test-marketplace:
	docker compose run --rm marketplace python -m pytest -q

test-gateway:
	docker compose run --rm gateway python -m pytest -q

status:
	docker compose ps
