import os
import time
import unittest
from pathlib import Path

import insel

from .constants import IS_WINDOWS, SCRIPT_DIR
from .custom_assertions import CustomAssertions

os.chdir(SCRIPT_DIR)


class TestBasicPlots(CustomAssertions):
    def test_plot_sin(self):
        png_output = Path('plots/sine.png')
        png_output.unlink(missing_ok=True)
        insel.plot('plots/sine', x_max=720)
        self.assertTrue(png_output.exists(), f"{png_output} should have been written")

    def test_double_plot(self):
        data_file_1 = insel.Insel.plot_path / 'insel.gpl'
        data_file_2 = insel.Insel.plot_path / 'insel2.gpl'
        data_file_1.unlink(missing_ok=True)
        data_file_2.unlink(missing_ok=True)
        txt_output = Path('plots/sorted_sine_and_cosine.txt')
        txt_output.unlink(missing_ok=True)
        insel.plot('plots/double_plot')
        self.assertTrue(txt_output.exists(), f"{txt_output} should have been written")
        self.assertTrue(data_file_1.exists(), f"{data_file_1} should have been written")
        self.assertTrue(data_file_2.exists(), f"{data_file_2} should have been written")

    @unittest.skipIf(IS_WINDOWS, "WinExec neither waits for gnuplot nor captures its output")
    def test_plots_run_in_parallel_and_show_gnuplot_output(self):
        start = time.monotonic()
        raw = insel.raw_run('templates/plots/parallel_plots.insel')
        elapsed = time.monotonic() - start
        self.assertLess(elapsed, 3.5, "Each script pauses 2s, they shouldn't run one after the other")
        before_end = raw.split("Normal end of run")[0]
        self.assertEqual(before_end.count("Plot finished"), 2, raw)
