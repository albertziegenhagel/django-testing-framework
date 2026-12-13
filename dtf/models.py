"""
Module containing all database definitions
"""
import collections
import hashlib
import json
import math

from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone
from django.contrib.auth.models import User

from dtf.validators import JSONSchemaValidator


_POSSIBLE_STATUS = [
    ("skip", "skip"),
    ("successful", "successful"),
    ("unstable", "unstable"),
    ("unknown", "unknown"),
    ("failed", "failed"),
    ("broken", "broken")
]

_status_choices = [
    ('SK', 'skip'),
    ('US', 'unstable'),
    ('UK', 'unknown'),
    ('SU', 'successful'),
    ('FA', 'failed'),
    ('BR', 'broken')
]

_value_json_schema = {
    'type': 'object',
        'properties': {
            'data': {},
            'type': {
                'type': 'string',
                'enum': [
                    'integer',
                    'float',
                    'string',
                    'duration',
                    'ndarray',
                    'image',
                    'timeseries',
                ]
            },
        },
    'allOf': [
        {
            'if': {
                'properties': {'type': {'const': 'integer'}}
            },
            'then': {
                'properties': {'data': {'type': 'integer'}}
            }
        },
        {
            'if': {
                'properties': {'type': {'const': 'float'}}
            },
            'then': {
                'properties': {'data': {'type': 'number'}}
            }
        },
        {
            'if': {
                'properties': {'type': {'const': 'string'}}
            },
            'then': {
                'properties': {'data': {'type': 'string'}}
            }
        },
        {
            'if': {
                'properties': {'type': {'const': 'duration'}}
            },
            'then': {
                'properties': {
                    'data': {
                        'type': 'string',
                        # ISO 8601 duration
                        'pattern': R'^(?P<sign>[-+]?)P(?:(?P<days>\d+(\.\d+)?)D)?(?:T(?:(?P<hours>\d+(\.\d+)?)H)?(?:(?P<minutes>\d+(\.\d+)?)M)?(?:(?P<seconds>\d+(\.\d+)?)S)?)?$'
                    }
                }
            }
        },
        {
            'if': {
                'properties': {'type': {'const': 'ndarray'}}
            },
            'then': {
                'properties': {'data': {
                    'type': 'object',
                    'properties': {
                        'shape': {
                            'type': 'array',
                            'items': {'type': 'integer'}
                        },
                        'entries': {
                            'type': 'array',
                            'items': {'$ref': '#/definitions/value'}
                        }
                    },
                    'required': ['shape', 'entries'],
                    'additionalProperties': False
                }}
            }
        },
        {
            'if': {
                'properties': {'type': {'const': 'image'}}
            },
            'then': {
                'properties': {'data': {'type': 'string',
                                        'contentEncoding': 'base64',
                                        'contentMediaType': 'image/png'}}
            }
        },
        {
            'if': {
                'properties': {'type': {'const': 'timeseries'}}
            },
            'then': {
                'properties': {'data': {
                    'type': 'object',
                    'properties': {
                        'x': {
                            'type': 'array',
                            'items': {'type': 'number'}
                        },
                        'y': {
                            'type': 'array',
                            'items': {'type': 'number'}
                        }
                    },
                    'required': ['x', 'y'],
                    'additionalProperties': False
                }}
            }
        },
    ],
    'required': ['data', 'type'],
    'additionalProperties': False
}

_value_json_schema_2 = {
    'schema': 'http://json-schema.org/draft-07/schema#',
    'definitions': {
        'value': _value_json_schema
    },
    **_value_json_schema
}

