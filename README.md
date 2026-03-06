# Docker Health Monitor

A command-line tool that monitors your Docker containers in real time. It shows container states, tracks CPU and memory usage, detects crash loops and unhealthy containers, and can automatically restart them.

No external dependencies beyond Python 3 and Docker.

---

## What it does

You run Docker containers and things go wrong — a container crashes and keeps restarting, memory spikes, a health check starts failing. This tool watches all of that and surfaces problems clearly in the terminal so you can act on them fast.

It also ships with a sample `docker-compose.yml` stack so you can spin up some containers instantly and see the monitor working.

---

## What gets checked

| Check | Severity | Description |
|---|---|---|
| Container stopped | High | Any container in exited state |
| Crash loop | Critical | Container has restarted 5 or more times |
| Unhealthy | Critical | Docker health check is reporting unhealthy |
| Container paused | Medium | Container exists but is paused |
| High CPU | High | CPU usage over 80% |
| High memory | High | Memory usage over 80% |

You can tune all thresholds at the top of `monitor.py`.

---

## Installation

### 1. Install Docker Desktop

Download and install from: https://www.docker.com/products/docker-desktop/

Open Docker Desktop and let it finish starting up before continuing.

### 2. Verify Docker is running

```bash
docker info
```

If you see output without errors, you are good.

### 3. Clone this repo

```bash
git clone https://github.com/YOUR_USERNAME/docker-health-monitor.git
cd docker-health-monitor
```

No pip installs needed — the monitor only uses Python standard library and the Docker CLI.

---

## Spin up the sample stack

A `docker-compose.yml` is included with nginx, Redis, and a simple whoami service so you can test the monitor immediately.

```bash
docker-compose up -d
```

Check everything started:

```bash
docker ps
```

---

## Usage

### Show all container states

```bash
python3 monitor.py status
```

```
=================================================================
  DOCKER CONTAINER STATUS  —  2026-03-01 12:00:00
=================================================================
  NAME                      STATE        HEALTH       RESTARTS   IMAGE
  ------------------------------------------------------------
  [+] nginx                 RUNNING      HEALTHY      0          nginx:alpine
  [+] redis                 RUNNING      HEALTHY      0          redis:alpine
  [+] whoami                RUNNING      -            0          traefik/whoami
=================================================================
```

### Show CPU and memory usage

```bash
python3 monitor.py stats
```

### Show current health alerts

```bash
python3 monitor.py alerts
```

### Live monitor — refreshes every 5 seconds

```bash
python3 monitor.py watch
```

Press `CTRL+C` to stop.

### Restart a specific container

```bash
python3 monitor.py restart --name nginx
```

### Restart all unhealthy containers at once

```bash
python3 monitor.py restart --unhealthy
```

---

## Simulate a problem

Want to see the crash loop detection fire? Kill a container and watch what happens:

```bash
# Stop a container to trigger the stopped alert
docker stop redis

python3 monitor.py alerts
```

Or force a container into a bad state:

```bash
docker pause whoami

python3 monitor.py alerts
```

Bring everything back with:

```bash
docker-compose up -d
```

---

## Tuning thresholds

Open `monitor.py` and find this block at the top:

```python
WATCH_INTERVAL        = 5    # seconds between refreshes in watch mode
RESTART_THRESHOLD     = 5    # restart count before flagging as crash loop
CPU_ALERT_THRESHOLD   = 80.0 # % CPU before alerting
MEM_ALERT_THRESHOLD   = 80.0 # % memory before alerting
```

Change them to suit your environment.

---

## Stopping the sample stack

```bash
docker-compose down
```

---

## Project structure

```
docker-health-monitor/
├── monitor.py          # main monitoring script
├── docker-compose.yml  # sample stack for testing
├── README.md
└── .gitignore
```

---

## Pushing to GitHub

```bash
git init
git add monitor.py docker-compose.yml README.md .gitignore
git commit -m "Initial commit: Docker Health Monitor"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/docker-health-monitor.git
git push -u origin main
```

---

## Suggested GitHub description

```
Command-line Docker container monitor that tracks health, detects crash loops, alerts on high resource usage, and auto-restarts unhealthy containers.
```

---

## License

MIT
