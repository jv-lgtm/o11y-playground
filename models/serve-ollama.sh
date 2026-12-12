#!/usr/bin/env bash
# Alternative: Ollama (OpenAI-compatible API at http://localhost:11434/v1)
set -euo pipefail
exec ollama run hf.co/grafanalabs/o11y-1-flash-gguf:Q8_0
