Here is the complete `README.md` formatted cleanly for direct copy-paste. You can paste this into the GitHub web editor (when creating/editing `README.md`) or save it locally as `~/aiops-platform/README.md` using `nano README.md`.

```markdown
# AIOps Platform

An intelligent AIOps platform built with **Prometheus, Grafana, Python, Machine Learning, and automated remediation** to detect infrastructure anomalies, reduce alert noise, correlate incidents, and improve operational reliability and MTTR.

![AIOps](https://img.shields.io/badge/AIOps-Platform-22d3be)
![Prometheus](https://img.shields.io/badge/Prometheus-v2.53-e6522c)
![Grafana](https://img.shields.io/badge/Grafana-11.2-f46800)
![Python](https://img.shields.io/badge/Python-3.12-3776ab)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ed)

---

## Features

- **Infrastructure Monitoring**: Prometheus + Node Exporter collecting host CPU, memory, disk, and I/O metrics.
- **ML Anomaly Detection**: Isolation Forest model trained on Prometheus baselines, exposing real-time anomaly score and anomaly flag metrics.
- **Intelligent Alerting**: Prometheus alert rules + Alertmanager grouping, routing, and inhibition.
- **Incident Correlation**: Webhook service that deduplicates alerts, merges alerts by instance and dependency rules, ranks probable root causes, and applies inhibition.
- **Automated Remediation**: Runbook execution with `dry_run`, cooldown, hourly rate limit, and full action logging.
- **SQLite Incident Persistence**: Incidents and remediation results survive container restarts.
- **IT Operations Command UI**: Live dashboard with KPI cards, health gauge, metric bars, anomaly chart, incident management, remediation history, and AI Ops chat.
- **Provisioned Grafana Dashboard**: AIOps overview with KPI stats, anomaly baseline, disk capacity, incident table, and disk I/O.

---

## Architecture

```text
                  ┌──────────────────────────────┐
                  │        IT Ops Command UI     │
                  │          ui :8080            │
                  └──────────────┬───────────────┘
                                 │
        ┌────────────────────────┼────────────────────────┐
        │                        │                        │
        ▼                        ▼                        ▼
┌───────────────┐       ┌─────────────────┐      ┌────────────────┐
│ Prometheus    │       │ Alertmanager    │      │ Correlation    │
│ :9090         │◄──────│ :9093           │─────►│ :9095          │
└───────┬───────┘       └─────────────────┘      └───────┬────────┘
        │                                                │
        │ scrapes                                        │ webhook
        ▼                                                ▼
┌───────────────┐                                ┌────────────────┐
│ node-exporter │                                │ Runbooks /     │
│ :9100         │                                │ Remediation    │
└───────────────┘                                └───────┬────────┘
        ▲                                                │
        │ queries                                        ▼
┌───────────────┐                                ┌────────────────┐
│ ml-detector   │                                │ SQLite         │
│ :9101         │                                │ incidents.db   │
└───────────────┘                                └────────────────┘
```

### Alert → Incident → Remediation Flow

```text
Prometheus rule fires
        │
        ▼
Alertmanager groups alerts (group_wait, group_by, repeat_interval)
        │
        ▼
POST /webhook → correlation :9095
        │
        ├── deduplicate by fingerprint
        ├── merge related alerts by instance + correlation rules
        ├── infer root cause by priority
        ├── apply inhibition rules
        ├── persist incident to SQLite
        └── execute runbook on new incident (with guardrails)
                │
                ▼
        incident available at /incidents
                │
                ▼
        UI dashboard + Grafana + AI chat
```

---

## Services

| Service | Port | Description |
|---|---:|---|
| `prometheus` | 9090 | Metrics storage, scrape jobs, alert rules |
| `alertmanager` | 9093 | Alert grouping, routing, inhibition, webhook delivery |
| `node-exporter` | 9100 | Host CPU, memory, filesystem, disk I/O metrics |
| `ml-detector` | 9101 | Isolation Forest anomaly detection + Prometheus exporter |
| `correlation` | 9095 | Alert dedup, incident correlation, root cause, runbook execution |
| `ui` | 8080 | IT Operations Command dashboard + AI chat |
| `grafana` | 3000 | Provisioned AIOps overview dashboard |

---

## Project Structure

```text
aiops-platform/
├── docker-compose.yml
├── Makefile
├── README.md
├── .gitignore
├── prometheus/
│   ├── prometheus.yml
│   └── alerts.yml
├── alertmanager/
│   └── alertmanager.yml
├── grafana/
│   └── provisioning/
│       ├── datasources/
│       │   └── prometheus.yml
│       └── dashboards/
│           ├── dashboards.yml
│           └── aiops.json
├── ml/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── features.py
│   ├── train_model.py
│   └── detect.py
├── correlation/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── app.py
│   ├── db.py
│   ├── remediation.py
│   ├── config.yaml
│   └── data/
│       └── incidents.db
├── ui/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── app.py
│   └── static/
│       └── index.html
└── scripts/
    └── demo_loop.sh
