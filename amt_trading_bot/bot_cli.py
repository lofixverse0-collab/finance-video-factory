#!/usr/bin/env python3
"""
Termux-Style CLI Bot Manager (bot_cli.py) - Dynamic Path Version
Usage:
  bot start   -> Starts all trading servers
  bot stop    -> Stops all trading servers
  bot status  -> Shows running status
"""

import sys
import os
import subprocess
import json

# Determine project directory dynamically based on script location
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
PID_FILE = os.path.join(PROJECT_DIR, ".bot_pids.json")

def start_bots():
    print("🚀 Starting AMT & Quantitative Trading Bot Fleet...")

    ports = [9000, 9001, 9002, 9003]
    pids = {}

    for port in ports:
        cmd = f"cd {PROJECT_DIR} && python3 -m http.server {port} > /dev/null 2>&1 & echo $!"
        proc = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        pid = proc.stdout.strip()
        if pid:
            pids[str(port)] = pid
            print(f"  ✅ Started server on Port {port} (PID: {pid})")

    with open(PID_FILE, "w") as f:
        json.dump(pids, f)

    print("\n✨ All trading dashboards & engines are running!")
    print(f"   Master Command Center: http://localhost:9003/master_command_center.html")


def stop_bots():
    print("🛑 Stopping all trading servers and engines...")

    if os.path.exists(PID_FILE):
        try:
            with open(PID_FILE, "r") as f:
                pids = json.load(f)
            for port, pid in pids.items():
                subprocess.run(f"kill {pid} > /dev/null 2>&1 || true", shell=True)
                print(f"  🛑 Stopped server on Port {port} (PID: {pid})")
        except Exception:
            pass
        os.remove(PID_FILE)

    ports = [9000, 9001, 9002, 9003]
    for port in ports:
        subprocess.run(f"fuser -k {port}/tcp > /dev/null 2>&1 || true", shell=True)

    print("✅ All bots stopped successfully.")


def status_bots():
    print("📊 AMT Bot Fleet Status:")
    ports = [9000, 9001, 9002, 9003]

    pids = {}
    if os.path.exists(PID_FILE):
        try:
            with open(PID_FILE, "r") as f:
                pids = json.load(f)
        except Exception:
            pass

    for port in ports:
        pid = pids.get(str(port))
        is_running = False
        if pid:
            res = subprocess.run(f"kill -0 {pid} > /dev/null 2>&1", shell=True)
            if res.returncode == 0:
                is_running = True

        if is_running:
            print(f"  ● Port {port}: ACTIVE (PID: {pid})")
        else:
            print(f"  ○ Port {port}: INACTIVE")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: bot [start|stop|status]")
        sys.exit(1)

    command = sys.argv[1].lower()
    if command == "start":
        start_bots()
    elif command == "stop":
        stop_bots()
    elif command == "status":
        status_bots()
    else:
        print(f"Unknown command: {command}. Use start, stop, or status.")
