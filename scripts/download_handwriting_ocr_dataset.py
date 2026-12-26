from huggingface_hub import snapshot_download

path = snapshot_download(
    repo_id="Vishnu1186/handwriting-ocr",
    repo_type="dataset",
    local_dir="/home/ubuntu/ease-health-work/training-data/doctor-prescription-bd",
    allow_patterns=["README.md", "data/train.lance/**", "data/validation.lance/**", "data/test.lance/**"],
)
print(path)
