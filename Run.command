#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
echo "Shramii | Mock repair visits"
if [ ! -x .venv/bin/python ]; then
  for exe in python3.12 python3.13 python3.11 python3; do
    if command -v "$exe" >/dev/null && "$exe" -c 'import sys; assert sys.version_info >= (3,11)' 2>/dev/null; then
      "$exe" -m venv .venv
      break
    fi
  done
fi
if [ ! -x .venv/bin/python ]; then echo "Install Python 3.11 or newer first."; exit 1; fi
source .venv/bin/activate
if [ ! -f .venv/installed ] || [ requirements.txt -nt .venv/installed ]; then
  python -m pip install -r requirements.txt
  touch .venv/installed
fi
echo "1  Try the browser simulator and run offline tests"
echo "2  Start Docker databases, verify both stores and run the day"
echo "3  Create two public LangSmith links using mock calls"
echo "4  Try the local Ollama model in the simulator"
read -r -p "Choose an option [1]: " choice
case "${choice:-1}" in
  1) python -m pytest -q; python -m agent web ;;
  2) if ! docker info >/dev/null 2>&1; then
       echo "Starting Docker Desktop..."
       open -a Docker
       for i in {1..90}; do docker info >/dev/null 2>&1 && break; sleep 2; done
     fi
     docker compose up -d --wait
     RUN_DATABASE_TESTS=1 python -m pytest -q
     python -m agent day --db
     echo "See runtime/database.json. To stop services run docker compose down." ;;
  3) echo "These two synthetic traces will be visible to anyone with their links."
     python -m agent traces --share ;;
  4) if ! curl -sf http://127.0.0.1:11434/api/tags >/dev/null; then
       open -a Ollama
       for i in {1..30}; do curl -sf http://127.0.0.1:11434/api/tags >/dev/null && break; sleep 1; done
     fi
     ollama show qwen2.5:3b >/dev/null || { echo "Install the model using ollama pull qwen2.5:3b"; exit 1; }
     python -m agent web --ollama ;;
  *) echo "Unknown option."; exit 1 ;;
esac
