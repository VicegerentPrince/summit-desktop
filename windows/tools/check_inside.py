"""Run by check_package.ps1 inside the installed package: writes a value to each registry key and a file to each place
in JOB (JSON), around Summit's own guard, so that the script can look from outside at what Windows let through."""
import json
import sys
import winreg

job, done = sys.argv[1:3]
with open(job, encoding="utf-8-sig") as f:
    places = json.load(f)
try:
    for key in places["keys"]:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "SummitCheck", 0, winreg.REG_SZ, "inside")
    for path in places["files"]:
        with open(path, "w") as f:
            f.write("inside")
    answer = "all written"
except OSError as e:
    answer = repr(e)
with open(done, "w") as f:
    f.write(answer)
