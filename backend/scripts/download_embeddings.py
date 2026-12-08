"""Install the pinned MiniLM artifacts locally without an API credential."""

import hashlib
import os
from pathlib import Path
from urllib.request import urlopen

MODEL_REPO = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
FILES = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "onnx/model_quint8_avx2.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
}
DEFAULT_DIRECTORY = Path(__file__).resolve().parents[1] / ".models" / "minilm"

if __name__ == "__main__":
    directory = Path(os.environ.get("COMPLIANCEIQ_MODEL_DIR", DEFAULT_DIRECTORY))
    directory.mkdir(parents=True, exist_ok=True)
    for source, expected in FILES.items():
        destination = directory / Path(source).name
        if destination.exists():
            with destination.open("rb") as file:
                if hashlib.file_digest(file, "sha256").hexdigest() == expected:
                    print(f"Verified {destination.name}")
                    continue
        temporary = destination.with_suffix(".download")
        digest = hashlib.sha256()
        with (
            urlopen(
                f"https://huggingface.co/{MODEL_REPO}/resolve/{REVISION}/{source}?download=true",
                timeout=90,
            ) as response,
            temporary.open("wb") as file,
        ):
            while block := response.read(1024 * 1024):
                digest.update(block)
                file.write(block)
        if digest.hexdigest() != expected:
            temporary.unlink()
            raise SystemExit(f"Failed checksum verification for {destination.name}")
        temporary.replace(destination)
        print(f"Installed {destination.name} ({destination.stat().st_size:,} bytes)")