_results_json_schema = {
    'schema': 'http://json-schema.org/draft-07/schema#',
    'definitions': {
        'value': _value_json_schema
    },
    'type': 'array',
    'items': {
        'type': 'object',
        'properties': {
            'name':  {
                'type': 'string'
            },
            'value': {
                'oneOf': [
                    {'$ref': '#/definitions/value'},
                    {'type': 'null'}
                ]
            },
            'reference': {
                'oneOf': [
                    {'$ref': '#/definitions/value'},
                    {'type': 'null'}
                ]
            },
            'reference_source': {'type': 'integer'},
            'status': {
                'type': 'string',
                'enum': [
                    'skip',
                    'successful',
                    'unstable',
                    'unknown',
                    'failed',
                    'broken'
                ],
                'default': 'unknown'
            }
        },
        'additionalProperties': False,
        'required': ['name', 'value']
    }
}

class Membership(models.Model):
    user = models.ForeignKey(
        User,
        null=False,
        blank=False,
        related_name="memberships",
        on_delete=models.CASCADE,
    )

    project = models.ForeignKey(
        "Project",
        null=False,
        blank=False,
        related_name="memberships",
        on_delete=models.CASCADE,
    )

    AVAILABLE_ROLES = [
        ("owner", "Owner"),
        ("developer", "Developer"),
        ("guest", "Guest")
    ]
    role = models.CharField(choices=AVAILABLE_ROLES, default="guest", max_length=20)

    required_project_membership_role = {
        'view'   : 'guest',
        'add'    : 'owner',
        'change' : 'owner',
        'delete' : 'owner'
    }

    class Meta:
        unique_together = ("user", "project")

class Project(models.Model):
    """
    Very simple project model

    Just stores the name of the project to be referenced in submitted test results
    """
    name = models.CharField(max_length=100, blank=False)
    slug = models.SlugField(max_length=40, blank=False, unique=True)

    created = models.DateTimeField(default=timezone.now, editable=False, blank=True)
    last_updated = models.DateTimeField(auto_now=True)

    members = models.ManyToManyField(User, related_name="projects", through=Membership, through_fields=("project", "user"))

    required_project_membership_role = {
        'view'   : 'guest',
        'change' : 'owner',
        'delete' : 'owner'
    }

    def get_nav_data(self, test_name, submission_id):
        same_project_tests = TestResult.objects.filter(
            name=test_name,
            submission__project_id=self.id
        )

        return {
            "previous": same_project_tests.filter(
                submission_id__lt=submission_id
            ).order_by("-submission_id", "-pk").values_list("pk", flat=True).first(),
            "next": same_project_tests.filter(
                submission_id__gt=submission_id
            ).order_by("submission_id", "pk").values_list("pk", flat=True).first(),
            "most_recent": same_project_tests.order_by(
                "-submission_id",
                "-pk"
            ).values_list("pk", flat=True).first(),
        }

    def __str__(self):
        return f"{self.name} [id = {self.id}]"

    class Meta:
        app_label = 'dtf'

class ProjectSubmissionProperty(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, null=False, related_name="properties")

    name = models.CharField(max_length=100, blank=False)
    required = models.BooleanField(default=False)
    display = models.BooleanField(default=True)
    display_replace = models.CharField(max_length=100, blank=True)
    display_as_link = models.BooleanField(default=False)
    influence_reference = models.BooleanField(default=False)

    required_project_membership_role = {
        'view'   : 'developer',
        'add'    : 'owner',
        'change' : 'owner',
        'delete' : 'owner'
    }

    class Meta:
        app_label = 'dtf'
        constraints = [
            models.UniqueConstraint(
                fields=['project', 'name'], 
                name='unique_submission_property'
            )
        ]

