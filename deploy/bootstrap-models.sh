#!/bin/sh
set -eu

if [ "$LLM_PROVIDER" = mock ]; then
    echo "Mock mode selected. No model weights are needed."
    exit 0
fi

# Populate the volume before the isolated runtime starts. The temporary daemon
# accepts only loopback traffic in this one-shot provisioning container.
ollama serve >/dev/null 2>&1 &
daemon=$!
trap 'kill "$daemon" 2>/dev/null || true' EXIT
tries=0
until ollama list >/dev/null 2>&1; do
    tries=$((tries + 1))
    [ "$tries" -lt 60 ] || exit 1
    sleep 1
done

for model in "$OLLAMA_MODEL" "$GUARD_MODEL" "$EMBEDDING_MODEL" "$QUARANTINED_LLM_MODEL" "${DOCUMENT_READER_MODEL:-llama3.2:3b}"; do
    if ! ollama show "$model" >/dev/null 2>&1; then
        printf 'Downloading %s to the Ollama volume.\n' "$model"
        ollama pull "$model"
    fi
done
