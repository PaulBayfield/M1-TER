#!/bin/sh
set -e

ollama serve &
SERVE_PID=$!

echo "Waiting for Ollama to start..."
until ollama list > /dev/null 2>&1; do
    sleep 2
done
echo "Ollama ready."

MODEL="${OLLAMA_MODEL:-mistral-nemo}"
if ollama list | grep -q "^${MODEL}"; then
    echo "Model '${MODEL}' already present."
else
    echo "Pulling model '${MODEL}' (first launch, may take several minutes)..."
    ollama pull "${MODEL}"
    echo "Model '${MODEL}' ready."
fi

wait $SERVE_PID
