"""Audit the local compiled archive; never publishes."""
import json, re, sys, zipfile
from pathlib import Path
archive=Path(sys.argv[1])
with zipfile.ZipFile(archive) as package:
    names=package.namelist()
    forbidden=[n for n in names if re.search(r"(^|/)(tests|evidence|qa|spec|automation)/|parity-.*\.json$|/(check_|diagnose_|benchmark_|test_).*\.py$",n)]
    personal=[]
    for name in names:
        data=package.read(name)
        # Emscripten virtual filesystem defaults are not a personal machine path.
        if name.startswith("ui/vendor/"): data=data.replace(b"/home/web_user",b"/virtual/web_user")
        if re.search(rb"C:[\\/]+Users[\\/]|/Users/|/home/",data,re.I): personal.append(name)
    result=dict(files=len(names),bytes=archive.stat().st_size,development_files=forbidden,personal_paths=personal)
    print(json.dumps(result))
    assert not forbidden and not personal, result
