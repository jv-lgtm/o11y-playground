#!/usr/bin/env bash
# Serve grafanalabs/o11y-1-flash (GGUF, Q8_0 ~29 GB) with llama.cpp on the HOST
# (Docker on macOS cannot use the GPU). Needs: brew install llama.cpp
# Exposes an OpenAI-compatible API at http://localhost:8080/v1
# NOTE: the model card only tested CUDA (96 GB GPU); Metal is untested.
# Reduce CTX if you run out of memory.
set -euo pipefail
CTX=${CTX:-32768}
exec llama-server -hf grafanalabs/o11y-1-flash-gguf:Q8_0 --no-mmproj \
  --jinja -ngl 999 -fa on -c "$CTX" --port 8080
