#!/usr/bin/env python3
"""
Termux Shortcut Installer & All-In-One Setup Script (Dynamic Path)
"""

import os
import sys

def main():
    project_dir = os.path.dirname(os.path.abspath(__file__))
    bot_path = os.path.join(project_dir, "bot_cli.py")

    if not os.path.exists(bot_path):
        print(f"❌ Error: bot_cli.py not found at {bot_path}")
        return

    os.chmod(bot_path, 0o755)

    # Determine Termux bin paths
    bin_targets = []

    # Check Termux bin directory
    termux_bin = "/data/data/com.termux/files/usr/bin"
    if os.path.exists(termux_bin):
        bin_targets.append(os.path.join(termux_bin, "bot"))

    # Check ~/.local/bin or /usr/local/bin
    local_bin = os.path.expanduser("~/.local/bin")
    os.makedirs(local_bin, exist_ok=True)
    bin_targets.append(os.path.join(local_bin, "bot"))

    success = False
    for target in bin_targets:
        try:
            target_dir = os.path.dirname(target)
            os.makedirs(target_dir, exist_ok=True)
            if os.path.islink(target) or os.path.exists(target):
                os.remove(target)
            os.symlink(bot_path, target)
            print(f"✅ Successfully installed global 'bot' shortcut to: {target}")
            success = True
        except Exception as e:
            print(f"  (Could not install to {target}: {e})")

    # Add alias / PATH entry to ~/.bashrc and ~/.zshrc
    for rc_file in [os.path.expanduser("~/.bashrc"), os.path.expanduser("~/.zshrc")]:
        try:
            with open(rc_file, "a") as f:
                f.write(f"\nalias bot='python3 {bot_path}'\n")
            print(f"✅ Added 'bot' alias to {rc_file}")
            success = True
        except Exception:
            pass

    if success:
        print("\n✨ Setup complete! Restart your Termux session or run:")
        print("   source ~/.bashrc")
        print("   bot start")
        print("   bot status")
        print("   bot stop")
    else:
        print("❌ Could not configure shortcut automatically. Please run with python3.")

if __name__ == "__main__":
    main()
