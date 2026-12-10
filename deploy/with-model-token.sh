#!/bin/sh
set -eu
NOVABANK_OLLAMA_TOKEN=$(cat /run/model-auth/token)
test -n "$NOVABANK_OLLAMA_TOKEN"
export NOVABANK_OLLAMA_TOKEN
exec "$@"
