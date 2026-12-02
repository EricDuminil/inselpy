import math
import os
import re
import tempfile
from calendar import monthrange
from pathlib import Path

import insel
from insel import Insel, InselError

from .constants import IS_WINDOWS, SCRIPT_DIR
from .custom_assertions import CustomAssertions

os.chdir(SCRIPT_DIR)


class TestBasicTemplates(CustomAssertions):
    def test_a_times_b(self):
        self.assertAlmostEqual(insel.template("a_times_b"), 9, places=6)
        # NOTE: .insel can be included in template_name, but doesn't have to.
        self.assertAlmostEqual(insel.template("a_times_b.insel", a=4), 12, places=6)
        # NOTE: template path can also be absolute.
        self.assertAlmostEqual(
            insel.template(SCRIPT_DIR / "templates" / "a_times_b.insel", a=4, b=5),
            20,
            places=6,
        )

    def test_array_parameter(self):
        self.assertRaisesRegex(AttributeError, "UndefinedValue for 'x'", insel.template, "array_parameters")
        self.assertRaisesRegex(
            AttributeError,
            "'x' should be an array.",
            insel.template,
            "array_parameters",
            x=3,
        )
        self.assertEqual(6, insel.template("array_parameters", x=[1, 2, 3]))
        self.assertEqual(6, insel.template("array_parameters", x={0: 1, 1: 3, 2: 2}))

    def test_disable_every_gnuplot_file(self):
        content = """s 1 PLOT 2.1
p 1 'insel.gnu'
B 2 PLOTP 2.1
P 2 'advanced_plot_11.gnu'
B 3 PLOTPMC
   22.1
P 3
    './my_plot.plot' % Gnuplot file name
B 4 WRITE 2.1
P 4 'not_a_plot.gnu'
"""
        disabled = insel.Template("a_times_b").disable_gnuplot(content)
        empty = insel.Template.empty_gnuplot.as_posix()
        self.assertEqual(3, disabled.count(f"'{empty}'"))
        self.assertIn("'not_a_plot.gnu'", disabled)


class TestTemplatesWithConstants(CustomAssertions):
    def test_tiny_and_huge_constants(self):
        pi = math.pi
        for exponent in [-300, -50, 50, 300]:
            x = pi * 10**exponent
            self.assertAlmostEqual(
                insel.template("constants/one_constant.insel", x=x),
                x,
                delta=x / 10**15,
            )

    def test_vseit_is_a_template(self):
        # A Vseit model should be a template with default values
        self.assertEqual(3, insel.run("templates/constants/x_plus_y.vseit"))
        self.assertEqual(3, insel.template("constants/x_plus_y.vseit"))

    def test_setting_constants_in_vseit(self):
        self.assertEqual(5, insel.template("constants/x_plus_y.vseit", x=2, y=3))
        self.assertEqual(4, insel.template("constants/x_plus_y.vseit", x=2))
        self.assertEqual(4, insel.template("constants/x_plus_y.vseit", y=3))

    def test_constants_stay_on_their_own_line(self):
        content = insel.Template("constants/x_plus_y.vseit", x=5).content()
        self.assertRegex(content, r"(?m)^C x 5\s*\nC y 2\s*\nB 3 CONST")

    def test_setting_string_constants_in_vseit(self):
        self.assertListEqual(
            [95, 134, 182, 232, 279, 314, 332, 291, 223, 153, 102, 84],
            insel.template("constants/string_constant"),
            # Madrid by default. PVGIS-SARAH3, 2005-2023
        )
        self.assertListEqual(
            [340, 305, 246, 181, 135, 109, 110, 147, 198, 264, 320, 347],
            insel.template("constants/string_constant", location_name="Perth"),
            # "PVGIS-ERA5", 2005-2023
        )
        self.assertRaisesRegex(
            InselError,
            "Location not found",
            insel.template,
            "constants/string_constant",
            location_name="NotACity",
        )

    def test_ignore_units_in_defcon(self):
        self.assertAlmostEqual(
            insel.template("constants/ignore_units_in_defcon.vseit"),
            123 + 123.456 + 48.7 + 456.789,
        )
        self.assertAlmostEqual(
            insel.template("constants/ignore_units_in_defcon.vseit", Energy=12),
            123 + 123.456 + 48.7 + 12,
        )

    def test_example_vseit(self):
        # PV in Nurnberg:
        self.compareLists([3842, 3629], insel.template("constants/nurnberg.vseit"), delta=10)
        # PV in Phoenix
        self.compareLists(
            [6510, 6210],
            insel.template(
                "constants/nurnberg.vseit",
                Latitude=33,
                Longitude=-112,
                Tilt=10,
                Timezone=-7,
            ),
            delta=50,
        )

    def test_placeholder_over_constant(self):
        self.assertEqual(
            12,
            insel.template("constants/placeholder_too", placeholder_x=5, placeholder_y=7),
        )
        self.assertEqual(
            12,
            insel.template(
                "constants/placeholder_too",
                placeholder_x=5,
                placeholder_y=7,
                constant_x=0,
                constant_y=0,
            ),
        )
        self.assertEqual(5, insel.template("constants/conflict", x=3, y=5))

    def test_both_placeholder_and_constant(self):
        self.assertEqual(3.7, insel.template("constants/same", x=1.2))


