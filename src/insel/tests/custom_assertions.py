import unittest
import math
from typing import Optional, Union, cast

from insel.model import Row, Table


class CustomAssertions(unittest.TestCase):
    def assertAlmostEqual(  # type: ignore[override]
        self,
        first: Union[float, Row, Table],
        second: float,
        places: Optional[int] = None,
        msg: object = None,
        delta: Optional[float] = None,
    ) -> None:
        """Accepts the block/template result type directly instead of forcing
        callers to cast every insel.block(...)/insel.template(...) result to float."""
        # TODO: Check that first is indeed a float?
        if delta is not None:
            super().assertAlmostEqual(cast(float, first), second, msg=msg, delta=delta)
        else:
            super().assertAlmostEqual(cast(float, first), second, places=places, msg=msg)

    def assertNaN(self, x):
        self.assertTrue(math.isnan(x), f'{x} should be NaN')

    def assertNotNaN(self, x):
        self.assertFalse(math.isnan(x), f'{x} should not be NaN')

    def assertInf(self, x):
        self.assertTrue(math.isinf(x), f'{x} should be Infinity')

    def compareLists(self, list1, expected, places: int | None =8, delta=None):
        if delta is not None:
            places = None
        self.assertIsInstance(list1, list)
        self.assertTrue(hasattr(expected, '__iter__'))
        list2 = list(expected)
        self.assertEqual(len(list1), len(list2),
                         "Both lists should have the same length.")
        for a, b in zip(list1, list2):
            self.assertAlmostEqual(a, b, places=places, delta=delta)