class Submission(models.Model):
    """
    Test results get grouped in submissions.

    Basically a submission is a run of a whole test suite. Every test and parameter of that suit gets assigned to this submission
    """
    _info_json_schema = {
        'schema': 'http://json-schema.org/draft-07/schema#',
        'type': 'object',
        "additionalProperties": { "type": "string" }
    }

    project = models.ForeignKey(Project, on_delete=models.CASCADE, null=False, related_name="submissions")
    created = models.DateTimeField(default=timezone.now, editable=False, blank=True)
    last_updated = models.DateTimeField(auto_now=True)
    info = models.JSONField(null=False, default=dict, validators=[JSONSchemaValidator(schema=_info_json_schema)])

    status = models.CharField(choices=_POSSIBLE_STATUS, default="unknown", max_length=20)

    required_project_membership_role = {
        'view'   : 'guest',
        'add'    : 'owner',
        'change' : 'owner',
        'delete' : 'owner'
    }

    def update_status(self, new_status):
        if self.status is None:
            self.status = new_status
            return True
        if TestResult.status_order[new_status] > TestResult.status_order[self.status]:
            self.status = new_status
            return True
        if TestResult.status_order[new_status] < TestResult.status_order[self.status]:
            original_status = self.status
            self.recalculate_status()
            if self.status != original_status:
                return True
        return False

    def recalculate_status(self):
        status = None
        for test in self.tests.all():
            test_status = test.status
            if status is None or TestResult.status_order[test_status] > TestResult.status_order[status]:
                status = test_status
        if status is None:
            self.status = "unknown"
        else:
            self.status = status

    def save(self, *args, **kwargs):
        super(Submission, self).save(*args, **kwargs)

    class Meta:
        app_label = 'dtf'

class TestResult(models.Model):
    """
    Model to store test results and metadata
    """

    name = models.CharField(max_length=100, blank=False, db_index=True)
    submission = models.ForeignKey(Submission, on_delete=models.CASCADE, null=False, related_name="tests")
    created = models.DateTimeField(default=timezone.now, editable=False, blank=True)
    last_updated = models.DateTimeField(auto_now=True)

    status = models.CharField(choices=_POSSIBLE_STATUS, default="skip", max_length=20)

    status_order = {
        "skip": 0,
        "successful": 1,
        "unknown": 2,
        "unstable": 3,
        "failed": 4,
        "broken": 5,
        "SK": 0,
        "SU": 1,
        "UK": 2,
        "US": 3,
        "FA": 4,
        "BR": 5
    }
    _from_short_status = {
        "SK": "skip",
        "SU": "successful",
        "US": "unstable",
        "UK": "unknown",
        "FA": "failed",
        "BR": "broken",
    }

    required_project_membership_role = {
        'view'   : 'guest',
        'add'    : 'developer',
        'change' : 'developer',
        'delete' : 'owner'
    }

    def downgrade_status(self):
        highest_status = self.status
        highest_rank = self.status_order[highest_status]

        for measurement in self.measurements.all():
            rank = self.status_order.get(measurement.status, 0)
            if rank > highest_rank:
                highest_rank = rank
                highest_status = TestResult._from_short_status[measurement.status]

        if self.status != highest_status:
            self.status = highest_status
            self.save(update_fields=['status'])

        if getattr(self, 'submission', None):
            updated = self.submission.update_status(self.status)
            if updated:
                self.submission.save()

    def recalculate_status(self):
        highest_status = None
        highest_rank = -1

        for measurement in self.measurements.all():
            rank = self.status_order.get(measurement.status, 0)
            if rank > highest_rank:
                highest_rank = rank
                highest_status = self._from_short_status[measurement.status]

        if highest_status is None:
            highest_status = "unknown"

        if self.status != highest_status:
            self.status = highest_status
            self.save(update_fields=['status'])

    # def downgrade_status(self):
    #     if self.measurements is None: return
    #     for result in self.measurements.all():
    #         if self.status_order[result.status] > self.status_order[self.status]:
    #             self.status = result.status

    # def save(self, *args, **kwargs):
    #     # self.downgrade_status()
    #     super(TestResult, self).save(*args, **kwargs)
    #     updated = self.submission.update_status(self.status)
    #     if updated:
    #         self.submission.save()

    def delete(self, *args, **kwargs):
        submission = self.submission
        super(TestResult, self).delete(*args, **kwargs)
        updated = submission.update_status('skip')
        if updated:
            submission.save()

    def get_submission_nav_data(self):
        same_submission_tests = self.submission.tests.all()
        return {
            # First, Previous, Next, Last test in the submission
            "first": same_submission_tests.order_by("pk").values_list("pk", flat=True).first(),
            "previous": same_submission_tests.filter(
                pk__lt=self.pk
            ).order_by("-pk").values_list("pk", flat=True).first(),
            "next": same_submission_tests.filter(
                pk__gt=self.pk
            ).order_by("pk").values_list("pk", flat=True).first(),
            "last": same_submission_tests.order_by(
                "-pk"
            ).values_list("pk", flat=True).first(),
            # First, Previous, Next, Last NOT SUCCESSFUL test in the submission
            "first_not_successful": same_submission_tests.exclude(
                status="successful"
            ).order_by("pk").values_list("pk", flat=True).first(),
            "previous_not_successful": same_submission_tests.filter(
                pk__lt=self.pk
            ).exclude(status="successful").order_by("-pk").values_list("pk", flat=True).first(),
            "next_not_successful": same_submission_tests.filter(
                pk__gt=self.pk
            ).exclude(status="successful").order_by("pk").values_list("pk", flat=True).first(),
            "last_not_successful": same_submission_tests.exclude(
                status="successful"
            ).order_by("-pk").values_list("pk", flat=True).first(),
        }

    def __str__(self):
        if self.submission:
            return f"{self.name} [{self.submission.pk}]"
        return f"{self.name} [None]"

    class Meta:
        app_label = 'dtf'

