"""Statistical and consistency tests for synthetic weather generation
(GENGD2, GENGT, GENGT2).

Contrary to test_gengt_consistency, which compares against a reference file,
these tests check properties that must hold for any correct implementation."""

import datetime as dt
import math
import os
import statistics
import unittest
from dataclasses import dataclass

import insel

from .constants import SCRIPT_DIR
from .custom_assertions import CustomAssertions

os.chdir(SCRIPT_DIR)

# Extraterrestrial irradiance, with maximum eccentricity correction
G0_MAX = 1367.0 * 1.035
# Upper bound for the hourly clearness index in GENKTH
KTH_MAX = 0.88


def daily_extraterrestrial_irradiance(date: dt.date, latitude: float) -> float:
    """Daily mean extraterrestrial irradiance on a horizontal plane / W/m²
    (Spencer eccentricity, Cooper declination, e.g. Duffie & Beckman, eq. 1.10.3)."""
    n = date.timetuple().tm_yday
    b = 2 * math.pi * (n - 1) / 365
    e0 = (
        1.000110
        + 0.034221 * math.cos(b)
        + 0.001280 * math.sin(b)
        + 0.000719 * math.cos(2 * b)
        + 0.000077 * math.sin(2 * b)
    )
    decl = math.radians(23.45) * math.sin(2 * math.pi * (284 + n) / 365)
    phi = math.radians(latitude)
    ws = math.acos(max(-1, min(1, -math.tan(phi) * math.tan(decl))))
    return (
        1367
        * e0
        / math.pi
        * (
            math.cos(phi) * math.cos(decl) * math.sin(ws)
            + ws * math.sin(phi) * math.sin(decl)
        )
    )


def monthly_anomalies(dates, kts):
    """kt / monthly mean kt - 1, and the (year, month) of each day."""
    months = [(d.year, d.month) for d in dates]
    by_month = {}
    for month, kt in zip(months, kts):
        by_month.setdefault(month, []).append(kt)
    means = {month: statistics.mean(values) for month, values in by_month.items()}
    return [kt / means[m] - 1 for m, kt in zip(months, kts)], months


@dataclass
class Site:
    location: str  # Name known by MTM2
    latitude: float
    longitude: float  # East-positive
    timezone: float  # UTC offset

    @property
    def old_longitude(self) -> float:
        """West-positive longitude, as used by GENGT."""
        return -self.longitude

    @property
    def old_timezone(self) -> float:
        """Timezone in [0, 24), as used by GENGT. CET = 23."""
        return (-self.timezone) % 24


SITES = [
    Site("Stuttgart", 48.78, 9.18, 1),
    Site("Milagro", -2.13, -79.60, -5),  # Equator
    Site("Phoenix", 33.43, -112.02, -7),  # West
    Site("Cape Town", -33.97, 18.60, 2),  # South
    Site("New Delhi", 28.58, 77.20, 5.5),  # Fractional timezone
    Site("Auckland", -37.00, 174.80, 12),  # Close to +180°
]

# Until 2026-09, GENGT failed at high latitudes:
#   Inuvik: segfault in NRMMONTH, where ACOS(-TAN(PHI) * TAN(DELTA)) was NaN
#           during polar night / midnight sun, and T(SR) was written out of bounds.
#   Nome:   T and RH were NaN for the whole of December (MTM irradiance = 0,
#           KTD / KTM = 0 / 0 in DAYTEMP).
HIGH_LATITUDE_SITES = [
    Site("Inuvik", 68.30, -133.48, -7),  # Polar night and midnight sun
    Site("Nome", 64.50, -165.43, -11),  # Close to -180°, sun time far from zone
]


