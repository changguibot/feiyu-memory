"""Stage only the AstrBot adapter and its Python dependencies for manual installation."""
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "dist" / "memory"
MODULES = (
    "__init__.py", "core.py", "associative.py", "hybrid.py", "qq.py",
    "reflection.py", "social.py",
)


def build(target=OUTPUT):
    target = Path(target)
    if target.exists():
        raise FileExistsError(f"保留已有 {target}，请指定其他输出目录。")
    files = {ROOT / "qq_adapter" / name: target / name for name in ("main.py", "metadata.yaml")}
    files.update({ROOT / "memorynet" / name: target / "memorynet" / name for name in MODULES})
    if (ROOT / "LICENSE").is_file():
        files[ROOT / "LICENSE"] = target / "LICENSE"
    for source in files:
        if source.is_symlink() or not source.is_file():
            raise FileNotFoundError(source)
    target.mkdir(exist_ok=False, parents=True)
    (target / "memorynet").mkdir()
    for source, destination in files.items():
        copyfile(source, destination)
    print(f"插件文件已生成在 {target}。未改动 AstrBot。")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    build(parser.parse_args().output)
