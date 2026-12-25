"""Install and verify the unmodified public PLL_V02p2 integration views."""
from pathlib import Path
import argparse
import hashlib
import os
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
COMMIT = "ada5bed6c7997c6737af173830a23ab1b43caf19"
REPO = "openecos-projects/ics55_ecos_pll"
MODEL = "verilog/PLL_TOP.behavioral.v"
MANIFEST = ROOT / "integration/technology/cx55/pll.sha256"
FILES = {name: sha for sha, name in (line.split() for line in MANIFEST.read_text().splitlines())}


def timing_profile():
    """Constrain CKOUT1 to a frequency selectable by the pins and UART."""
    spec = os.getenv("PLL_TIMING", "32,0,3")
    if spec == "bp":
        return {"bp": True, "hz": 25000000}
    try:
        n, select, od = map(int, spec.split(","))
        vco = 25 * n * (1 + select)
        if (select in (0, 1) and od in range(4) and n >= 17 and 500 <= vco <= 1200
                and vco in range(100 << od, 401 << od, 50 << od)):
            return {"bp": False, "n": n, "select": select, "od": od,
                    "hz": (vco >> od) * 1000000}
    except ValueError:
        pass
    raise ValueError("PLL_TIMING must be bp or a valid N,SELECT,OD tuple for 100..400 MHz in 50 MHz steps")


def verify(directory, views=None):
    for name in (FILES if views is None else views):
        expected = FILES[name]
        path = directory / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"missing or mismatched PLL_V02p2 view {path}, see make pll-setup")
    return directory


def install(directory):
    directory.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory.parent) as tmp:
        archive = Path(tmp) / "pll.tar.gz"
        views = Path(tmp) / "views"
        subprocess.run(["curl", "-fsSL", "--retry", "3", "--max-time", "90",
                        f"https://codeload.github.com/{REPO}/tar.gz/{COMMIT}",
                        "-o", str(archive)], check=True)
        with tarfile.open(archive, "r:gz") as tar:
            for name in FILES:
                entry = tar.getmember(f"ics55_ecos_pll-{COMMIT}/{name}")
                if not entry.isfile():
                    raise ValueError(f"invalid PLL archive member {name}")
                (views / name).parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(entry) as src, (views / name).open("xb") as dst:
                    shutil.copyfileobj(src, dst)
        verify(views).rename(directory)


def source():
    return Path(os.getenv("ICS55_PLL_ROOT", ROOT / ".local/ics55_ecos_pll")).resolve()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    try:
        if args.install and not source().exists():
            install(source())
        print(f"PLL_V02p2 {COMMIT} verified at {verify(source())}")
    except (ValueError, OSError, tarfile.TarError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"error: {error}\n")
