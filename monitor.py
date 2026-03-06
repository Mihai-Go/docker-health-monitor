"""
Docker Health Monitor
=====================
Monitors running Docker containers, checks their health, tracks resource
usage, detects crash loops, and can auto-restart unhealthy containers.

Commands:
    python3 monitor.py status              # show all containers and their state
    python3 monitor.py watch               # live monitor, refreshes every 5s
    python3 monitor.py stats               # CPU and memory per container
    python3 monitor.py alerts              # show any current problems
    python3 monitor.py restart --name web  # restart a specific container
    python3 monitor.py restart --unhealthy # restart all unhealthy containers
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime

# ── Config ─────────────────────────────────────────────────────────────────────

WATCH_INTERVAL        = 5    # seconds between refreshes in watch mode
RESTART_THRESHOLD     = 5    # restart count before flagging as crash loop
CPU_ALERT_THRESHOLD   = 80.0 # % CPU before alerting
MEM_ALERT_THRESHOLD   = 80.0 # % memory before alerting

# Severity labels
SEV_CRITICAL = "CRITICAL"
SEV_HIGH     = "HIGH"
SEV_MEDIUM   = "MEDIUM"
SEV_OK       = "OK"

# ── Docker helpers ─────────────────────────────────────────────────────────────

def run(cmd):
    """Run a shell command and return stdout. Returns empty string on error."""
    try:
        result = subprocess.run(
            cmd, shell=True, capture_output=True, text=True, timeout=15
        )
        return result.stdout.strip()
    except Exception:
        return ""


def docker_available():
    """Check if Docker is installed and the daemon is running."""
    out = run("docker info 2>&1")
    if "Cannot connect" in out or "command not found" in out:
        return False
    return True


def get_containers():
    """
    Return a list of all containers (running and stopped) as dicts.
    Fields: id, name, image, status, state, restarts, health
    """
    fmt = '{"id":"{{.ID}}","name":"{{.Names}}","image":"{{.Image}}",' \
          '"status":"{{.Status}}","state":"{{.State}}","restarts":"{{.RunningFor}}"}'
    out = run(f'docker ps -a --format \'{fmt}\'')
    containers = []
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            c = json.loads(line)
            # Get restart count separately via inspect
            inspect = run(f'docker inspect --format "{{{{.RestartCount}}}}" {c["id"]}')
            c["restart_count"] = int(inspect) if inspect.isdigit() else 0
            # Get health status if available
            health = run(f'docker inspect --format "{{{{.State.Health.Status}}}}" {c["id"]}')
            c["health"] = health if health and health != "<no value>" else "none"
            containers.append(c)
        except (json.JSONDecodeError, Exception):
            continue
    return containers


def get_stats():
    """
    Return resource usage for all running containers.
    Fields: name, cpu, mem_usage, mem_limit, mem_percent, net_in, net_out
    """
    out = run(
        'docker stats --no-stream --format '
        '"{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}|{{.MemPerc}}|{{.NetIO}}"'
    )
    stats = []
    for line in out.splitlines():
        parts = line.split("|")
        if len(parts) < 5:
            continue
        name, cpu, mem_usage, mem_perc, net = parts
        # Strip % signs
        cpu_val  = float(cpu.replace("%", "").strip())  if "%" in cpu  else 0.0
        mem_val  = float(mem_perc.replace("%", "").strip()) if "%" in mem_perc else 0.0
        net_parts = net.split("/")
        stats.append({
            "name":        name.strip(),
            "cpu":         cpu_val,
            "mem_usage":   mem_usage.strip(),
            "mem_percent": mem_val,
            "net_in":      net_parts[0].strip() if len(net_parts) > 0 else "",
            "net_out":     net_parts[1].strip() if len(net_parts) > 1 else "",
        })
    return stats


# ── Alert logic ────────────────────────────────────────────────────────────────

def generate_alerts(containers, stats):
    """
    Run checks against containers and stats.
    Returns a list of alert dicts: { severity, container, message }
    """
    alerts = []
    stats_by_name = {s["name"]: s for s in stats}

    for c in containers:
        name  = c["name"]
        state = c["state"].lower()

        # Container is not running
        if state == "exited":
            alerts.append({
                "severity":  SEV_HIGH,
                "container": name,
                "message":   f"Container is stopped (exited). Last status: {c['status']}",
            })

        # Container is in a crash loop
        if c["restart_count"] >= RESTART_THRESHOLD:
            alerts.append({
                "severity":  SEV_CRITICAL,
                "container": name,
                "message":   f"Crash loop detected — restarted {c['restart_count']} times",
            })

        # Docker health check is failing
        if c["health"] == "unhealthy":
            alerts.append({
                "severity":  SEV_CRITICAL,
                "container": name,
                "message":   "Docker health check is reporting UNHEALTHY",
            })

        # Container is paused
        if state == "paused":
            alerts.append({
                "severity":  SEV_MEDIUM,
                "container": name,
                "message":   "Container is paused",
            })

        # Resource alerts (only for running containers with stats)
        if name in stats_by_name:
            s = stats_by_name[name]
            if s["cpu"] >= CPU_ALERT_THRESHOLD:
                alerts.append({
                    "severity":  SEV_HIGH,
                    "container": name,
                    "message":   f"High CPU usage: {s['cpu']:.1f}%",
                })
            if s["mem_percent"] >= MEM_ALERT_THRESHOLD:
                alerts.append({
                    "severity":  SEV_HIGH,
                    "container": name,
                    "message":   f"High memory usage: {s['mem_percent']:.1f}% ({s['mem_usage']})",
                })

    return alerts


# ── Commands ───────────────────────────────────────────────────────────────────

def cmd_status():
    """Print the state of all containers."""
    containers = get_containers()

    if not containers:
        print("[-] No containers found. Start some with: docker-compose up -d")
        return

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n{'='*65}")
    print(f"  DOCKER CONTAINER STATUS  —  {now}")
    print(f"{'='*65}")
    print(f"  {'NAME':<25} {'STATE':<12} {'HEALTH':<12} {'RESTARTS':<10} IMAGE")
    print(f"  {'-'*60}")

    for c in containers:
        state   = c["state"].upper()
        health  = c["health"].upper() if c["health"] != "none" else "-"
        restarts = str(c["restart_count"])
        image   = c["image"][:25]

        # Color coding via symbols
        state_icon = "+" if state == "RUNNING" else "!"
        print(f"  [{state_icon}] {c['name']:<23} {state:<12} {health:<12} {restarts:<10} {image}")

    print(f"{'='*65}\n")


def cmd_stats():
    """Print CPU and memory usage for running containers."""
    stats = get_stats()

    if not stats:
        print("[-] No running containers found.")
        return

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n{'='*65}")
    print(f"  CONTAINER RESOURCE USAGE  —  {now}")
    print(f"{'='*65}")
    print(f"  {'NAME':<25} {'CPU %':<10} {'MEM %':<10} {'MEM USAGE':<20} NET IN / OUT")
    print(f"  {'-'*60}")

    for s in stats:
        cpu_bar = "#" * int(s["cpu"] / 5)
        mem_bar = "#" * int(s["mem_percent"] / 5)
        cpu_warn = " (!)" if s["cpu"] >= CPU_ALERT_THRESHOLD else ""
        mem_warn = " (!)" if s["mem_percent"] >= MEM_ALERT_THRESHOLD else ""
        print(
            f"  {s['name']:<25} "
            f"{s['cpu']:>5.1f}%{cpu_warn:<4} "
            f"{s['mem_percent']:>5.1f}%{mem_warn:<4} "
            f"{s['mem_usage']:<20} "
            f"{s['net_in']} / {s['net_out']}"
        )

    print(f"{'='*65}\n")


def cmd_alerts():
    """Run all health checks and print any current alerts."""
    containers = get_containers()
    stats      = get_stats()
    alerts     = generate_alerts(containers, stats)

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n{'='*65}")
    print(f"  HEALTH ALERTS  —  {now}")
    print(f"{'='*65}")

    if not alerts:
        print(f"\n  [OK] All containers healthy. No alerts.\n")
    else:
        for a in alerts:
            print(f"\n  [{a['severity']}]")
            print(f"  Container : {a['container']}")
            print(f"  Message   : {a['message']}")
            print(f"  {'-'*55}")

    print(f"{'='*65}\n")
    return alerts


def cmd_watch():
    """Live-refresh status and alerts every N seconds."""
    print(f"[*] Watching containers — refreshing every {WATCH_INTERVAL}s")
    print("    Press CTRL+C to stop\n")
    try:
        while True:
            # Clear terminal
            os.system("clear")
            cmd_status()
            cmd_stats()
            containers = get_containers()
            stats      = get_stats()
            alerts     = generate_alerts(containers, stats)
            if alerts:
                print(f"  !! {len(alerts)} ALERT(S) DETECTED !!\n")
                for a in alerts:
                    print(f"  [{a['severity']}] {a['container']}: {a['message']}")
                print()
            else:
                print("  [OK] All containers healthy.\n")
            print(f"  Next refresh in {WATCH_INTERVAL}s — CTRL+C to stop")
            time.sleep(WATCH_INTERVAL)
    except KeyboardInterrupt:
        print("\n[*] Stopped.")


def cmd_restart(args):
    """Restart a specific container or all unhealthy ones."""
    if args.name:
        print(f"[*] Restarting container: {args.name}")
        out = run(f"docker restart {args.name}")
        print(f"[+] Done: {out}" if out else "[!] Restart failed or container not found.")

    elif args.unhealthy:
        containers = get_containers()
        stats      = get_stats()
        alerts     = generate_alerts(containers, stats)
        unhealthy  = [
            a["container"] for a in alerts
            if a["severity"] in (SEV_CRITICAL, SEV_HIGH)
            and "crash loop" not in a["message"].lower()
            and "stopped" not in a["message"].lower()
        ]
        if not unhealthy:
            print("[+] No unhealthy containers to restart.")
            return
        for name in set(unhealthy):
            print(f"[*] Restarting: {name}")
            run(f"docker restart {name}")
            print(f"[+] Restarted: {name}")
    else:
        print("[!] Specify --name <container> or --unhealthy")


# ── Entry point ────────────────────────────────────────────────────────────────

def main():
    if not docker_available():
        print("[!] Docker is not running or not installed.")
        print("    Install Docker Desktop: https://www.docker.com/products/docker-desktop/")
        print("    Then start it and try again.")
        sys.exit(1)

    parser = argparse.ArgumentParser(
        description="Docker Health Monitor — container status, alerts, and auto-restart"
    )
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("status",  help="Show all containers and their state")
    subparsers.add_parser("stats",   help="Show CPU and memory per container")
    subparsers.add_parser("alerts",  help="Show current health alerts")
    subparsers.add_parser("watch",   help="Live monitor — refreshes every 5s")

    p_restart = subparsers.add_parser("restart", help="Restart a container")
    p_restart.add_argument("--name",      help="Name of container to restart")
    p_restart.add_argument("--unhealthy", action="store_true",
                           help="Restart all unhealthy containers")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    dispatch = {
        "status":  cmd_status,
        "stats":   cmd_stats,
        "alerts":  cmd_alerts,
        "watch":   cmd_watch,
        "restart": lambda: cmd_restart(args),
    }
    dispatch[args.command]()


if __name__ == "__main__":
    main()