class TestDailyIrradianceAutocorrelation(CustomAssertions):
    """GENKTD (used by GENG, GENGD2, GENGT and GENGT2) generates daily clearness
    indices with an AR(2) process, defined by rho(1) and rho(2).

    Until 2026-09:
      * the implementation used V(n-1) instead of V(n-2) for the second term, so it
        was effectively AR(1), with rho(2) < rho(1).
      * the AR(2) process was restarted for every month, so the first day of a month
        was independent of the last days of the previous month.

    NOTE: The measured autocorrelation of kt is ~0.06 lower than rho:
          GENKTD rejects every month whose mean and standard deviation don't match
          the target (-1/(n-1) ~ -0.03 for n = 30 days), and the transformation from
          the gaussian V to kt is non-linear."""

    LATITUDE = 52.47  # Default of gengd_daily_series
    BIAS = -0.06

    def daily_anomalies(self, rho1, rho2, seed=1002):
        """30 years of daily kt / monthly mean kt - 1."""
        table = insel.template(
            "weather/gengd_daily_series", rho1=rho1, rho2=rho2, seed=seed
        )
        self.assertEqual(len(table), 10957, "30 years of daily values expected")
        dates = [dt.date(1990, 1, 1) + dt.timedelta(days=i) for i in range(len(table))]
        kts = [
            g_day / daily_extraterrestrial_irradiance(date, self.LATITUDE)
            for date, (_year, _month, _g_month, g_day) in zip(dates, table)
        ]
        return monthly_anomalies(dates, kts)

    def assertAutocorrelation(self, rho1, rho2, delta=0.06, seed=1002):
        x, _ = self.daily_anomalies(rho1, rho2, seed)
        r1 = statistics.correlation(x[:-1], x[1:])
        r2 = statistics.correlation(x[:-2], x[2:])
        msg = f"rho=({rho1}, {rho2}), seed={seed} -> r1={r1:.3f}, r2={r2:.3f}"
        self.assertAlmostEqual(r1, rho1 + self.BIAS, delta=delta, msg=msg)
        self.assertAlmostEqual(r2, rho2 + self.BIAS, delta=delta, msg=msg)
        return r1, r2

    def test_equal_rho1_and_rho2(self):
        # Most discriminating case: AR(1) would give r1 ~ 0.37, r2 ~ 0.11
        for seed in [1, 2, 3]:
            r1, r2 = self.assertAutocorrelation(0.3, 0.3, seed=seed)
            self.assertGreater(r2 / r1, 0.85, f"r2 should be close to r1 (seed={seed})")

    def test_recommended_rho(self):
        # rho(1) = 0.3, rho(2) = 0.57 * rho(1)
        self.assertAutocorrelation(0.3, 0.171)

    def test_strong_rho(self):
        self.assertAutocorrelation(0.5, 0.285)

    def test_no_autocorrelation(self):
        self.assertAutocorrelation(0, 0)

    def boundary_correlation(self, rho1, rho2):
        """Correlation between the last day of a month and the first day of the next.
        Not affected by the rejection of whole months in GENKTD."""
        x, months = self.daily_anomalies(rho1, rho2)
        pairs = [(x[i], x[i + 1]) for i in range(len(x) - 1) if months[i] != months[i + 1]]
        self.assertEqual(len(pairs), 359)
        return statistics.correlation(*zip(*pairs))

    def test_autocorrelation_across_months(self):
        # Standard error ~ 1 / sqrt(359) ~ 0.05
        self.assertAlmostEqual(self.boundary_correlation(0.5, 0.285), 0.5, delta=0.15)
        self.assertAlmostEqual(self.boundary_correlation(0, 0), 0, delta=0.15)


class TestGengtMonthlyVariability(CustomAssertions):
    """The standard deviation of daily kt should follow the Gordon/Reddy
    correlation for every month: sigma / KTM = sqrt(0.269 - 0.382 * KTM).
    Until 2026-09, GENGT used the standard deviation of the first generated
    month for the whole year, so summer months were ~15-25 % too smooth in Berlin.

    NOTE: Only valid for KTM < 0.7. GENG clips the variance, and GENKTD reduces
          sigma if XM * KTM > 0.82."""

    def test_gordon_reddy_standard_deviation(self):
        site = Site("Berlin", 52.47, 13.3, 1)
        table = insel.template(
            "weather/gengt_one_year",
            block="GENGT2",
            location=site.location,
            latitude=site.latitude,
            longitude=site.longitude,
            timezone=site.timezone,
            block_longitude=site.longitude,
            block_timezone=site.timezone,
        )
        self.assertEqual(len(table), 8760)
        kts = {}
        for day in range(365):
            date = dt.date(2023, 1, 1) + dt.timedelta(days=day)
            g_day = statistics.mean(row[1] for row in table[24 * day : 24 * (day + 1)])
            kts.setdefault(date.month, []).append(
                g_day / daily_extraterrestrial_irradiance(date, site.latitude)
            )
        deviations = []
        for month, values in kts.items():
            ktm = statistics.mean(values)
            relative_sigma = statistics.stdev(values) / ktm
            expected = math.sqrt(0.269 - 0.382 * ktm) if ktm > 0.2 else math.sqrt(0.1926)
            deviations.append(relative_sigma - expected)
            self.assertAlmostEqual(
                relative_sigma, expected, delta=0.045, msg=f"Month {month}, KTM={ktm:.2f}"
            )
        self.assertLess(statistics.mean(abs(d) for d in deviations), 0.025)


