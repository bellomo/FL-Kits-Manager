"""Whether the game is running: the app asks before it writes into the game folder while it runs."""

import subprocess

GAME_EXE = "FL_2027.exe"


def game_running(exe: str = GAME_EXE, run=subprocess.run) -> bool | None:
    """True or False from the Windows task list; None when the task list cannot be read"""
    try:
        out = run(
            ["tasklist", "/FI", f"IMAGENAME eq {exe}", "/NH", "/FO", "CSV"],
            capture_output=True,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    # bytes: the message for no program is in the language of Windows, in the console's characters
    return f'"{exe.lower()}"'.encode() in out.stdout.lower()