```

---

## Quick Start

### Prerequisites

- Docker Engine
- Docker Compose v2
- Python 3.12 (optional, for local scripts)

### Start the stack

```bash
docker compose up -d --build
```

### Check services

```bash
docker compose ps
```

### Verify health

```bash
curl -s http://localhost:8080/api/summary | python3 -m json.tool
```

---

## Endpoints

### UI

- `http://localhost:8080`

### Grafana

- `http://localhost:3000`
- Default credentials: `admin` / `admin`

### Prometheus

- `http://localhost:9090`

### Alertmanager

- `http://localhost:9093`

### Correlation API

- `GET http://localhost:9095/health`
- `GET http://localhost:9095/incidents`
- `GET http://localhost:9095/incidents?status=open`
- `GET http://localhost:9095/incidents/{id}`
- `POST http://localhost:9095/incidents/{id}/resolve`
- `DELETE http://localhost:9095/incidents/{id}`
- `DELETE http://localhost:9095/incidents` (delete resolved incidents)
- `POST http://localhost:9095/webhook` (Alertmanager webhook)

### ML Detector

- `GET http://localhost:9101/health`
- `GET http://localhost:9101/metrics`

ML metrics:

- `aiops_anomaly_score` — Isolation Forest decision score (lower is more anomalous)
- `aiops_anomaly_flag` — `1` if flagged as anomaly, `0` otherwise
- `aiops_anomaly_cpu`
- `aiops_anomaly_mem`
- `aiops_anomaly_disk`

### UI API

- `GET /api/summary`
- `GET /api/incidents`
- `GET /api/alerts`
- `GET /api/targets`
- `GET /api/metrics/series?expr=...&minutes=360&step=60`
- `POST /api/incidents/{id}/resolve`
- `DELETE /api/incidents/{id}`
- `POST /api/incidents/clear-resolved`
- `POST /api/chat`

---

## ML Anomaly Detection

The `ml-detector` service:

1. Queries Prometheus for CPU, memory, and root disk usage.
2. Builds a 6-feature vector per sample:
   - current CPU
   - current memory
   - current disk
   - rolling CPU mean
   - rolling CPU stddev
   - CPU delta
3. Trains an `IsolationForest` model using the recent baseline window.
4. Runs detection every `DETECT_INTERVAL_S` seconds (default 60).
5. Exposes:
   - `aiops_anomaly_score`
   - `aiops_anomaly_flag`

Prometheus scrapes `ml-detector:9101`.

### Retrain the model manually

```bash
cd ~/aiops-platform
docker compose run --rm ml-detector python train_model.py
docker compose restart ml-detector
```

---

## Alert Correlation Engine

Implemented in `correlation/app.py`.

### Correlation behavior

- Alert fingerprints are deduplicated.
- Alerts are grouped by:
  - `instance`
  - correlation rules in `correlation/config.yaml`
  - configurable time window (`window_s`)
- Root cause is selected using rule priority and severity.
- Resolved alerts remove their fingerprint from the incident.
- When all alerts resolve, the incident status becomes `resolved`.
- Critical alerts can inhibit lower-severity alerts on the same instance.

### Example

Alerts:

- `DiskAlmostFull` (critical) on `node-exporter:9100`
- `AnomalyDetected` (warning) on `node-exporter:9100`

Result:

- One incident
- `root_cause: DiskAlmostFull`
- Both alerts attached
- Optional remediation attached if a runbook matches the root cause

---

## Automated Remediation

Configured in `correlation/config.yaml` under `runbooks`.

### Current runbooks

| Root Cause | Action | Mode |
|---|---|---|
| `DiskAlmostFull` | `report-disk` (`df -h /`) | armed (`dry_run: false`) |
| `HighCPUUsage` | `top-cpu` (`ps --sort=-pcpu`) | dry-run |
| `HighMemoryUsage` | `top-mem` (`ps --sort=-pmem`) | dry-run |

### Guardrails

- `dry_run` default: `true`
- Per-runbook cooldown (default 15m; `DiskAlmostFull` 30m)
- `max_actions_per_hour: 5`
- Actions are logged with incident ID and return code
- Remediation results are stored on the incident

### Example remediation result

```json
{
  "action": "report-disk",
  "dry_run": false,
  "rc": 0,
  "stdout": "Filesystem Size Used Avail Use% Mounted on\noverlay 14G 13G 1.2G 92% /\n",
  "stderr": ""
}
```

---

## Incident Persistence

Incidents are stored in SQLite:

- Container path: `/app/data/incidents.db`
- Host path: `./correlation/data/incidents.db`

The `./correlation/data` directory is bind-mounted into the correlation container, so incidents survive:

- `docker compose restart correlation`
- `docker compose up -d --force-recreate correlation`

---

## Grafana Dashboard

Provisioned automatically from:

