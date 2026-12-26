from datasets import load_dataset

name = "naazimsnh02/medocr-vision-dataset"
data = load_dataset(name, cache_dir="/home/ubuntu/ease-health-work/hf-cache")
print(data)
for split in data:
    row = data[split][0]
    print(split, len(data[split]), row["image"].size, str(row["text"])[:240])
