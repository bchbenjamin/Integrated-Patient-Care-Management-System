#!/bin/sh
set -e
if [ -z "$LOCAL_LLM_ENABLED" ]; then LOCAL_LLM_ENABLED=false; fi
if [ -z "$LOCAL_LLM_REQUIRED" ]; then LOCAL_LLM_REQUIRED=false; fi
if [ "$LOCAL_LLM_ENABLED" != "1" ] && [ "$LOCAL_LLM_ENABLED" != "true" ] && [ "$LOCAL_LLM_ENABLED" != "yes" ]; then
  if [ "$LOCAL_LLM_REQUIRED" = "1" ] || [ "$LOCAL_LLM_REQUIRED" = "true" ] || [ "$LOCAL_LLM_REQUIRED" = "yes" ]; then
    echo "LOCAL_LLM_REQUIRED=true requires LOCAL_LLM_ENABLED=true." >&2
    exit 1
  fi
  echo "Local LLM disabled; skipping model download and llama.cpp startup."
else
  if ! python -c 'import llama_cpp' >/dev/null 2>&1; then
    if [ "$LOCAL_LLM_REQUIRED" = "1" ] || [ "$LOCAL_LLM_REQUIRED" = "true" ] || [ "$LOCAL_LLM_REQUIRED" = "yes" ]; then
      echo "Local LLM is required but the optional llama.cpp runtime is not installed." >&2
      exit 1
    fi
    echo "Local LLM requested but optional llama.cpp runtime is not installed; skipping."
  else
    if [ -z "$LOCAL_LLM_MODEL_PATH" ]; then LOCAL_LLM_MODEL_PATH=/models/ease-health-llm.gguf; fi
    if [ -z "$LOCAL_LLM_PORT" ]; then LOCAL_LLM_PORT=8080; fi
    if [ -z "$LOCAL_LLM_MODEL" ]; then LOCAL_LLM_MODEL=local-model; fi
    if [ -z "$LLM_CONTEXT_SIZE" ]; then LLM_CONTEXT_SIZE=2048; fi
    if [ -z "$LLM_THREADS" ]; then LLM_THREADS=2; fi
    if [ -z "$LLM_BATCH_SIZE" ]; then LLM_BATCH_SIZE=128; fi
    if [ -z "$LLM_STARTUP_TIMEOUT" ]; then LLM_STARTUP_TIMEOUT=180; fi
    if ! python -m app.services.model_artifacts; then
      if [ "$LOCAL_LLM_REQUIRED" = "1" ] || [ "$LOCAL_LLM_REQUIRED" = "true" ] || [ "$LOCAL_LLM_REQUIRED" = "yes" ]; then
        echo "Required model artifact bootstrap failed." >&2
        exit 1
      fi
      echo "Model artifact bootstrap failed; local inference may be unavailable." >&2
    fi
    if [ -f "$LOCAL_LLM_MODEL_PATH" ]; then
      echo "Starting local llama.cpp server from $LOCAL_LLM_MODEL_PATH"
      python -m llama_cpp.server --model "$LOCAL_LLM_MODEL_PATH" --model_alias "$LOCAL_LLM_MODEL" --host 127.0.0.1 --port "$LOCAL_LLM_PORT" --n_ctx "$LLM_CONTEXT_SIZE" --n_threads "$LLM_THREADS" --n_batch "$LLM_BATCH_SIZE" --n_gpu_layers 0 --use_mlock false >/tmp/llama-server.log 2>&1 &
      LLM_PID=$!
      echo "$LLM_PID" >/tmp/llama-server.pid
      python - "$LOCAL_LLM_PORT" "$LOCAL_LLM_REQUIRED" "$LLM_STARTUP_TIMEOUT" <<'PY'
import sys, time, urllib.request
port, required, timeout = sys.argv[1], sys.argv[2].lower() in {"1", "true", "yes"}, int(sys.argv[3])
for _ in range(timeout):
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/models", timeout=1).read()
        print("Local LLM is ready.")
        break
    except Exception:
        time.sleep(1)
else:
    print("Local LLM did not become ready; inspect /tmp/llama-server.log.", file=sys.stderr)
    if required:
        sys.exit(1)
PY
    else
      if [ "$LOCAL_LLM_REQUIRED" = "1" ] || [ "$LOCAL_LLM_REQUIRED" = "true" ] || [ "$LOCAL_LLM_REQUIRED" = "yes" ]; then
        echo "Required local model missing at $LOCAL_LLM_MODEL_PATH" >&2
        exit 1
      fi
      echo "No local model at $LOCAL_LLM_MODEL_PATH; application will start without local inference." >&2
    fi
  fi
fi
exec "$@"
