import subprocess
import stat
from pathlib import Path


def assemble(source: Path, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)

    subprocess.run(
        ["fasm", str(source), str(destination)],
        check=True
    )

    destination.chmod(
        destination.stat().st_mode | stat.S_IXUSR
    )

    return destination