class TestTemplates(CustomAssertions):
    def test_dyndgl_zone_2_starts_at_initial_temperature(self):
        # First step: zone 1 starts at 20 degC, coupled to ambient (20) and zone 2 (16) with tau = 5 h
        zone_1 = insel.template("buildings/dyndgl")[-1]
        self.assertAlmostEqual(zone_1, 20 * math.exp(-0.2) + 0.2 * (20 + 16) / 2, places=4)

    def test_wall_with_short_time_step(self):
        steps = insel.template("buildings/wall_short_step")
        self.assertEqual([t for t, _, _ in steps], [0, 3600, 3601])
        for _, surface, inside in steps:
            self.assertAlmostEqual(surface, 22, places=4)
            self.assertAlmostEqual(inside, 22, places=4)

    def test_wall_position_outside(self):
        steps = insel.template("buildings/wall_short_step", x=1)
        for _, _, outside in steps:
            self.assertNaN(outside)

    def test_pvfit2_ignores_points_before_first_curve(self):
        template = Path("templates/photovoltaic/pvfit2_leading_point.insel").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp) / "pvfit2.insel"
            model.write_text(template.replace("PATH", tmp + os.sep))
            output = insel.raw_run(str(model))
            self.assertIn("W06032", output)
            self.assertTrue((Path(tmp) / "pvfit2.bp").exists())

    def test_pvfit2_linear_regression_of_c0_c1(self):
        # Two I-V curves, Isc = 5 A at 25 degC and 5.5 A at 50 degC, cell area 0.015625 m2, G = 1000 W/m2
        template = Path("templates/photovoltaic/pvfit2_c1.insel").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "iv.dat"
            rows = [(1000, t, v / 10, isc - 2 * (v / 10) ** 2) for t, isc in ((25, 5.0), (50, 5.5)) for v in range(6)]
            data.write_text("\n".join(" ".join(str(x) for x in row) for row in rows) + "\n")
            model = Path(tmp) / "pvfit2.insel"
            model.write_text(template.replace("DATA", str(data)).replace("PATH", tmp + os.sep))
            insel.raw_run(str(model))
            bp = (Path(tmp) / "pvfit2.bp").read_text()
        c0 = float(re.search(r"(\S+) +% Short-circuit current parameter C_0", bp).group(1))
        c1 = float(re.search(r"(\S+) +% Isc temperature coefficient", bp).group(1))
        gf_25, gf_50 = 5.0 / 0.015625 / 1000, 5.5 / 0.015625 / 1000
        expected_c1 = (gf_50 - gf_25) / 25
        self.assertAlmostEqual(c1, expected_c1, delta=1e-6 * expected_c1)
        self.assertAlmostEqual(c0, gf_25 - expected_c1 * 298.15, delta=1e-6)

    def test_onoff_controller_keeps_state_in_dead_band(self):
        rows = insel.template("controllers/onoff")
        self.compareLists([t for t, _ in rows], [25, 15, 25, 35, 25], places=6)
        # Starts off, on below 20 degC, off above 30 degC, state kept in between
        self.assertEqual([m for _, m in rows], [0.5, 2, 2, 0.5, 0.5])

    def test_empty_if(self):
        self.assertEqual(insel.template("empty_if"), [])

    def test_ifelsenan(self):
        odds_as_nans = insel.template("odds_as_nans")
        self.compareLists(odds_as_nans[::2], range(-10, 12, 2))
        for odd in odds_as_nans[1::2]:
            self.assertNaN(odd)

    def test_if(self):
        only_evens = insel.template("remove_odds")
        self.compareLists(only_evens, range(-10, 12, 2))

    def test_mtm_averages(self):
        # Those places used to have wrong averages
        places = [
            "Cambridge",
            "Inuvik",
            "Milagro",
            "Naesgard",
            "Nurnberg",
            "Planes de Montecrist",
        ]
        for place in places:
            self.assertTrue(
                insel.template("weather/check_temperatures", location=place),
                f"Wrong temperatures for {place}",
            )

    def test_gengt_consistency(self):
        deviation = insel.template("weather/gengt_comparison")
        # NOTE: Depending on system, pseudo random values can vary very slightly.
        #       1e-4 really isn't any problem for °C or W/m²
        self.compareLists(deviation, [0, 0], places=4)

    def test_random_streams(self):
        # Check that RAN1 returns the same streams with the same seed, and different streams with different seeds
        all_trues = insel.template("random/check_randoms.vseit")
        self.assertEqual(all_trues, [1] * 7, "Every check should be true for random streams")

    def test_random_and_normal_distribution_consistency(self):
        # Check if the results are the same, even on different architectures
        deviation = insel.template("random/check_random_and_normal_consistency.vseit")
        self.compareLists(deviation, [0, 0], places=4)

        ran_deviation, gasdev_deviation = insel.template("random/check_random_and_normal_consistency.vseit", SEED=4567)
        self.assertNotAlmostEqual(ran_deviation, 0, places=3)
        self.assertNotAlmostEqual(gasdev_deviation, 0, places=3)

    def test_gengt_averages(self):
        irradiance_deviation, temperature_deviation = insel.template("weather/gengt_monthly_averages")
        # NOTE: Trying to get tighter results might lead to some problems in SimStadt
        self.assertAlmostEqual(
            irradiance_deviation,
            0,
            delta=5,
            msg="Irradiance shouldnt vary by more than 5 W/m²",
        )
        self.assertAlmostEqual(
            temperature_deviation,
            0,
            delta=0.05,
            msg="Temperature shouldnt vary by more than 0.1K",
        )

    def test_aligned_screen_block(self):
        # Check that numbers displayed by SCREEN '*' are separated by at least one space
        # and that the decimal separators are aligned one above the other
        matrix = insel.template("expg")
        for i, row in zip(range(-20, 20), matrix):
            power = i / 2
            self.assertAlmostEqual(power, row[0], places=6)
            positive = 10**power
            negative = -(10 ** (-power))
            self.assertAlmostEqual(positive, row[1], delta=positive / 1e6)
            self.assertAlmostEqual(negative, row[2], delta=-negative / 1e6)

        # Run again, this time checking the nicely formatted raw output.
        aligned = insel.raw_run("templates/expg.insel")
        output = [line for line in aligned.splitlines() if "    " in line]
        self.assertTrue(len(output) > 30, "Many lines should be returned.")

        dot_indices = set()
        columns = 5

        def indices(text, char):
            return [i for i, ltr in enumerate(text) if ltr == char]

        for line in output:
            dot_indices.update(indices(line, "."))

        self.assertEqual(
            len(dot_indices),
            columns,
            f"There should be {columns} nicely aligned decimal points",
        )

    def test_updated_coordinates(self):
        v1_results = insel.template(
            "photovoltaic/nurnberg_v1",
            latitude=49.5,
            old_longitude=-11.08,
            old_timezone=23,
        )
        self.assertRegex(Insel.last_raw_output, "0 errors?, 4 warnings?")
        v2_results = insel.template("photovoltaic/nurnberg_v2", latitude=49.5, longitude=11.08, timezone=+1)

        self.compareLists(v1_results, [3842, 3629], delta=10)
        self.compareLists(v2_results, v1_results, places=2)

    def test_cumc(self):
        table = insel.template("conditional/sum")
        for month, (x, y) in zip(range(1, 13), table):
            _, days = monthrange(2021, month)
            self.assertAlmostEqual(month, x)
            self.assertAlmostEqual(days * (days + 1) / 2 * 24, y)

    def test_maxxc(self):
        table = insel.template("conditional/max")
        for month, (x, y) in zip(range(1, 13), table):
            _, days = monthrange(2021, month)
            self.assertAlmostEqual(month, x)
            self.assertAlmostEqual(days, y)

    def test_max_xy(self):
        table = insel.template("stats/max_xy")
        self.compareLists(table, [90, 1])
        self.assertEqual(insel.template("stats/max_xy_c"), [[2020, 31], [2021, 31]])
        table = [v for r in insel.template("stats/max_xy_p") for v in r]
        self.compareLists(table, [90, 1, 360, 0], places=6)

    def test_min_xy(self):
        table = insel.template("stats/min_xy")
        self.compareLists(table, [270, -1])
        self.assertEqual(insel.template("stats/min_xy_c"), [[2020, 29], [2021, 28]])
        table = [v for r in insel.template("stats/min_xy_p") for v in r]
        self.compareLists(table, [0, 0, 270, -1], places=6)

    def test_stdev(self):
        stdevs = dict(insel.template("stats/stdev"))
        self.assertEqual(sorted(stdevs), [2, 10, 46341, 46342, 100_000])
        for n, stdev in stdevs.items():
            with self.subTest(n=n):
                self.assertAlmostEqual(stdev, math.sqrt(n * (n + 1) / 12), delta=1e-6 * n)

    def test_minnc(self):
        table = insel.template("conditional/min")
        for month, (x, y) in zip(range(1, 13), table):
            _, days = monthrange(2021, month)
            self.assertAlmostEqual(month, x)
            self.assertAlmostEqual(-days, y)

    def test_avec(self):
        table = insel.template("conditional/average")
        for month, (x, y) in zip(range(1, 13), table):
            _, days = monthrange(2021, month)
            self.assertAlmostEqual(month, x)
            self.assertAlmostEqual((days + 1) / 2, y)

    def test_parametric_average(self):
        self.assertEqual(1, insel.template("parametric/average"))

    def test_parametric_max(self):
        self.assertEqual(1, insel.template("parametric/max"))

    def test_parametric_min(self):
        self.assertEqual(1, insel.template("parametric/min"))

    def test_polyg(self):
        values = insel.template("mathematics/polyg")
        self.compareLists(values, [1, 1, 5, 4, -2, 0, 2, 4, 4, 4])

    # Temperature coefficients of the legacy Photon modules are unreliable (some are in V/K instead of %/K,
    # pv003305 has 0.028 %/K for I_sc instead of 0.059 %/K), so they are only tested at STC.
    LEGACY_SPR_305 = "'pv003305'"
    SPR_X21_350 = "'SunPower SPR-X21-350-BLK'"

    def test_sunpower_isc(self):
        self.assertRaisesRegex(
            AttributeError, "UndefinedValue", insel.template, "photovoltaic/i_sc"
        )  # Missing pv_module. STC by default
        self.assertIsNone(Insel.last_raw_output)
        spr_isc = insel.template("photovoltaic/i_sc", pv_module="'pv008823'")
        self.assertIsInstance(spr_isc, float)
        self.assertAlmostEqual(spr_isc, 5.87, places=2)
        self.assertAlmostEqual(insel.template("photovoltaic/i_sc", pv_module=self.LEGACY_SPR_305), 5.96, places=2)
        # As saved by older VSEit models
        self.assertAlmostEqual(insel.template("photovoltaic/i_sc", pv_module="'003305'"), 5.96, places=2)

        self.assertAlmostEqual(insel.template("photovoltaic/i_sc", pv_module=self.SPR_X21_350), 6.39, places=2)
        self.assertAlmostEqual(
            insel.template("photovoltaic/i_sc", pv_module=self.SPR_X21_350, temperature=70),
            6.39 * (1 + 0.0347 / 100 * (70 - 25)),
            places=2,
        )

    def test_unknown_pv_module(self):
        self.assertRaisesRegex(
            InselError, "not found in the PV module database", insel.template, "photovoltaic/i_sc", pv_module="'pv999999'"
        )

    SB_5000 = "SMA America: SB50-1SP-US-41 {240V}"

    def test_inverter_database(self):
        # Fitted on the Sandia model: 463.89 W at 500 W DC, 2527.58 W at 2600 W DC
        ac_power, efficiency = insel.template("inverter/database_ac_power", inverter=self.SB_5000, dc_power=500)
        self.assertAlmostEqual(ac_power, 463.89, delta=0.1)
        self.assertAlmostEqual(efficiency, ac_power / 500, places=5)
        ac_power, _ = insel.template("inverter/database_ac_power", inverter=self.SB_5000, dc_power=2600)
        self.assertAlmostEqual(ac_power, 2527.58, delta=0.1)
        # Clipped at the rated AC power
        ac_power, _ = insel.template("inverter/database_ac_power", inverter=self.SB_5000, dc_power=6000)
        self.assertAlmostEqual(ac_power, 5000, places=3)

    def test_legacy_inverter_database(self):
        ac_power, _ = insel.template("inverter/database_ac_power", inverter="iv0618", dc_power=2000)
        self.assertAlmostEqual(ac_power, 1924.91, delta=0.01)
        # As saved by older VSEit models
        ac_power, _ = insel.template("inverter/database_ac_power", inverter="0618", dc_power=2000)
        self.assertAlmostEqual(ac_power, 1924.91, delta=0.01)

    def test_unknown_inverter(self):
        self.assertRaisesRegex(
            InselError, "not found in the inverter database", insel.template, "inverter/database_ac_power", inverter="iv9999"
        )

    def test_sunpower_uoc(self):
        # Missing pv_module. STC by default
        self.assertRaises(AttributeError, insel.template, "photovoltaic/u_oc")
        self.assertAlmostEqual(insel.template("photovoltaic/u_oc", pv_module=self.LEGACY_SPR_305), 64.2, places=2)
        self.assertAlmostEqual(insel.template("photovoltaic/u_oc", pv_module=self.SPR_X21_350), 68.7, places=2)
        # SAM's CEC fit isn't exactly linear in temperature
        self.assertAlmostEqual(
            insel.template("photovoltaic/u_oc", pv_module=self.SPR_X21_350, temperature=70),
            68.7 * (1 - 0.2824 / 100 * (70 - 25)),
            delta=0.1,
        )

    def test_sunpower_mpp(self):
        # Missing pv_module. STC by default
        self.assertRaises(AttributeError, insel.template, "photovoltaic/mpp")
        self.assertAlmostEqual(insel.template("photovoltaic/mpp", pv_module=self.LEGACY_SPR_305), 305, places=0)
        self.assertAlmostEqual(insel.template("photovoltaic/mpp", pv_module=self.SPR_X21_350), 350, delta=1)
        self.assertAlmostEqual(
            insel.template("photovoltaic/mpp", pv_module=self.SPR_X21_350, temperature=70),
            350 * (1 - 0.3306 / 100 * (70 - 25)),
            delta=1,
        )

    def test_write_columns(self):
        """Make sure the columns are written correctly. Not too wide, not too close to each others.
        Even now that inputs are double-precision floats.
        """
        with tempfile.TemporaryDirectory() as tmpdirname:
            dat_file = Path(tmpdirname) / "columns.dat"
            self.assertFalse(dat_file.exists())
            insel.template("io/write_columns", dat_file=dat_file)
            with open(dat_file) as out:
                content = out.readlines()

        self.assertGreater(len(content), 0)
        significant_figures = 7  # If more is needed, a specific format should be used
        for line in content:
            cells = line.split()
            self.assertEqual(
                len(cells),
                5,
                f"Columns should not be too close to each others:\n{line}",
            )
            power, x1, x2, x3, x4 = [float(cell) for cell in cells]
            positive = 10**power
            negative = -(10 ** (-power))
            self.assertAlmostEqual(positive, x1, delta=positive / 10**significant_figures)
            self.assertAlmostEqual(negative, x2, delta=-negative / 10**significant_figures)
            self.assertAlmostEqual(-positive, x3, delta=positive / 10**significant_figures)
            self.assertAlmostEqual(-negative, x4, delta=-negative / 10**significant_figures)

            self.assertLess(len(line), 87, f"Columns should not be too wide:\n{line}")
            # NOTE: expg.dat can be deleted once done

    def test_write_block(self):
        self._run_write_block()
        self._run_write_block(overwrite=0)
        self._run_write_block(overwrite=1)
        self._run_write_block(overwrite=2)

        self._run_write_block(basename="Ñüößç&txt.täxt€", header="#ßeäöütµ§%&²³@°")

        self._run_write_block(basename="with a space.txt")
        self._run_write_block(basename="with_underscore.txt")

        self._run_write_block(fortran_format="(2F10.5)")

        self._run_write_block(header="#Some header here")

    def _run_write_block(self, basename="test.dat", **write_params):
        with tempfile.TemporaryDirectory() as tmpdirname:
            dat_file = Path(tmpdirname) / basename
            self.assertFalse(dat_file.exists())
            model = insel.Template("io/write_params", dat_file=dat_file, **write_params)
            model.run()
            self.assertEqual(model.warnings, [])
            self.assertTrue(
                dat_file.exists(),
                f"'{dat_file.resolve()}' file should have been written.",
            )
            with open(dat_file) as out:
                if write_params.get("header"):
                    next(out)
                content = out.readlines()
                written = [float(line.split()[1]) for line in content]
                self.compareLists(written, [x**2 for x in range(1, 11)], places=5)

    def test_read_relative_file_from_template(self):
        # NOTE: It's often convenient. It will lead to problems if templates/ folder is read-only
        deviation = insel.template("io/read_relative_file.insel")
        self.compareLists(deviation, [0, 0], places=4)

    def test_cannot_read_relative_file_from_temp_folder(self):
        self.assertRaisesRegex(
            InselError,
            "Cannot open file",
            insel.template,
            "io/read_relative_file.insel",
            run_in_templates_folder=False,
        )

    def test_write_block_relative_file_with_long_filename(self):
        """Template file is written in temp folder, in order for INSEL to run
        It means that relative files will be relative to temp folder"""
        dat_file = Path(tempfile.gettempdir(), "a" * 50 + ".txt")
        dat_file.unlink(missing_ok=True)
        insel.template("io/write_params", dat_file=dat_file.name, run_in_templates_folder=False)
        self.assertTrue(dat_file.exists(), f"{dat_file} should have been written")
        dat_file.unlink()

    def test_write_block_fails_if_folder_missing(self):
        filename = r"S:\\missing\\folder.txt" if IS_WINDOWS else "/not/here.txt"
        error_message = rf"(?m)^F05029 Block 00003: Cannot open file: {re.escape(filename)}$"

        self.assertRaisesRegex(
            InselError,
            error_message,
            insel.template,
            "io/write_params",
            dat_file=filename,
        )

    def test_write_block_fails_if_read_only(self):
        with tempfile.TemporaryDirectory() as tmpdirname:
            dat_file = Path(tmpdirname) / "read_only.dat"
            # Create read-only temp file:
            dat_file.touch()
            dat_file.chmod(mode=0o444)
            insel.template("io/write_params", dat_file=dat_file, overwrite=1)
            self.assertEqual(
                Insel.last_warnings,
                ["F05069 Block 00003: Unexpected write error - simulation terminated"],
            )

    def test_read_simple_file(self):
        fourfivesix = insel.template("io/read_simple_file", ext="dat")
        self.compareLists(fourfivesix, [4, 5, 6])

    def test_read_missing_file(self):
        self.assertRaisesRegex(
            InselError,
            r"(?m)^F05029 Block 00001: Cannot open file: not_here \(also tried .+not_here\)$",
            insel.template,
            "io/not_here",
        )
        self.assertRegex(Insel.last_raw_output, "1 errors?, 0 warnings?")

    def test_read_missing_absolute_file(self):
        filename = r"S:\missing\file.dat" if IS_WINDOWS else "/not/here.dat"
        self.assertRaisesRegex(
            InselError,
            rf"(?m)^F05029 Block 00001: Cannot open file: {re.escape(filename)}$",
            insel.block,
            "read",
            parameters=[1, 0, filename, "*"],
        )

    def test_read_too_many_lines(self):
        fourfivesix = insel.template("io/read_simple_file", ext="dat", lines=5)
        self.compareLists(fourfivesix, [4, 5, 6])
        self.assertEqual(
            Insel.last_warnings,
            ["F05031 Block 00002: Unexpected end of file - simulation terminated"],
        )

    def test_read_csv_like_a_normal_file(self):
        # READ block used to completely skip CSV files :-/
        # Now it just tries to read it as a normal file
        fourfivesix = insel.template("io/read_simple_file", ext="csv")
        self.compareLists(fourfivesix, [4, 5, 6])

    def test_read_csv_with_semicolons(self):
        table = insel.template("io/read_csv_file", basename="table_with_semicolons")
        self.assertEqual(
            table,
            [
                [1, 2, 3],
                [4, 5, 6],
                [7, 8, 9],
                [10, 11, 12],
                [13, 14, 15],
            ],
        )

    def test_read_csv_with_commas(self):
        table = insel.template("io/read_csv_file", basename="table_with_commas")
        self.assertEqual(
            table,
            [
                [1, 2, 3],
                [4, 5, 6],
                [7, 8, 9],
                [10, 11, 12],
                [13, 14, 15],
            ],
        )

    def test_read_epw_file(self):
        # Depending on extension, READ block will parse as normal file or EPW
        stuttgart_epw_average_temp = insel.template("io/read_epw_file", ext="epw")
        self.assertAlmostEqual(stuttgart_epw_average_temp, 9.1, places=1)
        nothing_to_read = insel.template("io/read_epw_file", ext="txt")
        self.assertEqual(nothing_to_read, [])

    def test_weird_output(self):
        floats_and_lists = insel.template("io/weird_output")
        out = ";".join(sorted(str(x) for x in floats_and_lists))
        self.assertEqual(out, "1.0;2.0;[1.0, 1.0, 1.0];[1.0, 1.0];[2.0, 2.0, 2.0];[2.0, 2.0]")
