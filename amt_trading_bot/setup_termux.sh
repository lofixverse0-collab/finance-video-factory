#!/usr/bin/env bash
# Termux One-Click Setup & Shortcut Installer
# Run this from inside the cloned/extracted amt_trading_bot directory in Termux.

echo "========================================================"
echo "🤖 Setting up AMT Trading Bot Fleet in Native Termux..."
echo "========================================================"

# Ensure we are in the directory containing the project
PROJECT_DIR="$(pwd)"
echo "📍 Current Project Directory: $PROJECT_DIR"

if [ ! -f "$PROJECT_DIR/bot_cli.py" ]; then
    echo "❌ Error: Please run this script from inside the amt_trading_bot directory!"
    echo "   Example: cd amt_trading_bot && bash setup_termux.sh"
    exit 1
fi

# Make bot_cli.py executable
chmod +x "$PROJECT_DIR/bot_cli.py"
chmod +x "$PROJECT_DIR/bot" 2>/dev/null || true

# Create ~/.local/bin if not exists
mkdir -p "$HOME/.local/bin"

# Create symlink in ~/.local/bin/bot
ln -sf "$PROJECT_DIR/bot_cli.py" "$HOME/.local/bin/bot"
chmod +x "$HOME/.local/bin/bot"

# Add ~/.local/bin to PATH in ~/.bashrc safely (without syntax errors)
if ! grep -q "\$HOME/.local/bin" "$HOME/.bashrc" 2>/dev/null; then
    echo -e '\nexport PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.bashrc"
    echo "✅ Added ~/.local/bin to PATH in ~/.bashrc"
fi

# Create a clean standalone alias file instead of modifying complex bashrc lines
ALIAS_FILE="$HOME/.bot_alias.sh"
echo "alias bot='python3 $PROJECT_DIR/bot_cli.py'" > "$ALIAS_FILE"

if ! grep -q ".bot_alias.sh" "$HOME/.bashrc" 2>/dev/null; then
    echo -e '\n[ -f "$HOME/.bot_alias.sh" ] && source "$HOME/.bot_alias.sh"' >> "$HOME/.bashrc"
    echo "✅ Linked bot alias cleanly in ~/.bashrc"
fi

echo ""
echo "========================================================"
echo "✨ SETUP SUCCESSFUL!"
echo "========================================================"
echo "To activate your 'bot' command right now, run:"
echo "   source ~/.bashrc"
echo ""
echo "Then use:"
echo "   bot start"
echo "   bot status"
echo "   bot stop"
echo "========================================================"
