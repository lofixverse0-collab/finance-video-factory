#!/usr/bin/env bash
# Universal Termux One-Line Installer
mkdir -p ~/amt_trading_bot
cd ~/amt_trading_bot

cat << 'PYTHONEOF' > bot_cli.py
#!/usr/bin/env python3
import sys, os, subprocess, json

DIR = os.path.dirname(os.path.abspath(__file__))
PID = os.path.join(DIR, ".bot_pids.json")

def start():
    pids = {}
    for p in [9000, 9001, 9002, 9003]:
        res = subprocess.run(f"cd {DIR} && python3 -m http.server {p} > /dev/null 2>&1 & echo $!", shell=True, capture_output=True, text=True)
        if res.stdout.strip():
            pids[str(p)] = res.stdout.strip()
        print(f"  ✅ Server on Port {p}")
    with open(PID, "w") as f:
        json.dump(pids, f)
    print("\n✨ Master Command Center: http://localhost:9003/master_command_center.html")

def stop():
    if os.path.exists(PID):
        try:
            for p, pid in json.load(open(PID)).items():
                subprocess.run(f"kill {pid} > /dev/null 2>&1 || true", shell=True)
        except Exception:
            pass
        os.remove(PID)
    for p in [9000, 9001, 9002, 9003]:
        subprocess.run(f"fuser -k {p}/tcp > /dev/null 2>&1 || true", shell=True)
    print("✅ All bots stopped.")

def status():
    pids = json.load(open(PID)) if os.path.exists(PID) else {}
    for p in [9000, 9001, 9002, 9003]:
        pid = pids.get(str(p))
        run = False
        if pid:
            res = subprocess.run(f"kill -0 {pid} > /dev/null 2>&1", shell=True)
            if res.returncode == 0:
                run = True
        print(f"  ● Port {p}: {'ACTIVE' if run else 'INACTIVE'}")

if __name__ == "__main__":
    cmd = sys.argv[1].lower() if len(sys.argv) > 1 else ""
    if cmd == "start": start()
    elif cmd == "stop": stop()
    elif cmd == "status": status()
    else: print("Use: bot [start|stop|status]")
PYTHONEOF

chmod +x bot_cli.py
mkdir -p ~/.local/bin
ln -sf "$(pwd)/bot_cli.py" ~/.local/bin/bot
echo "alias bot='python3 $(pwd)/bot_cli.py'" > ~/.bot_alias.sh

# Bypass sourcing .bashrc if it has syntax errors, source .bot_alias.sh directly
echo "source ~/.bot_alias.sh"

echo "✨ Termux setup ready!"
