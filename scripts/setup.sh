#!/usr/bin/env bash
# Downloads everything that is not in this folder: llama.cpp, Stockfish and four small models (about 9 GB).
# Safe to run again: finished files are skipped and half-finished ones resume.
set -euo pipefail
HOME_DIR=${JEV_VS_SLM_HOME:-$HOME/.local/share/jev-vs-slm}
LLAMA=b13740
STOCKFISH=sf_19
mkdir -p "$HOME_DIR/bin/llama" "$HOME_DIR/bin/stockfish" "$HOME_DIR/models"

fetch() { # url file sha256
  [ -f "$2" ] && return
  curl -fL --retry 5 -C - -o "$2.part" "$1"
  if ! echo "$3  $2.part" | sha256sum --check --quiet; then
    echo "$(basename "$2") is not the file this project was tested with. Delete $2.part and try again." >&2
    exit 1
  fi
  mv "$2.part" "$2"
}

if [ ! -x "$HOME_DIR/bin/llama/llama-server" ]; then
  fetch "https://github.com/ggml-org/llama.cpp/releases/download/$LLAMA/llama-$LLAMA-bin-ubuntu-vulkan-x64.tar.gz" "$HOME_DIR/bin/llama.tar.gz" \
    8fcd525d31f54f3ce8b686b6f2eb41a590e96902484d721d8f86f6f0fa712a13
  tar xzf "$HOME_DIR/bin/llama.tar.gz" -C "$HOME_DIR/bin/llama" --strip-components=1
fi
if [ ! -x "$HOME_DIR/bin/stockfish-bin" ]; then
  fetch "https://github.com/official-stockfish/Stockfish/releases/download/$STOCKFISH/stockfish-linux-x86-64-universal.tar.gz" "$HOME_DIR/bin/stockfish.tar.gz" \
    9defc0d4e55d49c65a6d042f3e571a39fcea499ade6dbe741b53b8c65e03611f
  tar xzf "$HOME_DIR/bin/stockfish.tar.gz" -C "$HOME_DIR/bin/stockfish"
  ln -sfn "$(find "$HOME_DIR/bin/stockfish" -type f -perm -u+x | head -1)" "$HOME_DIR/bin/stockfish-bin"
fi

HF=https://huggingface.co
fetch "$HF/LiquidAI/LFM3-1.7B-GGUF/resolve/main/LFM3-1.7B-Q4_K_M.gguf" "$HOME_DIR/models/LFM3-1.7B-Q4_K_M.gguf" \
  3793e1e6e2266919d6e015287221b41100175a98eddaba92e111aed3b05c93c4
fetch "$HF/bartowski/Llama-3.2-3B-Instruct-GGUF/resolve/main/Llama-3.2-3B-Instruct-Q4_K_M.gguf" "$HOME_DIR/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf" \
  6c1a2b41161032677be168d354123594c0e6e67d2b9227c84f296ad037c728ff
fetch "$HF/unsloth/Qwen3.5-4B-GGUF/resolve/main/Qwen3.5-4B-Q4_K_M.gguf" "$HOME_DIR/models/Qwen3.5-4B-Q4_K_M.gguf" \
  00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4
fetch "$HF/unsloth/gemma-4-E2B-it-GGUF/resolve/main/gemma-4-E2B-it-Q4_K_M.gguf" "$HOME_DIR/models/gemma-4-E2B-it-Q4_K_M.gguf" \
  740185b21d22ceb83a11c3aa62ad5842ef32c70f6096d756bbee85a1e4ec34b8
echo "Ready in $HOME_DIR"