- `grafana/provisioning/datasources/prometheus.yml`
- `grafana/provisioning/dashboards/dashboards.yml`
- `grafana/provisioning/dashboards/aiops.json`

Dashboard:

- Folder: **AIOps**
- Title: **AIOps Platform Overview**
- URL: `http://localhost:3000/d/aiops-overview/aiops-platform-overview`

Panels include:

- Targets up
- Firing alerts
- ML anomaly flag
- Root disk usage gauge
- CPU and memory usage
- ML anomaly score and flag
- Root free space and total size
- Disk usage with 80/90 thresholds
- Firing alerts table
- Disk I/O read/write rate

---

## Demo Workflow

### 1. Trigger a synthetic disk alert through the UI chat

```bash
curl -s -X POST http://localhost:8080/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"run disk report"}' | python3 -m json.tool
```

### 2. Wait for Alertmanager grouping and correlation

```bash
sleep 40
curl -s http://localhost:8080/api/incidents | python3 -m json.tool
```

Expected:

- Incident created for `ui-request`
- Root cause: `DiskAlmostFull`
- Remediation contains `report-disk` output

### 3. Confirm through chat

```bash
curl -s -X POST http://localhost:8080/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"show incidents"}' | python3 -m json.tool
```

### 4. Clear the synthetic alert

```bash
curl -X POST http://localhost:9093/api/v2/alerts \
  -H "Content-Type: application/json" \
  -d '[{
    "labels": {"alertname": "DiskAlmostFull", "instance": "ui-request", "severity": "critical"},
    "annotations": {"summary": "Disk report requested from UI chat"},
    "endsAt": "2020-01-01T00:00:00Z"
  }]'
```

### 5. Or run the scripted demo

```bash
./scripts/demo_loop.sh
```

---

## Makefile Commands

```bash
make up        # start stack
make down      # stop stack
make restart   # restart stack
make rebuild   # rebuild and start
make logs      # follow logs
make ps        # show containers
make check     # check targets, rules, and summary
make demo      # run end-to-end demo script
make clean     # remove containers, volumes, unused Docker data
```

---

## Verification Checklist

```bash
# 1. Containers up
docker compose ps

# 2. Prometheus targets
curl -s http://localhost:9090/api/v1/targets | \
  python3 -c "import json,sys; [print(t['labels']['job'], t['health']) for t in json.load(sys.stdin)['data']['activeTargets']]"

# 3. Loaded alert rules
curl -s http://localhost:9090/api/v1/rules | \
  python3 -c "import json,sys; [print(g['name'], [r['name'] for r in g['rules']]) for g in json.load(sys.stdin)['data']['groups']]"

# 4. ML metrics
curl -s http://localhost:9101/metrics | grep aiops_anomaly

# 5. Correlation health
curl -s http://localhost:9095/health

# 6. UI summary
curl -s http://localhost:8080/api/summary | python3 -m json.tool

# 7. Grafana dashboard search
curl -s -u admin:admin "http://localhost:3000/api/search?query=AIOps" | python3 -m json.tool
```

---

## Configuration

### `correlation/config.yaml`

Controls:

- Service dependency graph
- Correlation rules and time window
- Severity ranking
- Inhibition rules
- Runbooks and guardrails

### `prometheus/alerts.yml`

Basic infrastructure alerts:

- `HighCPUUsage`
- `HighMemoryUsage`
- `DiskAlmostFull`

ML alerts:

- `AnomalyDetected`
- `AnomalyScoreLow`

---

## Troubleshooting

### Prometheus target is `unknown` or `down`

```bash
docker compose restart prometheus
curl -s http://localhost:9090/api/v1/targets
```

### ML detector model not loaded

```bash
docker logs aiops-ml-detector --tail 40
docker compose run --rm ml-detector python train_model.py
docker compose restart ml-detector
```

### Webhook delivery failing

```bash
docker exec aiops-alertmanager cat /etc/hosts | grep host.docker.internal
docker exec aiops-alertmanager wget -qO- http://correlation:9095/health
docker logs aiops-alertmanager --tail 40
```

### Grafana dashboard not showing

Check provider and file validity:

```bash
docker exec aiops-grafana ls -la /etc/grafana/provisioning/dashboards/
python3 -m json.tool ~/aiops-platform/grafana/provisioning/dashboards/aiops.json > /dev/null && echo "JSON OK"
docker logs aiops-grafana --tail 30 | grep -i provision
```

### Disk full

```bash
df -h /
docker system df
docker system prune -f
docker image prune -f
```

---

## Future Enhancements

- Add Grafana OnCall for full on-call escalation workflows
- Add anomaly baseline bands and seasonal decomposition
- Add multi-host / Kubernetes scrape configs
- Replace local runbooks with Ansible for remote host remediation
- Add authentication and RBAC to the UI
- Add LLM-backed natural-language root cause explanations
- Add OpenTelemetry trace ingestion for service dependency mapping
- Add Slack / PagerDuty notification receivers

---

## License

MIT License
```