class TestMeasurementImage(models.Model):
    md5sum  = models.CharField(max_length=36, unique=True, blank=False)
    data    = models.TextField(null=False, blank=False)

    def as_value(self):
        return {
            'type': 'image',
            'data': self.data
        }

    def save(self, *args, **kwargs):
        if not self.pk:
            md5 = hashlib.md5()
            md5.update(self.data.encode('utf-8'))
            self.md5sum = md5.hexdigest()
        super().save(*args, **kwargs)

class TestMeasurementTimeSeries(models.Model):
    md5sum = models.CharField(max_length=32, unique=True, editable=False)

    def as_value(self):
        points = list(self.points.all())
        return {
            'type': 'timeseries',
            'data': {
                'x': [point.x for point in points],
                'y': [point.y for point in points],
            },
        }

    @staticmethod
    def _normalize_axis(values, axis):
        normalized = []
        for position, value in enumerate(values):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValidationError(f"{axis}[{position}] must be an integer or float.")
            try:
                value = float(value)
            except OverflowError as error:
                raise ValidationError(f"{axis}[{position}] is outside the supported range.") from error
            if not math.isfinite(value):
                raise ValidationError(f"{axis}[{position}] must be finite.")
            normalized.append(value)
        return normalized

    @classmethod
    def get_or_create_from_values(cls, x_values, y_values):
        try:
            x_values = list(x_values)
            y_values = list(y_values)
        except TypeError as error:
            raise ValidationError("X and Y values must be iterable.") from error

        if len(x_values) != len(y_values):
            raise ValidationError("X and Y values must have the same length.")

        x_values = cls._normalize_axis(x_values, "x")
        y_values = cls._normalize_axis(y_values, "y")
        points = list(zip(x_values, y_values))
        content = json.dumps(points, separators=(",", ":"), allow_nan=False)
        md5sum = hashlib.md5(content.encode("utf-8")).hexdigest()

        with transaction.atomic():
            time_series, created = cls.objects.get_or_create(md5sum=md5sum)
            if created:
                TestMeasurementTimeSeriesPoint.objects.bulk_create([
                    TestMeasurementTimeSeriesPoint(
                        time_series=time_series,
                        position=position,
                        x=x,
                        y=y,
                    )
                    for position, (x, y) in enumerate(points)
                ])
            else:
                stored_points = list(
                    time_series.points.order_by("position").values_list("x", "y")
                )
                stored_content = json.dumps(
                    stored_points,
                    separators=(",", ":"),
                    allow_nan=False,
                )
                if stored_content != content:
                    raise ValidationError("Time-series MD5 hash collision.")

        return time_series, created

