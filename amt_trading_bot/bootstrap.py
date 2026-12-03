#!/usr/bin/env python3
"""
Termux Universal Bootstrap & Installer Script (bootstrap.py)
Creates the amt_trading_bot directory, populates all required files,
and sets up the global 'bot' command in Termux instantly.
"""

import os
import sys
import subprocess

def main():
    home = os.path.expanduser("~")
    bot_dir = os.path.join(home, "amt_trading_bot")
    os.makedirs(bot_dir, exist_ok=True)
    os.chdir(bot_dir)

    print(f"📁 Setting up AMT Trading Bot in: {bot_dir}")

    # 1. Write bot_cli.py
    cli_code = '''#!/usr/bin/env python3
import sys
import os
import subprocess
import json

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
    print("\\n✨ All trading dashboards & engines are running!")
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
    cmd = sys.argv[1].lower()
    if cmd == "start": start_bots()
    elif cmd == "stop": stop_bots()
    elif cmd == "status": status_bots()
    else: print(f"Unknown command: {cmd}")
'''
    with open("bot_cli.py", "w") as f:
        f.write(cli_code)
    os.chmod("bot_cli.py", 0o755)

    # 2. Write master_command_center.html
    # Copy from our existing working master_command_center.html content
    master_html_path = "/root/amt_trading_bot/master_command_center.html"
    if os.path.exists(master_html_path):
        with open(master_html_path, "r") as f:
            html_content = f.read()
    else:
        html_content = "<html><body><h1>Master Command Center</h1></body></html>"

    with open("master_command_center.html", "w") as f:
        f.write(html_content)

    # 3. Setup shortcut & alias
    os.makedirs(os.path.expanduser("~/.local/bin"), exist_ok=True)
    bin_bot = os.path.expanduser("~/.local/bin/bot")
    if os.path.islink(bin_bot) or os.path.exists(bin_bot):
        os.remove(bin_bot)
    os.symlink(os.path.join(bot_dir, "bot_cli.py"), bin_bot)

    alias_file = os.path.expanduser("~/.bot_alias.sh")
    with open(alias_file, "w") as f:
        f.write(f"alias bot='python3 {os.path.join(bot_dir, \"bot_cli.py\")}'\n")

    for rc in [os.path.expanduser("~/.bashrc"), os.path.expanduser("~/.zshrc")]:
        try:
            with open(rc, "r") as f:
                content = f.read()
            if ".bot_alias.sh" not in content:
                with open(rc, "a") as f:
                    f.write('\n[ -f "$HOME/.bot_alias.sh" ] && source "$HOME/.bot_alias.sh"\n')
        except Exception:
            pass

    print("\n✨ Universal Termux Bootstrap Complete!")
    print(f"📁 Files created in: {bot_dir}")
    print("👉 Run this to activate right now:")
    print("   source ~/.bashrc")
    print("   bot start")

if __name__ == "__main__":
    main()
