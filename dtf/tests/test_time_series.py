from django.core.exceptions import ValidationError
from django.test import TestCase

from dtf.models import TestMeasurementTimeSeries


class TestMeasurementTimeSeriesTests(TestCase):
    def test_identical_ordered_values_reuse_series_and_points(self):
        first, created = TestMeasurementTimeSeries.get_or_create_from_values(
            [0, 1],
            [1.5, 2],
        )
        duplicate, duplicate_created = TestMeasurementTimeSeries.get_or_create_from_values(
            [0.0, 1.0],
            [1.5, 2.0],
        )

        self.assertTrue(created)
        self.assertFalse(duplicate_created)
        self.assertEqual(first.pk, duplicate.pk)
        self.assertEqual(len(first.md5sum), 32)
        self.assertEqual(first.points.count(), 2)
        self.assertEqual(
            list(first.points.values_list("position", "x", "y")),
            [(0, 0.0, 1.5), (1, 1.0, 2.0)],
        )
        self.assertEqual(TestMeasurementTimeSeries.objects.count(), 1)

    def test_point_order_affects_series_identity(self):
        first, _ = TestMeasurementTimeSeries.get_or_create_from_values(
            [0, 1],
            [2, 3],
        )
        reordered, created = TestMeasurementTimeSeries.get_or_create_from_values(
            [1, 0],
            [3, 2],
        )

        self.assertTrue(created)
        self.assertNotEqual(first.pk, reordered.pk)

    def test_rejects_mismatched_or_non_finite_values(self):
        with self.assertRaises(ValidationError):
            TestMeasurementTimeSeries.get_or_create_from_values([0], [])

        with self.assertRaises(ValidationError):
            TestMeasurementTimeSeries.get_or_create_from_values([float("nan")], [1])

        self.assertEqual(TestMeasurementTimeSeries.objects.count(), 0)
