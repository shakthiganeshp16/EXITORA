"""Copy only the Lambda application and pinned runtime requirements."""
from pathlib import Path
from shutil import copyfile

root = Path(__file__).resolve().parent
backend = root.parent / "backend"
stage = root / ".stage"
sources = [backend / "requirements.txt", *(backend / "app").rglob("*.py")]
expected = {stage / path.relative_to(backend) for path in sources}
if stage.is_symlink() or any(p.is_symlink() or (p.is_file() and p not in expected)
                             for p in stage.rglob("*")):
    raise SystemExit("Unexpected files in .stage. Review and clear this build directory.")
for source in sources:
    dest = stage / source.relative_to(backend)
    dest.parent.mkdir(parents=True, exist_ok=True)
    copyfile(source, dest)