class TestMeasurementTimeSeriesPoint(models.Model):
    time_series = models.ForeignKey(
        TestMeasurementTimeSeries,
        on_delete=models.CASCADE,
        null=False,
        related_name='points',
    )
    position = models.PositiveIntegerField()
    x = models.FloatField(null=False)
    y = models.FloatField(null=False)

    class Meta:
        ordering = ['position']
        constraints = [
            models.UniqueConstraint(
                fields=['time_series', 'position'],
                name='unique_series_point_order',
            )
        ]

class TestMeasurement(models.Model):
    name = models.CharField(max_length=100, blank=False, db_index=True)

    status = models.CharField(choices=_status_choices, default="UK", max_length=2)

    test_result      = models.ForeignKey(TestResult, on_delete=models.CASCADE, null=False, related_name="measurements")
    reference_source = models.ForeignKey(TestResult, on_delete=models.SET_NULL, null=True)

    data_value      = models.JSONField(null=True, validators=[JSONSchemaValidator(schema=_value_json_schema)])
    image_value     = models.ForeignKey(TestMeasurementImage, on_delete=models.PROTECT, null=True, related_name='value_measurements')
    time_series_value = models.ForeignKey(TestMeasurementTimeSeries, on_delete=models.PROTECT, null=True, related_name='value_measurements')

    data_reference  = models.JSONField(null=True, validators=[JSONSchemaValidator(schema=_value_json_schema)])
    image_reference = models.ForeignKey(TestMeasurementImage, on_delete=models.PROTECT, null=True, related_name='reference_measurements')
    time_series_reference = models.ForeignKey(TestMeasurementTimeSeries, on_delete=models.PROTECT, null=True, related_name='reference_measurements')

    required_project_membership_role = {
        'view'   : 'guest',
        'add'    : 'developer',
        'change' : 'developer',
        'delete' : 'owner'
    }

    def get_value(self):
        if self.time_series_value is not None:
            return self.time_series_value.as_value()
        if self.image_value is not None:
            return self.image_value.as_value()
        return self.data_value

    def get_reference(self):
        if self.time_series_reference is not None:
            return self.time_series_reference.as_value()
        if self.image_reference is not None:
            return self.image_reference.as_value()
        return self.data_reference

class ReferenceSet(models.Model):

    _properties_json_schema = {
        'schema': 'http://json-schema.org/draft-07/schema#',
        'type': 'object',
        "additionalProperties": { "type": "string" }
    }

    project = models.ForeignKey(Project, on_delete=models.CASCADE, null=False, related_name="reference_sets")

    created = models.DateTimeField(default=timezone.now, editable=False, blank=True)
    last_updated = models.DateTimeField(auto_now=True)

    required_project_membership_role = {
        'view'   : 'guest',
        'add'    : 'developer',
        'change' : 'developer',
        'delete' : 'owner'
    }

    # We do use a special JSON decoder, that creates `OrderedDict` instead of `dict`
    # objects. This will allow us to sort the properties by their keys, so that the
    # ordering of entries does not mess with the `unique` database field constraint.
    class OrderedDictJSONDecoder(json.JSONDecoder):
        def __init__(self, *args, **kwargs):
            kwargs['object_pairs_hook']=collections.OrderedDict
            super().__init__(*args, **kwargs)
    property_values = models.JSONField(decoder=OrderedDictJSONDecoder, null=False, default=collections.OrderedDict, validators=[JSONSchemaValidator(schema=_properties_json_schema)])

    def save(self, *args, **kwargs):
        if not isinstance(self.property_values, collections.OrderedDict):
            self.property_values = collections.OrderedDict(sorted(self.property_values.items()))
        super().save(*args, **kwargs)

    class Meta:
        app_label = 'dtf'

        constraints = [
            models.UniqueConstraint(
                fields=['project', 'property_values'], 
                name='unique_project_property_values'
            )
        ]

