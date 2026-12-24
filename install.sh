#!/usr/bin/env bash
# Install Exshoutify on Termux without replacing or modifying system Python packages.
set -euo pipefail

if [[ -z "${PREFIX:-}" ]] || ! command -v pkg >/dev/null 2>&1; then
    echo "This installer is for Termux. On desktop Linux/macOS, install FFmpeg and run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
    exit 1
fi

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${PREFIX}/bin"

printf '[*] Updating Termux package lists...\n'
pkg update -y
printf '[*] Installing Python, FFmpeg, and Git...\n'
pkg install -y python ffmpeg git

if ! command -v ffmpeg >/dev/null 2>&1; then
    echo "FFmpeg installation failed or is not on PATH." >&2
    exit 1
fi

printf '[*] Creating/updating the project virtual environment...\n'
python3 -m venv "${PROJECT_DIR}/.venv"
"${PROJECT_DIR}/.venv/bin/python" -m pip install --upgrade pip
"${PROJECT_DIR}/.venv/bin/python" -m pip install -r "${PROJECT_DIR}/requirements.txt"

mkdir -p "${BIN_DIR}"
cat > "${BIN_DIR}/exshoutify" <<EOF
#!/usr/bin/env bash
exec "${PROJECT_DIR}/.venv/bin/python" "${PROJECT_DIR}/main.py" "\$@"
EOF
chmod +x "${BIN_DIR}/exshoutify"

printf '[*] Verifying the command...\n'
"${BIN_DIR}/exshoutify" --help >/dev/null
"${BIN_DIR}/exshoutify" --check

cat <<EOF

Exshoutify is installed.
  Command: ${BIN_DIR}/exshoutify
  Downloads: ~/Music/Downloads (or ~/Music/Organized with --organize)
  Logs: ~/.exshoutify/logs/exshoutify.log

Try: exshoutify --dry-run 'https://youtu.be/dQw4w9WgXcQ'
EOF
