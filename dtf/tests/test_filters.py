
import django
import datetime

django.setup()

from django.test import TestCase
from django.utils import timezone

from dtf.models import Project, ReferenceSet, Submission, TestReference, TestReferenceMeasurement, TestResult
from dtf.templatetags.dtf.custom_filters import (
    local_datetime,
    reference_measurements_to_js_dict,
)

class LocalDatetimeFilterTestCase(TestCase):

    def test_local_datetime_serializes_aware_value_as_iso8601(self):
        value = datetime.datetime(
            2026, 11, 24, 10, 9, 5,
            tzinfo=datetime.timezone(datetime.timedelta(hours=1)),
        )

        result = str(local_datetime(value))

        self.assertIn('datetime="2026-11-24T09:09:05Z"', result)
        self.assertIn('data-local-datetime="2026-11-24T09:09:05Z"', result)
        self.assertIn('title=', result)
        self.assertIn('<time ', result)

    def test_local_datetime_none_is_empty(self):
        self.assertEqual(local_datetime(None), "")

class ReferenceMeasurementFilterTestCase(TestCase):
    def setUp(self):
        project = Project.objects.create(name='Test project', slug='test-project')
        submission = Submission.objects.create(project=project)
        self.source = TestResult.objects.create(name='Test', submission=submission)
        reference_set = ReferenceSet.objects.create(project=project)
        test_reference = TestReference.objects.create(
            reference_set=reference_set,
            test_name='Test',
        )
        self.measurement = TestReferenceMeasurement.objects.create(
            test_reference=test_reference,
            name='Result',
            data_value={'type': 'integer', 'data': 7},
            source=self.source,
        )
    def test_reference_measurements_to_js_dict(self):
        import json

        result = json.loads(reference_measurements_to_js_dict(
            self.measurement.test_reference.measurements
        ))
        self.assertEqual(
            result,
            {
                'Result': {
                    'value': {'type': 'integer', 'data': 7},
                    'source': self.source.pk,
                }
            },
        )
