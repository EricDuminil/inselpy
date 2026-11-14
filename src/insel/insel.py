import os
import platform
import re
import shutil
from pathlib import Path
from typing import ClassVar

# Models can return:
#  1
#  [1]
#  [[1,2],[3,4]]
#  [1,[2,3],4]
Parameter = float | str

# logging.basicConfig(level=logging.WARNING)


def get_config() -> dict[str, str | Path]:
    system = platform.system().lower()

    default_configs = {
        "linux": {"dirname": "/usr/local/insel/", "command": "insel", "plot_path": Path.home() / ".insel_8_3" / "tmp"},
        "windows": {
            "dirname": Path(os.getenv("PROGRAMFILES", "")) / "insel",
            "plot_path": Path(os.getenv("APPDATA", "")) / "INSEL_8_3" / "tmp",
            "command": "insel.exe",
        },
        "darwin": {"dirname": "/usr/local/insel/", "command": "insel", "plot_path": Path.home() / ".insel_8_3" / "tmp"},
    }

    return default_configs[system]


class Insel:
    """Utility class, containing config, warnings and outputs"""

    calls: int = 0
    config = get_config()
    dirname: Path = Path(os.environ.get("INSEL_HOME", config["dirname"]))
    plot_path: Path = config["plot_path"]
    command = config["command"]
    if shutil.which(command) is None:
        # If insel is not in PATH, use absolute path.
        command = dirname / command
    extension = ".insel"
    normal_run_pattern = re.compile(r"Running insel [\d\w \.\-]+ \.\.\.\s+([^\*]*)Normal end of run", re.IGNORECASE | re.DOTALL)
    warning_pattern = re.compile(r"^[EFW]\d{5}.*?$", re.MULTILINE)
    ignore_pattern = re.compile(r"^Writing parameters to file|Another example of ignored line", re.IGNORECASE)
    # Contains warnings during last execution. Might be convenient for testing. Not thread-safe!
    last_warnings: ClassVar[list[str]] = []
    last_raw_output: str | None = None