class TestReference(models.Model):
    """
    Model to store references to every test

    The project is a foreign key
    The test_name is not, since the references can be from different test result \
        objects. The test name will be the same though. The test_name must not be UNIQUE constraint though, in order to allow equally named tests from multiple projects to be saved
    """

    reference_set = models.ForeignKey(ReferenceSet, on_delete=models.CASCADE, null=False, related_name="test_references")
    test_name = models.CharField(max_length=100, blank=False)

    created = models.DateTimeField(default=timezone.now, editable=False, blank=True)
    last_updated = models.DateTimeField(auto_now=True)

    required_project_membership_role = {
        'view'   : 'guest',
        'add'    : 'developer',
        'change' : 'developer',
        'delete' : 'owner'
    }

    def __str__(self):
        if self.reference_set:
            return f"{self.test_name} [{self.reference_set.project.name}]"
        return f"{self.test_name} [None]"

    class Meta:
        app_label = 'dtf'
        constraints = [
            models.UniqueConstraint(
                fields=['reference_set', 'test_name'], 
                name='unique_test_reference_property'
            )
        ]

class TestReferenceMeasurement(models.Model):
    name = models.CharField(max_length=100, blank=False, db_index=True)

    test_reference = models.ForeignKey(TestReference, on_delete=models.CASCADE, null=False, related_name="measurements")
    source = models.ForeignKey(TestResult, on_delete=models.SET_NULL, null=True)

    data_value = models.JSONField(null=True, validators=[JSONSchemaValidator(schema=_value_json_schema_2)])
    image_value = models.ForeignKey(TestMeasurementImage, on_delete=models.PROTECT, null=True, related_name='test_reference_measurements')
    time_series_value = models.ForeignKey(TestMeasurementTimeSeries, on_delete=models.PROTECT, null=True, related_name='test_reference_measurements')

    def get_value(self):
        if self.time_series_value is not None:
            return self.time_series_value.as_value()
        if self.image_value is not None:
            return self.image_value.as_value()
        return self.data_value

    class Meta:
        app_label = 'dtf'
        constraints = [
            models.UniqueConstraint(
                fields=['test_reference', 'name'],
                name='unique_test_reference_measurement_name'
            )
        ]

class Webhook(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, null=False, related_name="webhooks")

    name = models.CharField(max_length=100, blank=False)
    url = models.URLField(null=False, blank=False)
    secret_token = models.CharField(max_length=200, null=False, blank=False)

    on_submission     = models.BooleanField(default=True)
    on_test_result    = models.BooleanField(default=True)
    on_reference_set  = models.BooleanField(default=True)
    on_test_reference = models.BooleanField(default=True)

    required_project_membership_role = {
        'view'   : 'developer',
        'add'    : 'owner',
        'change' : 'owner',
        'delete' : 'owner'
    }

    def most_recent_status(self):
        recent_log = WebhookLogEntry.objects.filter(webhook=self).order_by('-created').first()
        if recent_log is None:
            return None
        return recent_log.response_status

    class Meta:
        app_label = 'dtf'

class WebhookLogEntry(models.Model):
    webhook = models.ForeignKey(Webhook, on_delete=models.CASCADE, null=False, related_name="logs")

    created = models.DateTimeField(default=timezone.now, editable=False, blank=True)

    POSSIBLE_TRIGGERS = [
        (Submission.__name__, Submission.__name__),
        (TestResult.__name__, TestResult.__name__),
        (ReferenceSet.__name__, ReferenceSet.__name__),
        (TestReference.__name__, TestReference.__name__),
    ]

    trigger = models.CharField(choices=POSSIBLE_TRIGGERS, null=False, blank=False, max_length=20)

    request_url      = models.URLField(null=False, blank=False)
    request_data     = models.JSONField(null=False, blank=False)
    request_headers  = models.JSONField(null=False, blank=False)

    response_status  = models.IntegerField(null=False, blank=False)
    response_data    = models.TextField(null=False, blank=False)
    response_headers = models.JSONField(null=False, blank=False)

    required_project_membership_role = {
        'view'   : 'owner',
        'add'    : 'owner',
        'change' : 'owner',
        'delete' : 'owner'
    }

    class Meta:
        app_label = 'dtf'
