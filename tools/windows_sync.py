"""Per-user Windows startup support for dash_sync (no administrator needed)."""

import os
from pathlib import Path
import subprocess


def paths():
    state = Path(os.environ["LOCALAPPDATA"]) / "DevDayTerminal"
    shortcut = (Path(os.environ["APPDATA"]) /
                "Microsoft/Windows/Start Menu/Programs/Startup/Dev Day Terminal Sync.lnk")
    return state, shortcut


def powershell(script, env):
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        env={**os.environ, **env}, capture_output=True, text=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        raise OSError(result.stderr.strip() or result.stdout.strip())


def stop(state):
    powershell(
        "$ErrorActionPreference = 'Stop'; "
        "Get-CimInstance Win32_Process -Filter \"Name = 'pythonw.exe'\" | "
        "Where-Object { $_.CommandLine -and $_.CommandLine.Contains($env:DEV_DAY_LAUNCHER) } | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId }",
        {"DEV_DAY_LAUNCHER": str(state / "sync.pyw")},
    )


def launcher_source(command, environment, state):
    """Embed data as Python literals, never as shell commands."""
    return f'''import os, runpy, sys
from pathlib import Path
import msvcrt
state = Path({str(state)!r})
lock = open(state / 'sync.lock', 'a+b')
lock.seek(0)
try:
    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
except OSError:
    sys.exit(0)
sys.stdout = sys.stderr = open(state / 'dash-sync.log', 'a', encoding='utf-8', buffering=1)
os.environ.update({environment!r})
sys.path[:0] = [p for p in os.environ.get('PYTHONPATH', '').split(os.pathsep) if p]
sys.argv = {command[1:]!r}
print('Starting Dev Day Terminal sync', flush=True)
try:
    runpy.run_path(sys.argv[0], run_name='__main__')
except Exception:
    import traceback
    traceback.print_exc()
    raise
'''


def install(command, codex_binary):
    state, shortcut = paths()
    pythonw = Path(command[0]).with_name("pythonw.exe")
    if not pythonw.is_file():
        raise OSError(f"Windows background Python not found: {pythonw}")
    state.mkdir(parents=True, exist_ok=True)
    shortcut.parent.mkdir(parents=True, exist_ok=True)
    stop(state)
    environment = {key: os.environ[key] for key in ("CODEX_HOME", "PYTHONPATH") if key in os.environ}
    environment.update(CODEX_BIN=codex_binary, PYTHONIOENCODING="utf-8")
    launcher = state / "sync.pyw"
    launcher.write_text(launcher_source(command, environment, state), encoding="utf-8")
    powershell(
        "$ErrorActionPreference = 'Stop'; "
        "$shell = New-Object -ComObject WScript.Shell; "
        "$link = $shell.CreateShortcut($env:DEV_DAY_SHORTCUT); "
        "$link.TargetPath = $env:DEV_DAY_PYTHON; "
        "$link.Arguments = $env:DEV_DAY_ARGS; "
        "$link.WorkingDirectory = $env:DEV_DAY_WORKDIR; "
        "$link.WindowStyle = 7; $link.Save()",
        {"DEV_DAY_SHORTCUT": str(shortcut), "DEV_DAY_PYTHON": str(pythonw),
         "DEV_DAY_ARGS": subprocess.list2cmdline([str(launcher)]),
         "DEV_DAY_WORKDIR": str(state)},
    )
    subprocess.Popen([str(pythonw), str(launcher)], cwd=state,
                     creationflags=subprocess.CREATE_NO_WINDOW,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)
    return shortcut


def uninstall():
    state, shortcut = paths()
    stop(state)
    shortcut.unlink(missing_ok=True)
    (state / "sync.pyw").unlink(missing_ok=True)
    return shortcut
