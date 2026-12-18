"""Build the Lambda folder build/lambda/ without Docker: Linux (manylinux x86_64, py3.12) wheels + app code.

    python -m scripts.build_lambda

Ships: src/, web/, data/{network,aliases,staleness}.json, data/advisories/*.json, and the extraction
cache (out/extract/cache -> extract_cache/) so already-extracted advisories cost nothing when re-drafted.
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "lambda"
DEPS = ["anthropic[bedrock]", "pydantic>=2"]


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--target", str(OUT),
                    "--platform", "manylinux2014_x86_64", "--implementation", "cp", "--python-version", "3.12",
                    "--only-binary=:all:", *DEPS], check=True)
    # boto3/botocore are in the Lambda runtime; keeping the pinned copies avoids version surprises.
    shutil.copytree(ROOT / "src", OUT / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "web", OUT / "web")
    (OUT / "data" / "advisories").mkdir(parents=True)
    for name in ("network.json", "aliases.json", "staleness.json"):
        shutil.copy(ROOT / "data" / name, OUT / "data" / name)
    for p in (ROOT / "data" / "advisories").glob("*.json"):
        shutil.copy(p, OUT / "data" / "advisories" / p.name)
    cache = ROOT / "out" / "extract" / "cache"
    if cache.exists():
        shutil.copytree(cache, OUT / "extract_cache")
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"built {OUT} ({size / 1e6:.1f} MB unzipped)")


if __name__ == "__main__":
    main()
