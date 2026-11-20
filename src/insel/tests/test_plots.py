import os
import time
import unittest
from pathlib import Path

import insel

from .constants import IS_WINDOWS, SCRIPT_DIR
from .custom_assertions import CustomAssertions

os.chdir(SCRIPT_DIR)


def wait_for_content(path: Path, timeout: float = 10) -> str:
    """On Windows, INSEL doesn't wait for gnuplot (WinExec)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists() and path.read_text().strip():
            return path.read_text()
        time.sleep(0.1)
    raise AssertionError(f"{path} hasn't been written by gnuplot")


class TestBasicPlots(CustomAssertions):
    def test_plot_sin(self):
        png_output = Path("plots/sine.png")
        png_output.unlink(missing_ok=True)
        insel.plot("plots/sine", x_max=720)
        self.assertTrue(png_output.exists(), f"{png_output} should have been written")

    def test_double_plot(self):
        data_file_1 = insel.Insel.plot_path / "insel.gpl"
        data_file_2 = insel.Insel.plot_path / "insel2.gpl"
        data_file_1.unlink(missing_ok=True)
        data_file_2.unlink(missing_ok=True)
        txt_output = Path("plots/sorted_sine_and_cosine.txt")
        txt_output.unlink(missing_ok=True)
        insel.plot("plots/double_plot")
        self.assertTrue(txt_output.exists(), f"{txt_output} should have been written")
        self.assertTrue(data_file_1.exists(), f"{data_file_1} should have been written")
        self.assertTrue(data_file_2.exists(), f"{data_file_2} should have been written")

    @unittest.skipIf(IS_WINDOWS, "WinExec neither waits for gnuplot nor captures its output")
    def test_plots_run_in_parallel_and_show_gnuplot_output(self):
        start = time.monotonic()
        raw = insel.raw_run("templates/plots/parallel_plots.insel")
        elapsed = time.monotonic() - start
        self.assertLess(elapsed, 3.5, "Each script pauses 2s, they shouldn't run one after the other")
        before_end = raw.split("Normal end of run")[0]
        self.assertEqual(before_end.count("Plot finished"), 2, raw)

    @unittest.skipIf(IS_WINDOWS, "wgnuplot needs a display, which the WINE test container doesn't have")
    def test_plot_blocks_pass_their_data_file_to_gnuplot(self):
        reports = [insel.Insel.plot_path / f"insel{suffix}.gpl.txt" for suffix in ("", "2")]
        for report in reports:
            report.unlink(missing_ok=True)
        insel.raw_run("templates/plots/plot_arg1.insel")
        maxima = sorted(float(wait_for_content(report)) for report in reports)
        self.assertEqual(maxima, [30, 300])
