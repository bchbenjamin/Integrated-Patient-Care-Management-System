from huggingface_hub import hf_hub_download

path = hf_hub_download(
    repo_id="bartowski/Qwen2.5-1.5B-Instruct-GGUF",
    filename="Qwen2.5-1.5B-Instruct-Q4_K_M.gguf",
    repo_type="model",
    local_dir="/home/ubuntu/ease-health-work/models",
)
print(path)
