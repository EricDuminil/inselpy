import logging
import subprocess
from pathlib import Path

from .insel import Insel
from .insel_error import InselError

logger = logging.getLogger(__name__)

Row = list[float]
Table = list[float | Row]


class Model:
    """Abstract class

    describes a runnable INSEL model. Its content can be generated dynamically,
    read from a file, or modified from a template."""

    def __init__(self) -> None:
        self.warnings: list[str] = []
        Insel.last_raw_output = None
        Insel.last_warnings = self.warnings
        self.timeout: int | None = None
        self.path: Path
        self.name: str

    def run(self) -> float | Row | Table:
        raw = self.raw_results()
        Insel.last_raw_output = raw
        problem: str
        for problem in Insel.warning_pattern.findall(raw):
            logger.warning("INSEL : %s", problem)
            self.warnings.append(problem)
        match = Insel.normal_run_pattern.search(raw)
        if match:
            output: str = match.group(1)
            table: Table = []
            line: str
            for line in output.split("\n"):
                if Insel.ignore_pattern.match(line):
                    continue
                if line:
                    values: float | Row | None = self.parse_line(line)
                    if values is not None:
                        table.append(values)
            return self.extract(table)
        else:
            line = "#" * 30
            raise InselError(f"Problem with INSEL\n{line}\n{raw}\n{line}\n")

    def parse_line(self, line: str) -> float | Row | None:
        if Insel.warning_pattern.search(line):
            return None
        else:
            values: Row = [float(x) for x in line.split() if x]
            if len(values) == 1:
                return values[0]
            else:
                return values

    def extract(self, table: Table) -> float | Row | Table:
        if len(table) == 1:
            return table[0]
        else:
            return table

    def raw_results(self) -> str:
        Insel.calls += 1
        return subprocess.check_output(
            [Insel.command, self.path],
            shell=False,
            timeout=self.timeout,
        ).decode(errors="replace")
