.PHONY: up down restart rebuild logs ps demo clean

up:
	docker compose up -d

down:
	docker compose down

restart:
	docker compose restart

rebuild:
	docker compose up -d --build

logs:
	docker compose logs -f --tail=50

ps:
	docker compose ps

demo:
	./scripts/demo_loop.sh

clean:
	docker compose down -v
	docker system prune -f

check:
	@echo "== Targets ==" && curl -s http://localhost:9090/api/v1/targets | python3 -c "import json,sys; [print(t['labels']['job'], t['health']) for t in json.load(sys.stdin)['data']['activeTargets']]"
	@echo "== Rules ==" && curl -s http://localhost:9090/api/v1/rules | python3 -c "import json,sys; [print(g['name'], [r['name'] for r in g['rules']]) for g in json.load(sys.stdin)['data']['groups']]"
	@echo "== Health ==" && curl -s http://localhost:8080/api/summary | python3 -m json.tool
