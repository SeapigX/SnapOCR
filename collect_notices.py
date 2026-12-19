"""Copy local license files beside the Windows build. No packages are downloaded."""

import importlib.metadata as md
import shutil
import sys
from pathlib import Path

out = Path("dist/SnapOCR")
for name in ["LICENSE", "THIRD_PARTY.md"]:
    shutil.copy2(name, out)
licenses = out / "licenses"
licenses.mkdir(exist_ok=True)
shutil.copytree("licenses", licenses, dirs_exist_ok=True)
for dist in md.distributions():
    for f in dist.files or []:
        if (
            f.name.lower().startswith(
                ("license", "copying", "notice", "thirdpartynotices")
            )
            and not f.is_absolute()
            and ".." not in f.parts
        ):
            dst = licenses / dist.name / f
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dist.locate_file(f), dst)
shutil.copy2(Path(sys.base_prefix) / "LICENSE.txt", licenses / "Python.txt")
