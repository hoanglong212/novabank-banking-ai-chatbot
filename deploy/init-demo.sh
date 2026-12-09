#!/bin/sh
set -eu

# A private volume is mounted only by the gateway and its two clients.
if [ ! -s /run/model-auth/token ]; then
    (umask 077; head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > /run/model-auth/token.new)
    test "$(wc -c < /run/model-auth/token.new)" -eq 64
    chgrp 10002 /run/model-auth/token.new
    chmod 0440 /run/model-auth/token.new
    mv /run/model-auth/token.new /run/model-auth/token
fi

ollama serve >/dev/null 2>&1 &
daemon=$!
trap 'kill "$daemon" 2>/dev/null || true; wait "$daemon" || true' EXIT
attempt=0
until ollama list >/dev/null 2>&1; do
    attempt=$((attempt + 1))
    [ "$attempt" -lt 60 ] || { echo 'Provisioning daemon did not start.' >&2; exit 1; }
    sleep 1
done
while read -r digest model; do
    manifest="/root/.ollama/models/manifests/registry.ollama.ai/library/${model%:*}/${model#*:}"
    if ! printf '%s  %s\n' "$digest" "$manifest" | sha256sum --status -c - ||
       ! ollama show "$model" >/dev/null 2>&1; then
        ollama pull "$model"
    fi
    printf '%s  %s\n' "$digest" "$manifest" | sha256sum -c -
done < /provision/models.sha256

# Publish the pinned snapshot only after all five files download successfully.
if [ -d /guard/pg2 ]; then
    echo 'Using the previously provisioned Prompt Guard snapshot.'
elif [ -n "${HF_TOKEN:-}" ]; then
    base=https://huggingface.co/meta-llama/Llama-Prompt-Guard-2-86M/resolve/a8ded8e697ce7c355e395a0df51f94adb4a2fd27
    mkdir -p /guard/staging
    for file in config.json tokenizer.json tokenizer_config.json special_tokens_map.json model.safetensors; do
        curl --fail --silent --show-error --location --retry 3 \
            --proto '=https' --proto-redir '=https' \
            -H "Authorization: Bearer $HF_TOKEN" "$base/$file" -o "/guard/staging/$file"
        test -s "/guard/staging/$file"
    done
    chmod 0755 /guard/staging
    chmod 0644 /guard/staging/*
    mv /guard/staging /guard/pg2
else
    echo 'Prompt Guard weights absent. The bank will report scanner availability.'
fi