class TestGengtPhysicalBounds(CustomAssertions):
    """One year of hourly GENGT2 values at sites with extreme latitudes,
    longitudes and timezones. A wrong longitude or timezone convention
    would show up as irradiance during the night."""

    def one_year(self, site, **options):
        return insel.template(
            "weather/gengt_one_year",
            block="GENGT2",
            location=site.location,
            latitude=site.latitude,
            longitude=site.longitude,
            timezone=site.timezone,
            block_longitude=site.longitude,
            block_timezone=site.timezone,
            **options,
        )

    def assertWithinBounds(self, site, **options):
        table = self.one_year(site, **options)
        self.assertEqual(len(table), 8760)
        for hour, (month, g, t, rh, elevation, t_month) in enumerate(table):
            where = f"{site.location}, hour {hour}"
            for x in (g, t):
                self.assertNotNaN(x)
            self.assertGreaterEqual(g, 0, where)
            if elevation < -1:
                self.assertEqual(g, 0, f"No irradiance at night ({where})")
            # Irradiance cannot exceed KTH_MAX * extraterrestrial irradiance.
            # 1° tolerance for different solar position algorithms.
            max_g = KTH_MAX * G0_MAX * max(0, math.sin(math.radians(elevation + 1)))
            self.assertLessEqual(g, max_g, where)
            # Some MTM locations (e.g. Milagro, Cape Town) have no humidity data: NaN
            if not math.isnan(rh):
                self.assertGreaterEqual(rh, 0, where)
                self.assertLessEqual(rh, 1, where)
            self.assertAlmostEqual(t, t_month, delta=30, msg=where)

    def test_bounds(self):
        for site in SITES:
            with self.subTest(site=site.location):
                self.assertWithinBounds(site)

    def test_bounds_at_high_latitudes(self):
        for site in HIGH_LATITUDE_SITES:
            with self.subTest(site=site.location):
                self.assertWithinBounds(site)

    def test_bounds_with_year_to_year_variability(self):
        # Until 2026-11, the midnight temperature in DAYTEMP could drift away
        # for days after a month change, e.g. +20 °C in November in Inuvik.
        for site in SITES + HIGH_LATITUDE_SITES:
            with self.subTest(site=site.location):
                self.assertWithinBounds(site, y2y=0.3)


class TestGengtConventions(CustomAssertions):
    """GENGT (west-positive longitude, timezone in [0, 24)) and GENGT2
    (east-positive longitude, UTC timezone) should return identical values."""

    def one_year(self, site, block):
        old = block == "GENGT"
        return insel.template(
            "weather/gengt_one_year",
            block=block,
            location=site.location,
            latitude=site.latitude,
            longitude=site.longitude,
            timezone=site.timezone,
            block_longitude=site.old_longitude if old else site.longitude,
            block_timezone=site.old_timezone if old else site.timezone,
        )

    def test_gengt_and_gengt2_are_identical(self):
        for site in SITES:
            with self.subTest(site=site.location):
                v1 = self.one_year(site, "GENGT")
                v2 = self.one_year(site, "GENGT2")
                self.assertEqual(len(v1), len(v2))
                # Column 0 is month, 1..3 are G, T, RH
                max_deviation = max(
                    abs(a - b) for r1, r2 in zip(v1, v2) for a, b in zip(r1[1:4], r2[1:4])
                )
                self.assertAlmostEqual(max_deviation, 0, places=4)

    def test_two_instances_in_one_model_are_independent(self):
        # Until 2026-09, EM0022 local variables (TSTART, TQ) were static
        # (-fno-automatic), and shared between every GENGT/GENGT2 instance.
        # A second instance in the same model generated different temperatures.
        site = next(s for s in SITES if s.location == "New Delhi")
        both = insel.template(
            "weather/gengt_vs_gengt2",
            location=site.location,
            latitude=site.latitude,
            longitude=site.longitude,
            timezone=site.timezone,
            old_longitude=site.old_longitude,
            old_timezone=site.old_timezone,
        )
        max_deviation = max(
            abs(row[i] - row[i + 3]) for row in both for i in range(3)
        )
        self.assertAlmostEqual(max_deviation, 0, places=4)


class TestGengtSeed(CustomAssertions):
    """BP(8) of GENGT2 seeds the random number generator. 0 seeds it randomly."""

    def one_year(self, seed):
        site = SITES[0]
        return insel.template(
            "weather/gengt_one_year",
            block="GENGT2",
            location=site.location,
            latitude=site.latitude,
            longitude=site.longitude,
            timezone=site.timezone,
            block_longitude=site.longitude,
            block_timezone=site.timezone,
            seed=seed,
        )

    def max_deviation(self, seed1, seed2):
        v1, v2 = self.one_year(seed1), self.one_year(seed2)
        # Column 0 is month, 1..3 are G, T, RH
        return max(abs(a - b) for r1, r2 in zip(v1, v2) for a, b in zip(r1[1:4], r2[1:4]))

    def test_same_seed_gives_same_values(self):
        self.assertEqual(self.max_deviation(1234, 1234), 0)

    def test_sign_of_seed_is_ignored(self):
        # Until 2026-11, a negative seed left the generators unseeded.
        for seed in [5, 1002]:
            with self.subTest(seed=seed):
                self.assertEqual(self.max_deviation(seed, -seed), 0)

    def test_seed_zero_is_random(self):
        self.assertGreater(self.max_deviation(0, 0), 1)
