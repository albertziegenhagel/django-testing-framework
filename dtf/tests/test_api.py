"""
Module containing the API unit tests

Tests:
create project
get_projects
submit_test_results
update_references
"""

import json
import copy
import datetime
import time
from urllib.parse import urlencode

from rest_framework import status

from django.test import TestCase, Client
from django.test.utils import CaptureQueriesContext
from django.db import connection, transaction
from django.urls import reverse
from django.utils.text import slugify
from django.contrib.auth.models import User

from dtf.models import Project, Membership, TestResult, ReferenceSet, TestReference, Submission, ProjectSubmissionProperty, Webhook, TestMeasurement, TestMeasurementImage, TestMeasurementTimeSeries

from dtf.serializers import ProjectSerializer, StatusField
from dtf.serializers import TestResultSerializer
from dtf.serializers import TestMeasurementSerializer
from dtf.serializers import ProjectSubmissionPropertySerializer
from dtf.serializers import SubmissionSerializer
from dtf.serializers import ReferenceSetSerializer
from dtf.serializers import TestReferenceSerializer
from dtf.serializers import WebhookSerializer
from dtf.serializers import MembershipSerializer
from dtf.serializers import UserSerializer

client = Client()

class ApiTestCase(TestCase):

    def setUp(self):
        self.testuser = User.objects.create_user(username='test')
        client.force_login(self.testuser)

    def post(self, url, payload):
        response = client.post(
            url,
            json.dumps(payload),
            content_type='application/json'
        )
        return response, response.data

    def put(self, url, payload):
        response = client.put(
            url,
            json.dumps(payload),
            content_type='application/json'
        )
        return response, response.data

    def patch(self, url, payload):
        response = client.patch(
            url,
            json.dumps(payload),
            content_type='application/json'
        )
        return response, response.data

    def create_project(self, name, slug=None):
        if slug is None:
            slug = slugify(name)
        valid_payload = {
            'name':name,
            'slug':slug
        }
        return self.post(reverse('api_projects'), valid_payload)

    def create_submission(self, project_id=None, info=None, unique_key=None):
        payload = {}
        if info is not None:
            payload['info'] = info

        url = reverse('api_project_submissions', kwargs={'project_id' : project_id})
        if unique_key is not None:
            url += "?"
            url += urlencode({'unique_key': unique_key})

        return self.post(url, payload)

# Create your tests here.
class ProjectsApiTest(ApiTestCase):
    """ Test module for Project model interaction with API """
    def setUp(self):
        super().setUp()
        self.invalid_payload = {
            'not_a_name':'no name given'
        }

    def test_create(self):
        # Test success
        response, data = self.create_project("Test Project", "test-project")
        self.assertEqual(Project.objects.count(), 1)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(data['id'], 1)
        self.assertEqual(data['name'], "Test Project")
        self.assertEqual(data['slug'], "test-project")

        # Test invalid payload
        response, data = self.post(reverse('api_projects'), self.invalid_payload)
        self.assertEqual(Project.objects.count(), 1)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        # Different name, same slug
        response, data = self.create_project("New Test Project", "test-project")
        self.assertEqual(Project.objects.count(), 1)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        # Test same name, different slug
        response, data = self.create_project("Test Project", "other-slug")
        self.assertEqual(Project.objects.count(), 2)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # Test invalid slug
        response, data = self.create_project("Test Project", "Invalid Slug")
        self.assertEqual(Project.objects.count(), 2)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_force_create_date(self):
        created = datetime.datetime(year=2020, month=11, day=17, hour=14, minute=44, tzinfo=datetime.timezone(+datetime.timedelta(hours=1)))
        payload = {
            'name': "Test Project",
            'slug': "test-project",
            'created': created.isoformat()
        }
        response, data = self.post(reverse('api_projects'), payload)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Project.objects.count(), 1)
        project = Project.objects.first()
        self.assertEqual(project.created, created)

    def test_get(self):
        _ = self.create_project('Test Project 1')
        _ = self.create_project('Test Project 2')
        _ = self.create_project('Test/Project#?3')
        response = client.get(reverse('api_projects'))
        projects = Project.objects.order_by('-pk')
        serializer = ProjectSerializer(projects, many=True, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

class ProjectApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.project_1_name = "Test Project 1"
        self.project_2_name = "Test/Project#?2"
        self.project_1_slug = "test-project-1"
        self.project_2_slug = "test-project-2"
        _, data = self.create_project(self.project_1_name, self.project_1_slug)
        self.project_1_id = data['id']
        _, data = self.create_project(self.project_2_name, self.project_2_slug)
        self.project_2_id = data['id']

        self.project_1 = Project.objects.get(id=self.project_1_id)
        self.project_2 = Project.objects.get(id=self.project_2_id)

    def test_get_project_id(self):
        response = client.get(reverse('api_project', kwargs={'id' : self.project_1_id}))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = ProjectSerializer(self.project_1, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)

        response = client.get(reverse('api_project', kwargs={'id' : self.project_2_id}))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = ProjectSerializer(self.project_2, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)

    def test_get_project_slug(self):
        response = client.get(reverse('api_project', kwargs={'id' : self.project_1_slug}))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = ProjectSerializer(self.project_1, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)

        response = client.get(reverse('api_project', kwargs={'id' : self.project_2_slug}))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = ProjectSerializer(self.project_2, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)

    def test_get_project_invalid(self):
        response = client.get(reverse('api_project', kwargs={'id' : "does-not-exist"}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_modify_project(self):
        response = client.get(reverse('api_project', kwargs={'id' : self.project_1_id}))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        new_name = "Project 1 New Name"
        response.data['name'] = new_name
        response = client.put(reverse('api_project', kwargs={'id' : self.project_1_id}), data=response.data, content_type="application/json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        project_1 = Project.objects.get(id=self.project_1_id)
        self.assertEqual(project_1.name, new_name)

    def test_delete_project(self):
        response = client.delete(reverse('api_project', kwargs={'id' : self.project_1_id}))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Project.objects.count(), 1)

class ProjectMembersApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project", "test-project")
        self.project_id = data['id']
        self.project = Project.objects.get(id=data['id'])
        self.url = reverse('api_project_members', kwargs={'project_id' : self.project_id})
        self.user_1 = User.objects.create_user('user1')
        self.user_2 = User.objects.create_user('user2')

    def test_create(self):
        min_payload = {
            'user' : self.user_1.id,
        }
        response, data = self.post(self.url, min_payload)
        self.assertEqual(self.project.members.count(), 2)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(data['id'], 2)
        self.assertEqual(data['user'], UserSerializer(self.user_1).data)
        self.assertEqual(data['role'], "guest")

        full_payload = {
            'user' : UserSerializer(self.user_2).data,
            'role' : "owner"
        }
        response, data = self.post(self.url, full_payload)
        self.assertEqual(self.project.members.count(), 3)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(data['id'], 3)
        self.assertEqual(data['user'], UserSerializer(self.user_2).data)
        self.assertEqual(data['role'], "owner")

    def test_get(self):
        self.post(self.url, {'user' : self.user_1.id})
        self.post(self.url, {'user' : self.user_2.id})
        response = client.get(self.url)
        members = Membership.objects.order_by('-pk')
        serializer = MembershipSerializer(members, many=True)
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

class ProjectMemberApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project", "test-project")
        self.project_id = data['id']
        create_url = reverse('api_project_members', kwargs={'project_id' : self.project_id})
        self.user_1 = User.objects.create_user('user1')
        self.user_2 = User.objects.create_user('user2')

        response, data = self.post(create_url, {'user' : self.user_1.id})
        self.member_1_id = data['id']
        self.url_1 = reverse('api_project_member', kwargs={'project_id' : self.project_id, 'member_id' : self.member_1_id})
        self.member_1 = Membership.objects.get(id=self.member_1_id)

        response, data = self.post(create_url, {'user' : self.user_2.id})
        self.member_2_id = data['id']
        self.url_2 = reverse('api_project_member', kwargs={'project_id' : self.project_id, 'member_id' : self.member_2_id})
        self.member_2 = Membership.objects.get(id=self.member_2_id)

    def test_get(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = MembershipSerializer(self.member_1)
        self.assertEqual(response.data, serializer.data)

        response = client.get(self.url_2)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = MembershipSerializer(self.member_2)
        self.assertEqual(response.data, serializer.data)

    def test_get_invalid(self):
        response = client.get(reverse('api_project_member', kwargs={'project_id' : "invalid", 'member_id' : self.member_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = client.get(reverse('api_project_member', kwargs={'project_id' : self.project_id, 'member_id' : 123}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_modify(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        new_role = "owner"
        response.data['role'] = new_role
        response, data = self.put(self.url_1, response.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        member_1 = Membership.objects.get(id=self.member_1_id)
        self.assertEqual(member_1.role, new_role)

    def test_delete(self):
        response = client.delete(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Membership.objects.count(), 2)

class ProjectSubmissionPropertiesApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project", "test-project")
        self.project_id = data['id']
        self.url = reverse('api_project_submission_properties', kwargs={'project_id' : self.project_id})

    def test_create(self):
        min_payload = {
            'name' : "Property 1",
        }
        response, data = self.post(self.url, min_payload)
        self.assertEqual(ProjectSubmissionProperty.objects.count(), 1)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(data['id'], 1)
        self.assertEqual(data['name'], min_payload['name'])

        full_payload = {
            'name' : "Property 2",
            'required' : True,
            'display' : False,
            'display_replace' : "New {VALUE}",
            'display_as_link' : True,
            'influence_reference' : True,
        }
        response, data = self.post(self.url, full_payload)
        self.assertEqual(ProjectSubmissionProperty.objects.count(), 2)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(data['id'], 2)
        self.assertEqual(data['name'], full_payload['name'])
        self.assertEqual(data['required'], full_payload['required'])
        self.assertEqual(data['display'], full_payload['display'])
        self.assertEqual(data['display_replace'], full_payload['display_replace'])
        self.assertEqual(data['display_as_link'], full_payload['display_as_link'])
        self.assertEqual(data['influence_reference'], full_payload['influence_reference'])

    def test_get(self):
        self.post(self.url, {'name' : "Property 1"})
        self.post(self.url, {'name' : "Property 2"})
        response = client.get(self.url)
        properties = ProjectSubmissionProperty.objects.order_by('-pk')
        serializer = ProjectSubmissionPropertySerializer(properties, many=True)
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

class ProjectSubmissionPropertyApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project", "test-project")
        self.project_id = data['id']
        create_url = reverse('api_project_submission_properties', kwargs={'project_id' : self.project_id})

        response, data = self.post(create_url, {'name' : "Property 1"})
        self.property_1_id = data['id']
        self.url_1 = reverse('api_project_submission_property', kwargs={'project_id' : self.project_id, 'property_id' : self.property_1_id})
        self.property_1 = ProjectSubmissionProperty.objects.get(id=self.property_1_id)

        response, data = self.post(create_url, {'name' : "Property 2"})
        self.property_2_id = data['id']
        self.url_2 = reverse('api_project_submission_property', kwargs={'project_id' : self.project_id, 'property_id' : self.property_2_id})
        self.property_2 = ProjectSubmissionProperty.objects.get(id=self.property_2_id)

    def test_get(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = ProjectSubmissionPropertySerializer(self.property_1)
        self.assertEqual(response.data, serializer.data)

        response = client.get(self.url_2)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = ProjectSubmissionPropertySerializer(self.property_2)
        self.assertEqual(response.data, serializer.data)

    def test_get_invalid(self):
        response = client.get(reverse('api_project_submission_property', kwargs={'project_id' : "invalid", 'property_id' : self.property_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = client.get(reverse('api_project_submission_property', kwargs={'project_id' : self.project_id, 'property_id' : 123}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_modify(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        new_name = "Property 1 New Name"
        response.data['name'] = new_name
        response, data = self.put(self.url_1, response.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        property_1 = ProjectSubmissionProperty.objects.get(id=self.property_1_id)
        self.assertEqual(property_1.name, new_name)

    def test_delete_project(self):
        response = client.delete(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Project.objects.count(), 1)

class SubmissionsApiTest(ApiTestCase):
    """ Test module for submissions"""

    def setUp(self):
        super().setUp()
        self.project_name = "Submission Project"
        self.project_slug = "submission-project"
        _, data = self.create_project(self.project_name, self.project_slug)
        self.project_id = data['id']

        self.invalid_project_slug = "does-not-exist"
        self.invalid_project_id = "123"

        self.url = reverse('api_project_submissions', kwargs={'project_id' : self.project_id})

    def test_create(self):
        # Create with project slug
        response, data = self.create_submission(project_id=self.project_slug)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Submission.objects.count(), 1)
        self.assertEqual(data['id'], 1)

        response, _ = self.create_submission(project_id=self.invalid_project_slug)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(Submission.objects.count(), 1)

        # Create with project ID
        response, data = self.create_submission(project_id=self.project_id)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Submission.objects.count(), 2)
        self.assertEqual(data['id'], 2)

        response, _ = self.create_submission(project_id=self.invalid_project_id)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(Submission.objects.count(), 2)

    def test_create_with_info(self):
        response, data = self.create_submission(project_id=self.project_id, info={"Key": "Value"})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Submission.objects.count(), 1)
        self.assertEqual(data['id'], 1)

    def test_create_with_unique_info(self):
        response, data = self.create_submission(project_id=self.project_id, info={"Key": "123", "Unique Key": "456"}, unique_key="Unique Key")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Submission.objects.count(), 1)
        self.assertEqual(data['id'], 1)

        response, data = self.create_submission(project_id=self.project_id, info={"Key": "123", "Unique Key": "456"}, unique_key="Unique Key")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(Submission.objects.count(), 1)

        response, data = self.create_submission(project_id=self.project_id, info={"Key": "123", "Unique Key": "789"}, unique_key="Unique Key")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Submission.objects.count(), 2)
        self.assertEqual(data['id'], 2)

    def test_create_with_required_info(self):
        create_property_url = reverse('api_project_submission_properties', kwargs={'project_id' : self.project_id})
        response, data = self.post(create_property_url, {'name' : "Property1", "required" : True})

        # Create with only required info
        response, data = self.create_submission(project_id=self.project_id, info={"Property1": "Value"})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Submission.objects.count(), 1)
        self.assertEqual(data['id'], 1)

        # Create with additional info
        response, data = self.create_submission(project_id=self.project_id, info={"Property1": "Value", "Property2": "Other Value"})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Submission.objects.count(), 2)
        self.assertEqual(data['id'], 2)

        # Create with missing info
        response, data = self.create_submission(project_id=self.project_id, info={"Property2": "Other Value"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Submission.objects.count(), 2)

    def test_create_force_create_date(self):
        created = datetime.datetime(year=2020, month=11, day=17, hour=14, minute=44, tzinfo=datetime.timezone(+datetime.timedelta(hours=1)))
        payload = {
            'created': created.isoformat()
        }
        response, data = self.post(self.url, payload)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Submission.objects.count(), 1)
        submission = Submission.objects.first()
        self.assertEqual(submission.created, created)

    def test_get(self):
        self.create_submission(project_id=self.project_id, info={"Key": "Value"})
        self.create_submission(project_id=self.project_id, info={"Key": "Value"})
        response = client.get(self.url)
        submissions = Submission.objects.order_by('-pk')
        serializer = SubmissionSerializer(submissions, many=True, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_get_query(self):
        self.create_submission(project_id=self.project_id, info={"Key": "Value 1"})
        self.create_submission(project_id=self.project_id, info={"Key": "Value 1"})
        self.create_submission(project_id=self.project_id, info={"Key": "Value 2"})

        response = client.get(self.url, {"info__Key": "Value 1"})
        submissions = Submission.objects.filter(info__Key="Value 1").order_by('-pk')
        serializer = SubmissionSerializer(submissions, many=True, context={"request": response.wsgi_request})
        self.assertEqual(len(response.data), 2)
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = client.get(self.url, {"info__Key": "Value 2"})
        submissions = Submission.objects.filter(info__Key="Value 2").order_by('-pk')
        serializer = SubmissionSerializer(submissions, many=True, context={"request": response.wsgi_request})
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = client.get(self.url, {"info__Key": "ValueDoesNotExit"})
        self.assertEqual(len(response.data), 0)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = client.get(self.url, {"info__KeyDoesNotExist": "Value 1"})
        self.assertEqual(len(response.data), 0)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

class SubmissionApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project", "test-project")
        self.project_id = data['id']

        _, data = self.create_submission(project_id=self.project_id, info={"Key": "Value"})
        self.submission_1_id = data['id']
        self.url_1 = reverse('api_project_submission', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_1_id})
        self.submission_1 = Submission.objects.get(id=self.submission_1_id)

        _, data = self.create_submission(project_id=self.project_id, info={"Key": "Value"})
        self.submission_2_id = data['id']
        self.url_2 = reverse('api_project_submission', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_2_id})
        self.submission_2 = Submission.objects.get(id=self.submission_2_id)

    def test_get(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = SubmissionSerializer(self.submission_1, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)

        response = client.get(self.url_2)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = SubmissionSerializer(self.submission_2, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)

    def test_get_invalid(self):
        response = client.get(reverse('api_project_submission', kwargs={'project_id' : "invalid", 'submission_id' : self.submission_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = client.get(reverse('api_project_submission', kwargs={'project_id' : self.project_id, 'submission_id' : 123}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_modify(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        new_info = copy.deepcopy(response.data['info'])
        new_info["Key"] = "Other Value"
        new_info["Key2"] = "Second Value"
        response.data['info'] = new_info
        response, data = self.put(self.url_1, response.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        submission_1 = Submission.objects.get(id=self.submission_1_id)
        self.assertEqual(submission_1.info, new_info)

        # Try setting status to something else ...
        response.data['status'] = 'broken'
        response, data = self.put(self.url_1, response.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # ... but status stays unchanged
        submission_1 = Submission.objects.get(id=self.submission_1_id)
        self.assertEqual(submission_1.status, 'unknown')

    def test_delete_project(self):
        response = client.delete(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Project.objects.count(), 1)

class SubmissionTestResultsApiTest(ApiTestCase):
    """ Test module for submitting test results via the API """

    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project", "test-project")
        self.project_id = data['id']
        _, data = self.create_submission(project_id=self.project_id)
        self.submission_id = data['id']

        self.url = reverse('api_project_submission_tests', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_id})

        self.small_valid_payload = {
            "name": "UNIT_TEST",
            "measurements":[
                {
                    "name": "parameter1",
                    "value" : {
                        "data" : 5,
                        "type" : "integer"
                    },
                },
            ],
        }

        self.large_valid_payload = {
            "name": "UNIT_TEST",
            "measurements":[
                {
                    "name": "parameter1",
                    "value" : {
                        "data" : 1,
                        "type" : "integer"
                    },
                },
                {
                    "name": "parameter2",
                    "value" : {
                        "data" : 2,
                        "type" : "float"
                    },
                },
                {
                    "name": "parameter3",
                    "value" : {
                        "data" : 3.4,
                        "type" : "float"
                    },
                },
                {
                    "name": "parameter4",
                    "value" : {
                        "data" : "some value",
                        "type" : "string"
                    },
                },
                {
                    "name": "parameter5",
                    "value" : {
                        "data" : "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAAXNSR0IArs4c6QAAAARnQU1BAACxjwv8YQUAAAAJcEhZcwAADsMAAA7DAcdvqGQAAAAVSURBVBhXY2BQ+/+fAQj+//9V8B8AJIUGjCXQWGcAAAAASUVORK5CYII=",
                        "type" : "image"
                    },
                },
                {
                    "name": "parameter6",
                    "value" : {
                        "data" : {
                            "shape" : [ 2 ],
                            "entries" : [
                                { "data" : 1.0, "type" : "float" },
                                { "data" : 2.0, "type" : "float" },
                            ]
                        },
                        "type" : "ndarray"
                    },
                },
                {
                    "name": "parameter7",
                    "value" : {
                        "data" : {
                            "shape" : [ 2, 3 ],
                            "entries" : [
                                { "data" : 1.0, "type" : "float" },
                                { "data" : 2.0, "type" : "float" },
                                { "data" : 3.0, "type" : "float" },
                                { "data" : 4.0, "type" : "float" },
                                { "data" : 5.0, "type" : "float" },
                                { "data" : 6.0, "type" : "float" },
                            ]
                        },
                        "type" : "ndarray"
                    },
                },
                {
                    "name": "parameter8",
                    "value" : {
                        "data" : "P400DT3H5.5M",
                        "type" : "duration"
                    },
                },
            ],
        }

    def test_create(self):
        response, data = self.post(self.url, self.small_valid_payload)
        self.assertEqual(TestResult.objects.count(), 1)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(data['id'], 1)
        self.assertEqual(data['name'], self.small_valid_payload['name'])
        self.assertEqual(data['status'], "unknown")
        self.assertEqual(data['measurements'][0]["name"], self.small_valid_payload['measurements'][0]["name"])
        self.assertEqual(data['measurements'][0]["value"], self.small_valid_payload['measurements'][0]["value"])

        submission = Submission.objects.get(id=self.submission_id)
        self.assertEqual(submission.status, 'unknown')

        response, data = self.post(self.url, self.large_valid_payload)
        self.assertEqual(TestResult.objects.count(), 2)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(data['id'], 2)
        self.assertEqual(data['name'], self.large_valid_payload['name'])
        self.assertEqual(data['status'], "unknown")
        for i in range(len(self.large_valid_payload['measurements'])):
            self.assertEqual(data['measurements'][i]["name"], self.large_valid_payload['measurements'][i]["name"])
            self.assertEqual(data['measurements'][i]["value"], self.large_valid_payload['measurements'][i]["value"])

        submission = Submission.objects.get(id=self.submission_id)
        self.assertEqual(submission.status, 'unknown')

        payload = copy.deepcopy(self.small_valid_payload)
        payload['measurements'][0]["name"]   = 'UNSTABLE_TEST'
        payload['measurements'][0]["status"] = 'unstable'
        response, data = self.post(self.url, payload)
        self.assertEqual(TestResult.objects.count(), 3)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(data['id'], 3)
        self.assertEqual(data['name'], payload['name'])
        self.assertEqual(data['status'], "unstable")
        self.assertEqual(data['measurements'][0]["name"], payload['measurements'][0]["name"])
        self.assertEqual(data['measurements'][0]["value"], payload['measurements'][0]["value"])
        self.assertEqual(data['measurements'][0]["status"], payload['measurements'][0]["status"])

        submission = Submission.objects.get(id=self.submission_id)
        self.assertEqual(submission.status, 'unstable')

        payload = copy.deepcopy(self.small_valid_payload)
        payload['measurements'][0]["name"]   = 'FAILED_TEST'
        payload['measurements'][0]["status"] = 'failed'
        response, data = self.post(self.url, payload)
        self.assertEqual(TestResult.objects.count(), 4)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(data['id'], 4)
        self.assertEqual(data['name'], payload['name'])
        self.assertEqual(data['status'], "failed")
        self.assertEqual(data['measurements'][0]["name"], payload['measurements'][0]["name"])
        self.assertEqual(data['measurements'][0]["value"], payload['measurements'][0]["value"])
        self.assertEqual(data['measurements'][0]["status"], payload['measurements'][0]["status"])

        submission = Submission.objects.get(id=self.submission_id)
        self.assertEqual(submission.status, 'failed')

    def test_create_invalid(self):
        missing_name_payload = {
            "measurements": []
        }
        response, data = self.post(self.url, missing_name_payload)
        self.assertEqual(TestResult.objects.count(), 0)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        invalid_payload = {
            "name": "UNIT_TEST",
            "measurements": [
                {
                    "name": "parameter1",
                }
            ],
        }

        response, data = self.post(self.url, invalid_payload)
        self.assertEqual(TestResult.objects.count(), 0)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        invalid_payload["measurements"][0]["value"] = { 'data' : 'not_a_number', 'type' : 'integer' }
        response, data = self.post(self.url, invalid_payload)
        self.assertEqual(TestResult.objects.count(), 0)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        invalid_payload["measurements"][0]["value"] = { 'data' : 1.23, 'type' : 'integer' }
        response, data = self.post(self.url, invalid_payload)
        self.assertEqual(TestResult.objects.count(), 0)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        invalid_payload["measurements"][0]["value"] = { 'data' : 'not_a_number', 'type' : 'float' }
        response, data = self.post(self.url, invalid_payload)
        self.assertEqual(TestResult.objects.count(), 0)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        invalid_payload["measurements"][0]["value"] = { 'data' : 'not_a_timedelta', 'type' : 'duration' }
        response, data = self.post(self.url, invalid_payload)
        self.assertEqual(TestResult.objects.count(), 0)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        invalid_payload["measurements"][0]["value"] = { 'data' : 1.0, 'type' : 'float' }
        invalid_payload["measurements"][0]["status"] = 'invalid_status'
        response, data = self.post(self.url, invalid_payload)
        self.assertEqual(TestResult.objects.count(), 0)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        invalid_payload["measurements"] = {}
        response, data = self.post(self.url, invalid_payload)
        self.assertEqual(TestResult.objects.count(), 0)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_force_create_date(self):
        created = datetime.datetime(year=2020, month=11, day=17, hour=14, minute=44, tzinfo=datetime.timezone(+datetime.timedelta(hours=1)))
        payload = copy.deepcopy(self.small_valid_payload)
        payload['created'] = created.isoformat()
        response, data = self.post(self.url, payload)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(TestResult.objects.count(), 1)
        test_result = TestResult.objects.first()
        self.assertEqual(test_result.created, created)

    def test_get(self):
        response, data = self.post(self.url, self.small_valid_payload)
        response = client.get(self.url)
        tests = TestResult.objects.order_by('-pk')
        serializer = TestResultSerializer(tests, many=True, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

class SubmissionTestResultApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project", "test-project")
        self.project_id = data['id']
        _, data = self.create_submission(project_id=self.project_id)
        self.submission_id = data['id']
        create_url = reverse('api_project_submission_tests', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_id})

        response, data = self.post(create_url, {'name' : 'Test 1', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 1, 'type' : 'integer'}}]})
        self.test_1_id = data['id']
        self.url_1 = reverse('api_project_submission_test', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_id, 'test_id' : self.test_1_id})
        self.test_1 = TestResult.objects.get(id=self.test_1_id)
        self.url_1_mes = reverse('api_project_test_measurements', kwargs={'project_id' : self.project_id, 'test_id' : self.test_1_id})

        response, data = self.post(create_url, {'name' : 'Test 2', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 1, 'type' : 'integer'}}]})
        self.test_2_id = data['id']
        self.url_2 = reverse('api_project_submission_test', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_id, 'test_id' : self.test_2_id})
        self.test_2 = TestResult.objects.get(id=self.test_2_id)

        response, data = self.post(create_url, {'name' : 'Test 3'})
        self.test_3_id = data['id']
        self.url_3 = reverse('api_project_submission_test', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_id, 'test_id' : self.test_3_id})
        self.test_3 = TestResult.objects.get(id=self.test_3_id)

    def test_get(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = TestResultSerializer(self.test_1, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)

        response = client.get(self.url_2)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = TestResultSerializer(self.test_2, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)

        response = client.get(self.url_3)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = TestResultSerializer(self.test_3, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)

    def test_get_invalid(self):
        response = client.get(reverse('api_project_submission_test', kwargs={'project_id' : "invalid", 'submission_id' : self.submission_id, 'test_id' : self.test_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = client.get(reverse('api_project_submission_test', kwargs={'project_id' : self.project_id, 'submission_id' : 123, 'test_id' : self.test_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        
        response = client.get(reverse('api_project_submission_test', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_id, 'test_id' : 123}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_modify(self):
        test_response = client.get(self.url_1)
        self.assertEqual(test_response.status_code, status.HTTP_200_OK)

        submission = Submission.objects.get(id=self.submission_id)
        self.assertEqual(submission.status, 'unknown')

        # Change name
        new_name = "Test 1 New Name"
        test_response.data['name'] = new_name
        test_response, data = self.put(self.url_1, test_response.data)
        self.assertEqual(test_response.status_code, status.HTTP_200_OK)

        test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(test_1.name, new_name)
        self.assertEqual(test_1.status, "unknown")
        submission = Submission.objects.get(id=self.submission_id)
        self.assertEqual(submission.status, 'unknown')

        # Add a failed measurement
        new_test_data = {'name' : 'Result2', 'value' : { 'data' : 2, 'type' : 'integer'}, 'status': 'failed'}
        meas_response, data = self.post(self.url_1_mes, new_test_data)
        self.assertEqual(meas_response.status_code, status.HTTP_201_CREATED)
        measurements_1 = self.test_1.measurements.all().order_by('pk')
        self.assertEqual(measurements_1[1].name, new_test_data["name"])
        self.assertEqual(measurements_1[1].status, "FA")

        test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(test_1.status, "failed") # The test is now failed

        submission = Submission.objects.get(id=self.submission_id)
        self.assertEqual(submission.status, 'failed') # Submission is now failed, too

        # Try to upgrade test status
        test_response.data['status'] = "successful"
        test_response, data = self.put(self.url_1, test_response.data)
        self.assertEqual(test_response.status_code, status.HTTP_200_OK)

        test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(test_1.status, "failed") # Stays 'failed', since one result is still 'failed'

        submission = Submission.objects.get(id=self.submission_id)
        self.assertEqual(submission.status, 'failed') # Submission stays 'failed', too

        # Modify with better statuses for results
        meas_1_1_url = reverse('api_project_test_measurement', kwargs={'project_id' : self.project_id, 'test_id' : self.test_1_id, 'meas_id' : measurements_1[0].id})
        meas_1_2_url = reverse('api_project_test_measurement', kwargs={'project_id' : self.project_id, 'test_id' : self.test_1_id, 'meas_id' : measurements_1[1].id})
        meas_response = client.get(meas_1_1_url)
        self.assertEqual(meas_response.status_code, status.HTTP_200_OK)
        meas_response.data['status'] = "successful"
        meas_response, data = self.put(meas_1_1_url, meas_response.data)
        self.assertEqual(meas_response.status_code, status.HTTP_200_OK)

        meas_response = client.get(meas_1_2_url)
        self.assertEqual(meas_response.status_code, status.HTTP_200_OK)
        meas_response.data['status'] = "successful"
        meas_response, data = self.put(meas_1_2_url, meas_response.data)
        self.assertEqual(meas_response.status_code, status.HTTP_200_OK)

        test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(test_1.name, new_name)
        self.assertEqual(test_1.status, "failed") # Stays 'failed'.

        submission = Submission.objects.get(id=self.submission_id)
        self.assertEqual(submission.status, 'failed') # Submission stays failed, too

        # Now, try to upgrade test status again
        test_response.data['status'] = "successful"
        test_response, data = self.put(self.url_1, test_response.data)
        self.assertEqual(test_response.status_code, status.HTTP_200_OK)

        test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(test_1.status, "successful") # Has been improved now!

        submission = Submission.objects.get(id=self.submission_id)
        self.assertEqual(submission.status, 'unknown') # Submission is 'unknown' again, due to other tests in it

        # Or, try to downgrade test status
        test_response.data['status'] = "broken"
        test_response, data = self.put(self.url_1, test_response.data)
        self.assertEqual(test_response.status_code, status.HTTP_200_OK)

        test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(test_1.status, "broken")

        submission = Submission.objects.get(id=self.submission_id)
        self.assertEqual(submission.status, 'broken')

    def test_modify_partial(self):
        expected_name = self.test_2.name
        expected_results = copy.deepcopy(self.test_2.measurements)
        expected_submission = self.test_2.submission

        # Update name only
        new_name = "Test 2 New Name"
        response, data = self.patch(self.url_2, {'name' : new_name})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        expected_name = new_name
        test_2_new = TestResult.objects.get(id=self.test_2_id)
        self.assertEqual(test_2_new.name, expected_name)
        self.assertEqual(test_2_new.measurements, expected_results)
        self.assertEqual(test_2_new.submission, expected_submission)

        # # Update existing results value
        # new_value = 135
        # response, data = self.patch(self.url_2, {'measurements' : [{'name' : 'Result1', 'value' : { 'data' : new_value, 'type' : 'integer'}}]})
        # self.assertEqual(response.status_code, status.HTTP_200_OK)

        # expected_results[0]['value']['data'] = new_value
        # test_2_new = TestResult.objects.get(id=self.test_2_id)
        # self.assertEqual(test_2_new.name, expected_name)
        # self.assertEqual(test_2_new.measurements, expected_results)
        # self.assertEqual(test_2_new.submission, expected_submission)

        # # Update new result entry
        # new_results_entry = {'name' : 'Result2', 'value' : { 'data' : 2, 'type' : 'integer'}}
        # response, data = self.patch(self.url_2, {'measurements' : [new_results_entry]})
        # self.assertEqual(response.status_code, status.HTTP_200_OK)

        # new_results_entry['reference'] = None
        # new_results_entry['status'] = 'unknown'
        # expected_results.append(new_results_entry)
        # test_2_new = TestResult.objects.get(id=self.test_2_id)
        # self.assertEqual(test_2_new.name, expected_name)
        # self.assertEqual(test_2_new.measurements, expected_results)
        # self.assertEqual(test_2_new.submission, expected_submission)

    def test_delete(self):
        submission = Submission.objects.get(id=self.submission_id)
        self.assertEqual(submission.status, 'unknown')

        response = client.delete(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(TestResult.objects.count(), 2)

        # Set second test to failed, then delete it and make sure the
        # submission status was adjusted accordingly
        response, data = self.patch(self.url_2, {'status' : 'failed'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        submission = Submission.objects.get(id=self.submission_id)
        self.assertEqual(submission.status, 'failed')

        response = client.delete(self.url_2)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(TestResult.objects.count(), 1)

        submission = Submission.objects.get(id=self.submission_id)
        self.assertEqual(submission.status, 'skip')

class TestResultHistoryApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project", "test-project")
        self.project_id = data['id']
        property_url = reverse('api_project_submission_properties', kwargs={'project_id' : self.project_id})
        self.post(property_url, {
            'name' : "Property1",
            'required' : True,
            'influence_reference' : True,
        })

        _, data = self.create_submission(project_id=self.project_id, info={"Property1": "Value1", "Property2": "Value1"})
        self.submission_1_id = data['id']
        create_url_1 = reverse('api_project_submission_tests', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_1_id})
        _, data = self.post(create_url_1, {'name' : 'Test 1', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 1, 'type' : 'integer'}}]})
        self.test_1_id = data['id']
        self.test_1 = TestResult.objects.get(id=self.test_1_id)

        time.sleep(1e-6) # Wait a microsecond to make sure the next test has another 'created' date
        _, data = self.create_submission(project_id=self.project_id, info={"Property1": "Value1", "Property2": "Value2"})
        self.submission_2_id = data['id']
        create_url_2 = reverse('api_project_submission_tests', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_2_id})
        _, data = self.post(create_url_2, {'name' : 'Test 1', 'measurements' : [{'name' : 'Result2', 'value' : { 'data' : 2, 'type' : 'integer'}}]})
        self.test_2_id = data['id']
        self.test_2 = TestResult.objects.get(id=self.test_2_id)

        time.sleep(1e-6) # Wait a microsecond to make sure the next test has another 'created' date
        _, data = self.create_submission(project_id=self.project_id, info={"Property1": "Value1", "Property2": "Value3"})
        self.submission_3_id = data['id']
        create_url_3 = reverse('api_project_submission_tests', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_3_id})
        _, data = self.post(create_url_3, {'name' : 'Test 1', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 3, 'type' : 'integer'}}]})
        self.test_3_id = data['id']
        self.test_3 = TestResult.objects.get(id=self.test_3_id)

        time.sleep(1e-6) # Wait a microsecond to make sure the next test has another 'created' date
        _, data = self.create_submission(project_id=self.project_id, info={"Property1": "Value2", "Property2": "Value4"})
        self.submission_4_id = data['id']
        create_url_4 = reverse('api_project_submission_tests', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_4_id})
        _, data = self.post(create_url_4, {'name' : 'Test 1', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 3, 'type' : 'integer'}}]})
        self.test_4_id = data['id']
        self.test_4 = TestResult.objects.get(id=self.test_4_id)

        self.url_1 = reverse('api_project_submission_test_measurement_history', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_1_id, 'test_id' : self.test_1_id})
        self.url_2 = reverse('api_project_submission_test_measurement_history', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_2_id, 'test_id' : self.test_2_id})
        self.url_3 = reverse('api_project_submission_test_measurement_history', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_3_id, 'test_id' : self.test_3_id})
        self.url_4 = reverse('api_project_submission_test_measurement_history', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_4_id, 'test_id' : self.test_4_id})

    def test_get(self):
        expected_data = [{
            'value_source' : self.test_3.id,
            'date' : self.test_3.created,
            'value' : self.test_3.measurements.first().get_value(),
            'reference' : self.test_3.measurements.first().get_reference(),
            'status' : StatusField._from_internal.get(self.test_3.measurements.first().status, self.test_3.measurements.first().status),
            'reference_source' : self.test_3.measurements.first().reference_source_id,
        },
        {
            'value_source' : self.test_2.id,
            'date' : self.test_2.created,
        },
        {
            'value_source' : self.test_1.id,
            'date' : self.test_1.created,
            'value' : self.test_1.measurements.first().get_value(),
            'reference' : self.test_1.measurements.first().get_reference(),
            'status' : StatusField._from_internal.get(self.test_1.measurements.first().status, self.test_1.measurements.first().status),
            'reference_source' : self.test_1.measurements.first().reference_source_id,
        }]

        response = client.get(self.url_1, {"measurement_name": "Result1"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, expected_data)

        # same tests in other submissions with same properties should give same results
        response = client.get(self.url_2, {"measurement_name": "Result1"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, expected_data)

        response = client.get(self.url_3, {"measurement_name": "Result1"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, expected_data)

    def test_get_limit(self):
        expected_data = [{
            'value_source' : self.test_3.id,
            'date' : self.test_3.created,
            'value' : self.test_3.measurements.first().get_value(),
            'reference' : self.test_3.measurements.first().get_reference(),
            'status' : StatusField._from_internal.get(self.test_3.measurements.first().status, self.test_3.measurements.first().status),
            'reference_source' : self.test_3.measurements.first().reference_source_id,
        },
        {
            'value_source' : self.test_2.id,
            'date' : self.test_2.created,
        }]

        response = client.get(self.url_1, {"measurement_name": "Result1", "limit" : 2})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, expected_data)

    def test_empty(self):
        response = client.get(self.url_1, {"measurement_name": "Does not exist"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        expected_data = [{
            'value_source' : self.test_3.id,
            'date' : self.test_3.created
        },
        {
            'value_source' : self.test_2.id,
            'date' : self.test_2.created
        },
        {
            'value_source' : self.test_1.id,
            'date' : self.test_1.created
        }]
        self.assertEqual(response.data, expected_data)

    def test_get_invalid(self):
        response = client.get(reverse('api_project_submission_test_measurement_history', kwargs={'project_id' : "invalid", 'submission_id' : self.submission_1_id, 'test_id' : self.test_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = client.get(reverse('api_project_submission_test_measurement_history', kwargs={'project_id' : self.project_id, 'submission_id' : 123, 'test_id' : self.test_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = client.get(reverse('api_project_submission_test_measurement_history', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_1_id, 'test_id' : 123}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

class ProjectTestResultsApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project", "test-project")
        self.project_id = data['id']
        _, data = self.create_submission(project_id=self.project_id)
        self.submission_id_1 = data['id']
        _, data = self.create_submission(project_id=self.project_id)
        self.submission_id_2 = data['id']

        self.url = reverse('api_project_tests', kwargs={'project_id' : self.project_id})

        create_1_url = reverse('api_project_submission_tests', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_id_1})
        create_2_url = reverse('api_project_submission_tests', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_id_2})

        response, data = self.post(create_1_url, {'name' : 'Test 1', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 1, 'type' : 'integer'}}]})
        response, data = self.post(create_1_url, {'name' : 'Test 2', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 2, 'type' : 'integer'}}]})
        response, data = self.post(create_2_url, {'name' : 'Test 1', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 3, 'type' : 'integer'}}]})

    def test_get(self):
        response = client.get(self.url)
        tests = TestResult.objects.order_by('-pk')
        serializer = TestResultSerializer(tests, many=True, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

class ProjectTestResultApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project", "test-project")
        self.project_id = data['id']
        _, data = self.create_submission(project_id=self.project_id)
        self.submission_id_1 = data['id']
        _, data = self.create_submission(project_id=self.project_id)
        self.submission_id_2 = data['id']

        create_1_url = reverse('api_project_submission_tests', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_id_1})
        create_2_url = reverse('api_project_submission_tests', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_id_2})

        response, data = self.post(create_1_url, {'name' : 'Test 1', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 1, 'type' : 'integer'}}]})
        self.test_1_id = data['id']
        self.url_1 = reverse('api_project_test', kwargs={'project_id' : self.project_id, 'test_id' : self.test_1_id})
        self.test_1 = TestResult.objects.get(id=self.test_1_id)

        response, data = self.post(create_2_url, {'name' : 'Test 2', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 1, 'type' : 'integer'}}]})
        self.test_2_id = data['id']
        self.url_2 = reverse('api_project_test', kwargs={'project_id' : self.project_id, 'test_id' : self.test_2_id})
        self.test_2 = TestResult.objects.get(id=self.test_2_id)

    def test_get(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = TestResultSerializer(self.test_1, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)

        response = client.get(self.url_2)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = TestResultSerializer(self.test_2, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)

    def test_get_invalid(self):
        response = client.get(reverse('api_project_test', kwargs={'project_id' : "invalid", 'test_id' : self.test_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        
        response = client.get(reverse('api_project_test', kwargs={'project_id' : self.project_id, 'test_id' : 123}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_modify(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        new_name = "Test 1 New Name"
        response.data['name'] = new_name
        # new_test_data = {'name' : 'Result2', 'value' : { 'data' : 2, 'type' : 'integer'}}
        # response.data['measurements'].append(new_test_data)
        response, data = self.put(self.url_1, response.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(test_1.name, new_name)
        # self.assertEqual(test_1.measurements[1]["name"], new_test_data["name"])
        # self.assertEqual(test_1.measurements[1]["value"], new_test_data["value"])

    def test_delete(self):
        response = client.delete(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(TestResult.objects.count(), 1)

class ProjectTestResultMeasurementsApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project", "test-project")
        self.project_id = data['id']
        _, data = self.create_submission(project_id=self.project_id)
        self.submission_id_1 = data['id']

        create_1_url = reverse('api_project_submission_tests', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_id_1})

        response, data = self.post(create_1_url, {'name' : 'Test 1', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 1, 'type' : 'integer'}}]})
        self.test_1_id = data['id']
        self.url_1 = reverse('api_project_test_measurements', kwargs={'project_id' : self.project_id, 'test_id' : self.test_1_id})
        self.test_1 = TestResult.objects.get(id=self.test_1_id)

        response, data = self.post(create_1_url, {'name' : 'Test 2', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 1, 'type' : 'integer'}}, {'name' : 'Result2', 'value' : { 'data' : 1.23, 'type' : 'float'}}]})
        self.test_2_id = data['id']
        self.url_2 = reverse('api_project_test_measurements', kwargs={'project_id' : self.project_id, 'test_id' : self.test_2_id})
        self.test_2 = TestResult.objects.get(id=self.test_2_id)

        response, data = self.post(create_1_url, {'name' : 'Test 3'})
        self.test_3_id = data['id']
        self.url_3 = reverse('api_project_test_measurements', kwargs={'project_id' : self.project_id, 'test_id' : self.test_3_id})
        self.test_3 = TestResult.objects.get(id=self.test_3_id)

    def test_create(self):
        # Initially, the test has one measurement and status is unknown.
        self.assertEqual(self.test_1.measurements.count(), 1)
        self.assertEqual(self.test_1.status, "unknown")

        # Create measurement without status, which should not change the test status.
        response, data = self.post(self.url_1, {'name' : 'New Result 1', 'value' : { 'data' : 1, 'type' : 'integer'}})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(self.test_1.measurements.count(), 2)
        self.assertEqual(self.test_1.status, "unknown")

        # Create failed measurement, which should set the test status to failed.
        response, data = self.post(self.url_1, {'name' : 'New Result 2', 'status' : 'failed', 'value' : { 'data' : 1, 'type' : 'integer'}})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(self.test_1.measurements.count(), 3)
        self.assertEqual(self.test_1.status, "failed")

        # Create measurement with both value and reference.
        response, data = self.post(self.url_1, {'name' : 'New Result 3', 'status' : 'failed', 'value' : { 'data' : 42, 'type' : 'integer'}, 'reference' : { 'data' : 1.23, 'type' : 'float'}})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(self.test_1.measurements.count(), 4)
        self.assertEqual(self.test_1.status, "failed")

        # Create measurement with reference only.
        response, data = self.post(self.url_1, {'name' : 'New Result 4', 'status' : 'unknown', 'value' : None, 'reference' : { 'data' : 1.23, 'type' : 'float'}})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(self.test_1.measurements.count(), 5)
        self.assertEqual(self.test_1.status, "failed")

    def test_timeseries_value_and_reference_roundtrip_and_deduplicate(self):
        value = {
            'type': 'timeseries',
            'data': {
                'x': [0.0, 1.0],
                'y': [2.5, 3.5],
            },
        }
        create_test_url = reverse(
            'api_project_submission_tests',
            kwargs={
                'project_id': self.project_id,
                'submission_id': self.submission_id_1,
            },
        )
        response, nested_data = self.post(create_test_url, {
            'name': 'Nested time series',
            'measurements': [{
                'name': 'Time series',
                'value': value,
                'reference': value,
            }],
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(nested_data['measurements'][0]['value'], value)
        self.assertEqual(nested_data['measurements'][0]['reference'], value)

        response, data = self.post(self.url_1, {
            'name': 'Time series',
            'value': value,
            'reference': value,
        })

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(data['value'], value)
        self.assertEqual(data['reference'], value)

        measurement = self.test_1.measurements.get(name='Time series')
        self.assertEqual(measurement.time_series_value_id, measurement.time_series_reference_id)
        self.assertEqual(measurement.time_series_value.points.count(), 2)
        self.assertEqual(
            measurement.time_series_value_id,
            TestMeasurement.objects.get(
                name='Time series',
                test_result__name='Nested time series',
            ).time_series_value_id,
        )
        self.assertEqual(TestMeasurementTimeSeries.objects.count(), 1)
        self.assertEqual(measurement.get_value(), value)
        self.assertEqual(measurement.get_reference(), value)

        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            next(item for item in response.data if item['name'] == 'Time series')['value'],
            value,
        )

    def test_rejects_mismatched_timeseries_axes(self):
        invalid_values = [
            {
                'name': 'Mismatched time series',
                'data': {'x': [0.0, 1.0], 'y': [2.0]},
            },
            {
                'name': 'Boolean time series coordinate',
                'data': {'x': [True], 'y': [2.0]},
            },
            {
                'name': 'Non-finite time series coordinate',
                'data': {'x': [float('nan')], 'y': [2.0]},
            },
        ]
        for invalid_value in invalid_values:
            response, _ = self.post(self.url_1, {
                'name': invalid_value['name'],
                'value': {
                    'type': 'timeseries',
                    'data': invalid_value['data'],
                },
            })

            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertFalse(
                self.test_1.measurements.filter(name=invalid_value['name']).exists()
            )
        self.assertEqual(TestMeasurementTimeSeries.objects.count(), 0)

    def test_get(self):
        response = client.get(self.url_1)
        measurements_1 = self.test_1.measurements.all().order_by('pk')
        serializer = TestMeasurementSerializer(measurements_1, many=True, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = client.get(self.url_2)
        measurements_2 = self.test_2.measurements.all().order_by('pk')
        serializer = TestMeasurementSerializer(measurements_2, many=True, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = client.get(self.url_3)
        self.assertEqual(response.data, [])
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Measurement without a value
        measurement_1 = TestMeasurement.objects.create(test_result=self.test_3, name="Result1", data_reference={'data': 1, 'type': 'integer'})
        response = client.get(self.url_3)
        serializer = TestMeasurementSerializer([measurement_1], many=True, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Measurement with no value and no reference
        measurement_2 = TestMeasurement.objects.create(test_result=self.test_3, name="Result2")
        response = client.get(self.url_3)
        serializer = TestMeasurementSerializer([measurement_1, measurement_2], many=True, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_get_by_name(self):
        response = client.get(self.url_2, {'name': 'Result2'})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['name'], 'Result2')

        response = client.get(self.url_2, {'name': 'Missing'})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])


class ProjectTestResultMeasurementApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project", "test-project")
        self.project_id = data['id']
        _, data = self.create_submission(project_id=self.project_id)
        self.submission_id_1 = data['id']

        create_1_url = reverse('api_project_submission_tests', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_id_1})

        response, data = self.post(create_1_url, {'name' : 'Test 1', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 1, 'type' : 'integer'}}]})
        self.test_1_id = data['id']
        self.test_1 = TestResult.objects.get(id=self.test_1_id)
        self.test_1_measurement_1_id = data['measurements'][0]['id']
        self.test_1_measurement_1 = TestMeasurement.objects.get(id=self.test_1_measurement_1_id)
        self.url_1 = reverse('api_project_test_measurement', kwargs={'project_id' : self.project_id, 'test_id' : self.test_1_id, 'meas_id' : self.test_1_measurement_1_id})

        response, data = self.post(create_1_url, {'name' : 'Test 2', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 1, 'type' : 'integer'}}, {'name' : 'Result2', 'value' : { 'data' : 1.23, 'type' : 'float'}}]})
        self.test_2_id = data['id']
        self.test_2 = TestResult.objects.get(id=self.test_2_id)
        self.test_2_measurement_1_id = data['measurements'][0]['id']
        self.test_2_measurement_2_id = data['measurements'][1]['id']
        self.test_2_measurement_1 = TestMeasurement.objects.get(id=self.test_2_measurement_1_id)
        self.test_2_measurement_2 = TestMeasurement.objects.get(id=self.test_2_measurement_2_id)
        self.url_2 = reverse('api_project_test_measurement', kwargs={'project_id' : self.project_id, 'test_id' : self.test_2_id, 'meas_id' : self.test_2_measurement_1_id})
        self.url_2_2 = reverse('api_project_test_measurement', kwargs={'project_id' : self.project_id, 'test_id' : self.test_2_id, 'meas_id' : self.test_2_measurement_2_id})

        response, data = self.post(create_1_url, {'name' : 'Test 3'})
        self.test_3_id = data['id']
        self.url_3 = reverse('api_project_test_measurements', kwargs={'project_id' : self.project_id, 'test_id' : self.test_3_id})
        self.test_3 = TestResult.objects.get(id=self.test_3_id)

    def test_get(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = TestMeasurementSerializer(self.test_1_measurement_1, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)

        response = client.get(self.url_2)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = TestMeasurementSerializer(self.test_2_measurement_1, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)

        response = client.get(self.url_2_2)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = TestMeasurementSerializer(self.test_2_measurement_2, context={"request": response.wsgi_request})
        self.assertEqual(response.data, serializer.data)

    def test_get_invalid(self):
        response = client.get(reverse('api_project_test_measurement', kwargs={'project_id' : "invalid", 'test_id' : self.test_1_id, 'meas_id' : self.test_1_measurement_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = client.get(reverse('api_project_test_measurement', kwargs={'project_id' : self.project_id, 'test_id' : 123, 'meas_id' : self.test_1_measurement_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = client.get(reverse('api_project_test_measurement', kwargs={'project_id' : self.project_id, 'test_id' : self.test_1_id, 'meas_id' : 123}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = client.get(reverse('api_project_test_measurement', kwargs={'project_id' : self.project_id, 'test_id' : self.test_1_id, 'meas_id' : self.test_2_measurement_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_modify(self):
        test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(test_1.status, "unknown")

        submission = Submission.objects.get(id=self.submission_id_1)
        self.assertEqual(submission.status, "unknown")

        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response.data['name'] = "New Result"
        response.data['status'] = "failed"
        response.data['value'] = {'data': 2, 'type': 'integer'}
        response, data = self.put(self.url_1, response.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        measurement = TestMeasurement.objects.get(id=self.test_1_measurement_1_id)
        self.assertEqual(measurement.name, "New Result")
        self.assertEqual(measurement.status, "FA")
        self.assertEqual(measurement.data_value, {'data': 2, 'type': 'integer'})

        test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(test_1.status, "failed")

        submission = Submission.objects.get(id=self.submission_id_1)
        self.assertEqual(submission.status, "failed")

    def test_modify_partial(self):
        response, data = self.patch(self.url_1, {'name': 'Partially Updated Result'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        measurement = TestMeasurement.objects.get(id=self.test_1_measurement_1_id)
        self.assertEqual(measurement.name, 'Partially Updated Result')
        self.assertEqual(measurement.status, 'UK')
        self.assertEqual(measurement.data_value, {'data': 1, 'type': 'integer'})

        response, data = self.patch(self.url_1, {'status': 'failed'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        measurement = TestMeasurement.objects.get(id=self.test_1_measurement_1_id)
        self.assertEqual(measurement.name, 'Partially Updated Result')
        self.assertEqual(measurement.status, 'FA')

        test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(test_1.status, 'failed')

        submission = Submission.objects.get(id=self.submission_id_1)
        self.assertEqual(submission.status, 'failed')

        response, data = self.patch(self.url_1, {'value': {'data': 3, 'type': 'integer'}})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        measurement = TestMeasurement.objects.get(id=self.test_1_measurement_1_id)
        self.assertEqual(measurement.name, 'Partially Updated Result')
        self.assertEqual(measurement.status, 'FA')
        self.assertEqual(measurement.data_value, {'data': 3, 'type': 'integer'})

    def test_changing_value_type_replaces_timeseries(self):
        value = {
            'type': 'timeseries',
            'data': {'x': [0.0, 1.0], 'y': [2.0, 3.0]},
        }
        response, _ = self.patch(self.url_1, {'value': value})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        measurement = TestMeasurement.objects.get(id=self.test_1_measurement_1_id)
        self.assertIsNotNone(measurement.time_series_value_id)
        self.assertIsNone(measurement.data_value)
        self.assertIsNone(measurement.image_value_id)

        response, _ = self.patch(self.url_1, {
            'value': {'data': 4, 'type': 'integer'},
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        measurement.refresh_from_db()
        self.assertIsNone(measurement.time_series_value_id)
        self.assertEqual(measurement.data_value, {'data': 4, 'type': 'integer'})

    def test_delete(self):
        response = client.delete(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(TestMeasurement.objects.filter(id=self.test_1_measurement_1_id).exists())
        self.assertEqual(self.test_1.measurements.count(), 0)

        test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(test_1.status, 'unknown')

        submission = Submission.objects.get(id=self.submission_id_1)
        self.assertEqual(submission.status, 'unknown')

        response = client.delete(self.url_2)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(TestMeasurement.objects.filter(id=self.test_2_measurement_1_id).exists())
        self.assertEqual(self.test_2.measurements.count(), 1)

    def test_delete_failed_measurement_improves_status(self):
        measurements_url = reverse('api_project_test_measurements', kwargs={'project_id': self.project_id, 'test_id': self.test_1_id})
        response, data = self.post(measurements_url, {
            'name': 'Failed Result',
            'value': {'data': 2, 'type': 'integer'},
            'status': 'failed',
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        failed_measurement_id = data['id']
        failed_measurement_url = reverse('api_project_test_measurement', kwargs={
            'project_id': self.project_id,
            'test_id': self.test_1_id,
            'meas_id': failed_measurement_id,
        })

        test_1 = TestResult.objects.get(id=self.test_1_id)
        self.assertEqual(test_1.status, 'failed')
        submission = Submission.objects.get(id=self.submission_id_1)
        self.assertEqual(submission.status, 'failed')

        response = client.delete(failed_measurement_url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        test_1.refresh_from_db()
        self.assertEqual(test_1.status, 'unknown')
        submission.refresh_from_db()
        self.assertEqual(submission.status, 'unknown')

class TestMeasurementImageSerializerTests(TestCase):
    # TODO: move this test to some better place

    def test_validate_reuses_image_using_digest_lookup(self):
        image_data = 'aGVsbG8='

        with CaptureQueriesContext(connection) as queries:
            attrs = TestMeasurementSerializer().validate({
                'image_value': image_data,
                'image_reference': image_data,
            })

        self.assertEqual(attrs['image_value'].pk, attrs['image_reference'].pk)
        self.assertEqual(TestMeasurementImage.objects.count(), 1)
        image_selects = [
            query['sql'].lower()
            for query in queries
            if query['sql'].lstrip().lower().startswith('select')
        ]
        self.assertEqual(len(image_selects), 2)
        self.assertTrue(all('md5sum' in query for query in image_selects))
        self.assertTrue(all('data' not in query.split(' where ', 1)[-1] for query in image_selects))

class ReferenceSetsApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        # Create simple project without properties
        _, data = self.create_project("Test Project 1", "test-project-1")
        self.project_1_id = data['id']
        self.project_1 = Project.objects.get(id=self.project_1_id)
        self.url_1 = reverse('api_project_references', kwargs={'project_id' : self.project_1_id})

        # Create project with some properties
        _, data = self.create_project("Test Project 2", "test-project-2")
        self.project_2_id = data['id']
        self.project_2 = Project.objects.get(id=self.project_2_id)
        self.url_2 = reverse('api_project_references', kwargs={'project_id' : self.project_2_id})
        property_url = reverse('api_project_submission_properties', kwargs={'project_id' : self.project_2_id})
        self.post(property_url, {
            'name' : "Property 1",
            'required' : True,
            'influence_reference' : True,
        })
        self.post(property_url, {
            'name' : "Property 2",
            'required' : True,
            'influence_reference' : True,
        })
        self.post(property_url, {
            'name' : "Property 3",
            'influence_reference' : False,
        })

    def test_create_empty(self):
        response, data = self.post(self.url_1, {'property_values' : {}})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ReferenceSet.objects.count(), 1)
        self.assertEqual(self.project_1.reference_sets.count(), 1)

        response, data = self.post(self.url_2, {'property_values' : {}})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ReferenceSet.objects.count(), 2)
        self.assertEqual(self.project_2.reference_sets.count(), 1)

    def test_create_non_empty(self):
        response, data = self.post(self.url_1, {'property_values' : {"Property 1" : "Value 1"}})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ReferenceSet.objects.count(), 1)
        self.assertEqual(self.project_1.reference_sets.count(), 1)

        response, data = self.post(self.url_2, {'property_values' : {"Property 1" : "Value 1"}})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ReferenceSet.objects.count(), 2)
        self.assertEqual(self.project_2.reference_sets.count(), 1)

    def test_create_non_unique(self):
        response, data = self.post(self.url_1, {'property_values' : {"Property 1" : "Value 1", "Property 2" : "Value 2"}})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ReferenceSet.objects.count(), 1)
        self.assertEqual(self.project_1.reference_sets.count(), 1)

        with transaction.atomic():
            response, data = self.post(self.url_1, {'property_values' : {"Property 1" : "Value 1", "Property 2" : "Value 2"}})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(ReferenceSet.objects.count(), 1)
        self.assertEqual(self.project_1.reference_sets.count(), 1)

        with transaction.atomic():
            response, data = self.post(self.url_1, {'property_values' : {"Property 2" : "Value 2", "Property 1" : "Value 1"}})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(ReferenceSet.objects.count(), 1)
        self.assertEqual(self.project_1.reference_sets.count(), 1)

    def test_create_force_create_date(self):
        created = datetime.datetime(year=2020, month=11, day=17, hour=14, minute=44, tzinfo=datetime.timezone(+datetime.timedelta(hours=1)))
        payload = {
            'created': created.isoformat(),
            'property_values' : {}
        }
        response, data = self.post(self.url_1, payload)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.project_1.reference_sets.count(), 1)
        reference_set = self.project_1.reference_sets.first()
        self.assertEqual(reference_set.created, created)

    def test_get(self):
        self.post(self.url_1, {'property_values' : {}})
        self.post(self.url_1, {'property_values' : {"Property 1" : "Value 1"}})
        self.post(self.url_2, {'property_values' : {"Property 1" : "Value 1"}})
        response = client.get(self.url_1)
        reference_sets = self.project_1.reference_sets.order_by('-pk')
        serializer = ReferenceSetSerializer(reference_sets, many=True)
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = client.get(self.url_2)
        reference_sets = self.project_2.reference_sets.order_by('-pk')
        serializer = ReferenceSetSerializer(reference_sets, many=True)
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_get_query(self):
        _, data = self.post(self.url_2, {'property_values' : {"Property 1" : "Value 1", "Property 2" : "Value 1", "Property 3" : "Value 1"}})
        reference_set_1 = self.project_2.reference_sets.get(id=data['id'])
        serializer_1 = ReferenceSetSerializer(reference_set_1)
        _, data = self.post(self.url_2, {'property_values' : {"Property 1" : "Value 1", "Property 2" : "Value 2", "Property 3" : "Value 2"}})
        reference_set_2 = self.project_2.reference_sets.get(id=data['id'])
        serializer_2 = ReferenceSetSerializer(reference_set_2)
        _, data = self.post(self.url_2, {'property_values' : {"Property 1" : "Value 2", "Property 2" : "Value 2", "Property 3" : "Value 3"}})
        reference_set_3 = self.project_2.reference_sets.get(id=data['id'])
        serializer_3 = ReferenceSetSerializer(reference_set_3)

        # Filter for 'Property 1' only:
        # we should get two results
        response = client.get(self.url_2, {"Property 1" : "Value 1"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)
        self.assertEqual(response.data[0], serializer_2.data)
        self.assertEqual(response.data[1], serializer_1.data)

        # Filter for 'Property 1' and 'Property 2':
        # we should get a single result
        response = client.get(self.url_2, {"Property 1" : "Value 1", "Property 2" : "Value 2"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0], serializer_2.data)

        # Filter for 'Property 1' and 'Property 2':
        # we should get no results
        response = client.get(self.url_2, {"Property 1" : "Value 1", "Property 2" : "Value 3"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

        # Filter for 'Property 1' and 'Property 3':
        # Since Property 3 does not influence the reference, we still get two results
        response = client.get(self.url_2, {"Property 1" : "Value 1", "Property 3" : "Value 2"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)
        self.assertEqual(response.data[0], serializer_2.data)
        self.assertEqual(response.data[1], serializer_1.data)

class ReferenceSetApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project", "test-project")
        self.project_id = data['id']
        create_url = reverse('api_project_references', kwargs={'project_id' : self.project_id})

        response, data = self.post(create_url, {'property_values' : {}})
        self.reference_set_1_id = data['id']
        self.url_1 = reverse('api_project_reference', kwargs={'project_id' : self.project_id, 'reference_id' : self.reference_set_1_id})
        self.reference_set_1 = ReferenceSet.objects.get(id=self.reference_set_1_id)

        response, data = self.post(create_url, {'property_values' : {"Property 1" : "Value 1", "Property 2" : "Value 1"}})
        self.reference_set_2_id = data['id']
        self.url_2 = reverse('api_project_reference', kwargs={'project_id' : self.project_id, 'reference_id' : self.reference_set_2_id})
        self.reference_set_2 = ReferenceSet.objects.get(id=self.reference_set_2_id)

        response, data = self.post(create_url, {'property_values' : {"Property 1" : "Value 2", "Property 2" : "Value 1"}})
        self.reference_set_3_id = data['id']
        self.url_3 = reverse('api_project_reference', kwargs={'project_id' : self.project_id, 'reference_id' : self.reference_set_3_id})
        self.reference_set_3 = ReferenceSet.objects.get(id=self.reference_set_3_id)

    def test_get(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = ReferenceSetSerializer(self.reference_set_1)
        self.assertEqual(response.data, serializer.data)

        response = client.get(self.url_2)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = ReferenceSetSerializer(self.reference_set_2)
        self.assertEqual(response.data, serializer.data)

        response = client.get(self.url_3)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = ReferenceSetSerializer(self.reference_set_3)
        self.assertEqual(response.data, serializer.data)

    def test_get_invalid(self):
        response = client.get(reverse('api_project_reference', kwargs={'project_id' : "invalid", 'reference_id' : self.reference_set_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = client.get(reverse('api_project_reference', kwargs={'project_id' : self.project_id, 'reference_id' : 123}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_modify(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response.data['property_values']['Property 1'] = "Value 3"
        response, data = self.put(self.url_1, response.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        reference_set = ReferenceSet.objects.get(id=self.reference_set_1_id)
        self.assertEqual(reference_set.property_values, {"Property 1" : "Value 3"})

    def test_modify_non_unique(self):
        response = client.get(self.url_2)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Try to modify reference set 2 to have the same property values as reference set 3
        response.data['property_values'] = self.reference_set_3.property_values
        response, data = self.put(self.url_2, response.data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_delete(self):
        response = client.delete(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(ReferenceSet.objects.count(), 2)

class TestReferencesApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project 1", "test-project-1")
        self.project_id = data['id']
        self.project = Project.objects.get(id=data['id'])
        _, data = self.create_submission(project_id=self.project_id)
        self.submission_id = data['id']

        create_test_url = reverse('api_project_submission_tests', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_id})
        _, data = self.post(create_test_url, {'name' : 'Test 1', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 1, 'type' : 'integer'}}]})
        self.test_1_1_id = data['id']
        self.test_1_1 = TestResult.objects.get(id=self.test_1_1_id)
        _, data = self.post(create_test_url, {'name' : 'Test 1', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 2, 'type' : 'integer'}}]})
        self.test_1_2_id = data['id']
        self.test_1_2 = TestResult.objects.get(id=self.test_1_2_id)
        _, data = self.post(create_test_url, {'name' : 'Test 2', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 1, 'type' : 'integer'}}, {'name' : 'Result2', 'value' : { 'data' : 1.0, 'type' : 'float'}}]})
        self.test_2_1_id = data['id']
        self.test_2_1 = TestResult.objects.get(id=self.test_2_1_id)
        _, data = self.post(create_test_url, {'name' : 'Test 2', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 2, 'type' : 'integer'}}, {'name' : 'Result2', 'value' : { 'data' : 2.0, 'type' : 'float'}}]})
        self.test_2_2_id = data['id']
        self.test_2_2 = TestResult.objects.get(id=self.test_2_2_id)

        create_reference_set_url = reverse('api_project_references', kwargs={'project_id' : self.project_id})
        _, data = self.post(create_reference_set_url, {'property_values' : {}})
        self.reference_set_1_id = data['id']
        self.reference_set_1 = ReferenceSet.objects.get(id=self.reference_set_1_id)

        self.url = reverse('api_project_reference_tests', kwargs={'project_id' : self.project_id, 'reference_id' : self.reference_set_1_id})

    def test_create_empty(self):
        response, data = self.post(self.url, {
            'test_name': 'Test 1',
            'default_source': self.test_1_1_id,
            'measurements': [],
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(TestReference.objects.count(), 1)
        self.assertEqual(self.reference_set_1.test_references.count(), 1)

    def test_create_non_empty(self):
        response, data = self.post(self.url, {
            'test_name': "Test 1",
            'default_source': self.test_1_1_id,
            'measurements': [
                {'name': 'Result1', 'value': {'data': 2, 'type': 'integer'}}
            ],
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(TestReference.objects.count(), 1)
        self.assertEqual(self.reference_set_1.test_references.count(), 1)
        measurement = self.reference_set_1.test_references.first().measurements.get(name='Result1')
        self.assertEqual(measurement.get_value(), {'data': 2, 'type': 'integer'})
        self.assertEqual(measurement.source_id, self.test_1_1_id)
        self.assertEqual(data['measurements'][0]['source'], self.test_1_1_id)

    def test_create_explicit_test_id(self):
        response, _ = self.post(self.url, {
            'test_name': "Test 2",
            'measurements': [
                {
                    'name': 'Result1',
                    'value': {'data': 2, 'type': 'integer'},
                    'source': self.test_2_2_id,
                },
                {
                    'name': 'Result2',
                    'value': {'data': 3.0, 'type': 'float'},
                    'source': self.test_2_1_id,
                },
            ],
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        test_reference = self.reference_set_1.test_references.get(test_name='Test 2')
        self.assertEqual(test_reference.measurements.get(name='Result1').source_id, self.test_2_2_id)
        self.assertEqual(test_reference.measurements.get(name='Result2').source_id, self.test_2_1_id)

    def test_create_only_explicit_test_id(self):
        response, _ = self.post(self.url, {
            'test_name': "Test 2",
            'measurements': [
                {
                    'name': 'Result1',
                    'value': {'data': 2, 'type': 'integer'},
                    'source': self.test_2_2_id,
                },
                {
                    'name': 'Result2',
                    'value': {'data': 3.0, 'type': 'float'},
                    'source': self.test_2_1_id,
                },
            ],
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.reference_set_1.test_references.get(test_name='Test 2').measurements.count(), 2)

    def test_create_default_and_explicit_test_id(self):
        response, _ = self.post(self.url, {
            'test_name': "Test 2",
            'default_source': self.test_2_1_id,
            'measurements': [
                {
                    'name': 'Result1',
                    'value': {'data': 2, 'type': 'integer'},
                    'source': self.test_2_2_id,
                },
                {'name': 'Result2', 'value': {'data': 3.0, 'type': 'float'}},
            ],
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        test_reference = self.reference_set_1.test_references.get(test_name='Test 2')
        self.assertEqual(test_reference.measurements.get(name='Result1').source_id, self.test_2_2_id)
        self.assertEqual(test_reference.measurements.get(name='Result2').source_id, self.test_2_1_id)

    def test_create_null_value(self):
        response, _ = self.post(self.url, {
            'test_name': "Test 1",
            'default_source': self.test_1_1_id,
            'measurements': [{'name': 'Result1', 'value': None}],
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        measurement = self.reference_set_1.test_references.first().measurements.get(name='Result1')
        self.assertIsNone(measurement.get_value())
        self.assertEqual(measurement.source_id, self.test_1_1_id)

    def test_create_image_value(self):
        response, _ = self.post(self.url, {
            'test_name': "Test 1",
            'default_source': self.test_1_1_id,
            'measurements': [{
                'name': 'Screenshot',
                'value': {'data': 'aW1hZ2U=', 'type': 'image'},
            }],
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        measurement = self.reference_set_1.test_references.first().measurements.get(name='Screenshot')
        self.assertEqual(measurement.get_value(), {'data': 'aW1hZ2U=', 'type': 'image'})

    def test_timeseries_value_reuses_test_measurement_series(self):
        value = {
            'type': 'timeseries',
            'data': {'x': [0.0, 1.0], 'y': [2.0, 4.0]},
        }
        measurements_url = reverse(
            'api_project_test_measurements',
            kwargs={'project_id': self.project_id, 'test_id': self.test_1_1_id},
        )
        response, measurement_data = self.post(measurements_url, {
            'name': 'Time series',
            'value': value,
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        response, reference_data = self.post(self.url, {
            'test_name': 'Test 1',
            'default_source': self.test_1_1_id,
            'measurements': [
                {'name': 'Time series', 'value': value},
            ],
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(reference_data['measurements'][0]['value'], value)

        test_measurement = TestMeasurement.objects.get(id=measurement_data['id'])
        reference_measurement = self.reference_set_1.test_references.get(
            test_name='Test 1',
        ).measurements.get(name='Time series')
        self.assertEqual(
            test_measurement.time_series_value_id,
            reference_measurement.time_series_value_id,
        )
        self.assertEqual(TestMeasurementTimeSeries.objects.count(), 1)

        reference_detail_url = reverse(
            'api_project_reference_test',
            kwargs={
                'project_id': self.project_id,
                'reference_id': self.reference_set_1_id,
                'test_id': reference_data['id'],
            },
        )
        response, _ = self.patch(reference_detail_url, {
            'measurements': [{
                'name': 'Time series',
                'value': {'data': 8, 'type': 'integer'},
            }],
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        reference_measurement.refresh_from_db()
        self.assertIsNone(reference_measurement.time_series_value_id)
        self.assertEqual(
            reference_measurement.get_value(),
            {'data': 8, 'type': 'integer'},
        )

    def test_create_missing_test_id(self):
        response, _ = self.post(self.url, {
            'test_name': "Test 2",
            'measurements': [
                {'name': 'Result1', 'value': {'data': 2, 'type': 'integer'}}
            ],
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(TestReference.objects.count(), 0)
        self.assertEqual(self.reference_set_1.test_references.count(), 0)

    def test_create_invalid(self):
        response, _ = self.post(self.url, {'test_name': "Test 2", 'measurements': {}})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        response, _ = self.post(self.url, {
            'test_name': "Test 2",
            'measurements': [
                {'name': 'Result1', 'source': self.test_2_2_id}
            ],
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(TestReference.objects.count(), 0)
        self.assertEqual(self.reference_set_1.test_references.count(), 0)

    def test_create_non_unique(self):
        response, _ = self.post(self.url, {
            'test_name': "Test 1",
            'default_source': self.test_1_1_id,
            'measurements': [],
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(TestReference.objects.count(), 1)
        self.assertEqual(self.reference_set_1.test_references.count(), 1)

        with transaction.atomic():
            response, _ = self.post(self.url, {
                'test_name': "Test 1",
                'default_source': self.test_1_1_id,
                'measurements': [],
            })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(TestReference.objects.count(), 1)
        self.assertEqual(self.reference_set_1.test_references.count(), 1)

    def test_create_force_create_date(self):
        created = datetime.datetime(year=2020, month=11, day=17, hour=14, minute=44, tzinfo=datetime.timezone(+datetime.timedelta(hours=1)))
        payload = {
            'test_name': "Test 1",
            'default_source': self.test_1_1_id,
            'measurements': [],
            'created': created.isoformat()
        }
        response, _ = self.post(self.url, payload)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.reference_set_1.test_references.count(), 1)
        test_reference = self.reference_set_1.test_references.first()
        self.assertEqual(test_reference.created, created)

    def test_get(self):
        self.post(self.url, {
            'test_name': "Test 1",
            'default_source': self.test_1_1_id,
            'measurements': [
                {'name': 'Result1', 'value': {'data': 2, 'type': 'integer'}}
            ],
        })
        self.post(self.url, {
            'test_name': "Test 2",
            'default_source': self.test_2_1_id,
            'measurements': [
                {'name': 'Result1', 'value': {'data': 2, 'type': 'integer'}},
                {'name': 'Result2', 'value': {'data': 3.0, 'type': 'float'}},
            ],
        })
        response = client.get(self.url)
        test_references = self.reference_set_1.test_references.order_by('-pk')
        serializer = TestReferenceSerializer(test_references, many=True)
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_get_query(self):
        self.post(self.url, {
            'test_name': "Test 1",
            'default_source': self.test_1_1_id,
            'measurements': [
                {'name': 'Result1', 'value': {'data': 2, 'type': 'integer'}}
            ],
        })
        self.post(self.url, {
            'test_name': "Test 2",
            'default_source': self.test_2_1_id,
            'measurements': [
                {'name': 'Result1', 'value': {'data': 2, 'type': 'integer'}},
                {'name': 'Result2', 'value': {'data': 3.0, 'type': 'float'}},
            ],
        })

        response = client.get(self.url, {"test_name" : "Test 1"})
        test_references = self.reference_set_1.test_references.filter(test_name='Test 1').order_by('-pk')
        serializer = TestReferenceSerializer(test_references, many=True)
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = client.get(self.url, {"test_name" : "Test 2"})
        test_references = self.reference_set_1.test_references.filter(test_name='Test 2').order_by('-pk')
        serializer = TestReferenceSerializer(test_references, many=True)
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        response = client.get(self.url, {"test_name" : "DoesNotExit"})
        self.assertEqual(response.data, [])
        self.assertEqual(response.status_code, status.HTTP_200_OK)

class TestReferenceApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project 1", "test-project-1")
        self.project_id = data['id']
        self.project = Project.objects.get(id=data['id'])
        _, data = self.create_submission(project_id=self.project_id)
        self.submission_id = data['id']

        create_test_url = reverse('api_project_submission_tests', kwargs={'project_id' : self.project_id, 'submission_id' : self.submission_id})
        _, data = self.post(create_test_url, {'name' : 'Test 1', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 1, 'type' : 'integer'}}]})
        self.test_1_id = data['id']
        self.test_1 = TestResult.objects.get(id=self.test_1_id)
        _, data = self.post(create_test_url, {'name' : 'Test 2', 'measurements' : [{'name' : 'Result1', 'value' : { 'data' : 1, 'type' : 'integer'}}, {'name' : 'Result2', 'value' : { 'data' : 1.0, 'type' : 'float'}}]})
        self.test_2_id = data['id']
        self.test_2 = TestResult.objects.get(id=self.test_2_id)

        create_reference_set_url = reverse('api_project_references', kwargs={'project_id' : self.project_id})
        _, data = self.post(create_reference_set_url, {'property_values' : {}})
        self.reference_set_1_id = data['id']
        self.reference_set_1 = ReferenceSet.objects.get(id=self.reference_set_1_id)

        create_test_reference_url = reverse('api_project_reference_tests', kwargs={'project_id' : self.project_id, 'reference_id' : self.reference_set_1_id})
        _, data = self.post(create_test_reference_url, {
            'test_name': "Test 1",
            'default_source': self.test_1_id,
            'measurements': [
                {'name': 'Result1', 'value': {'data': 2, 'type': 'integer'}}
            ],
        })
        self.test_reference_1_id = data['id']
        self.test_reference_1 = TestReference.objects.get(id=self.test_reference_1_id)
        _, data = self.post(create_test_reference_url, {
            'test_name': "Test 2",
            'default_source': self.test_2_id,
            'measurements': [
                {'name': 'Result1', 'value': {'data': 2, 'type': 'integer'}},
                {'name': 'Result2', 'value': {'data': 3.0, 'type': 'float'}},
            ],
        })
        self.test_reference_2_id = data['id']
        self.test_reference_2 = TestReference.objects.get(id=self.test_reference_2_id)

        self.url_1 = reverse('api_project_reference_test', kwargs={'project_id' : self.project_id, 'reference_id' : self.reference_set_1_id, 'test_id' : self.test_reference_1_id})
        self.url_2 = reverse('api_project_reference_test', kwargs={'project_id' : self.project_id, 'reference_id' : self.reference_set_1_id, 'test_id' : self.test_reference_2_id})

    def test_get(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = TestReferenceSerializer(self.test_reference_1)
        self.assertEqual(response.data, serializer.data)

        response = client.get(self.url_2)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = TestReferenceSerializer(self.test_reference_2)
        self.assertEqual(response.data, serializer.data)

    def test_get_invalid(self):
        response = client.get(reverse('api_project_reference_test', kwargs={'project_id' : "invalid", 'reference_id' : self.reference_set_1_id, 'test_id' : self.test_reference_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = client.get(reverse('api_project_reference_test', kwargs={'project_id' : self.project_id, 'reference_id' : 123, 'test_id' : self.test_reference_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        
        response = client.get(reverse('api_project_reference_test', kwargs={'project_id' : self.project_id, 'reference_id' : self.reference_set_1_id, 'test_id' : 123}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_modify(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = copy.deepcopy(response.data)
        data['default_source'] = self.test_1_id
        data['measurements'].append({
            'name': 'Result2',
            'value': {'data': 3, 'type': 'integer'},
        })
        response, data = self.put(self.url_1, data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        test_reference_1 = TestReference.objects.get(id=self.test_reference_1_id)
        self.assertEqual(
            test_reference_1.measurements.get(name='Result2').get_value(),
            {'data': 3, 'type': 'integer'},
        )

    def test_update_new(self):
        data = {
            'default_source': self.test_1_id,
            'measurements': [
                {'name': 'Result2', 'value': {'data': 3, 'type': 'integer'}}
            ],
        }
        response, data = self.patch(self.url_1, data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        test_reference_1 = TestReference.objects.get(id=self.test_reference_1_id)
        self.assertEqual(test_reference_1.measurements.count(), 2)
        self.assertEqual(test_reference_1.measurements.get(name='Result2').get_value(), {'data': 3, 'type': 'integer'})
        self.assertEqual(test_reference_1.measurements.get(name='Result2').source_id, self.test_1_id)

    def test_update_change(self):
        data = {
            'default_source': self.test_1_id,
            'measurements': [
                {'name': 'Result1', 'value': {'data': 3, 'type': 'integer'}}
            ],
        }
        response, data = self.patch(self.url_1, data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        test_reference_1 = TestReference.objects.get(id=self.test_reference_1_id)
        self.assertEqual(test_reference_1.measurements.get(name='Result1').get_value(), {'data': 3, 'type': 'integer'})
        self.assertEqual(test_reference_1.measurements.get(name='Result1').source_id, self.test_1_id)

    def test_update_change_to_null(self):
        data = {
            'default_source': self.test_1_id,
            'measurements': [{'name': 'Result1', 'value': None}],
        }
        response, data = self.patch(self.url_1, data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        test_reference_1 = TestReference.objects.get(id=self.test_reference_1_id)
        self.assertIsNone(test_reference_1.measurements.get(name='Result1').get_value())

    def test_update_remove(self):
        data = {'measurements': [{'name': 'Result1', 'delete': True}]}
        response, data = self.patch(self.url_2, data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        test_reference_2 = TestReference.objects.get(id=self.test_reference_2_id)
        self.assertFalse(test_reference_2.measurements.filter(name='Result1').exists())
        self.assertEqual(
            test_reference_2.measurements.get(name='Result2').get_value(),
            {'data': 3.0, 'type': 'float'},
        )

    def test_delete(self):
        response = client.delete(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(TestReference.objects.count(), 1)

class WebhooksApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project 1", "test-project-1")
        self.project_1_id = data['id']
        self.project_1 = Project.objects.get(id=self.project_1_id)
        self.url_1 = reverse('api_project_webhooks', kwargs={'project_id' : self.project_1_id})

        _, data = self.create_project("Test Project 2", "test-project-2")
        self.project_2_id = data['id']
        self.project_2 = Project.objects.get(id=self.project_2_id)
        self.url_2 = reverse('api_project_webhooks', kwargs={'project_id' : self.project_2_id})

    def test_create(self):
        response, data = self.post(self.url_1, {'name' : "Hook 1", 'url' : 'http://example.com/webhook', 'secret_token' : 'token' })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Webhook.objects.count(), 1)
        self.assertEqual(self.project_1.webhooks.count(), 1)

        response, data = self.post(self.url_2, {'name' : "Hook 2", 'url' : 'http://example.com/webhook', 'secret_token' : 'token' })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Webhook.objects.count(), 2)
        self.assertEqual(self.project_2.webhooks.count(), 1)

    def test_create_invalid(self):
        response, data = self.post(self.url_1, {'name' : "Hook 1", 'url' : 'Not A Valid URL', 'secret_token' : 'token' })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Webhook.objects.count(), 0)
        self.assertEqual(self.project_1.webhooks.count(), 0)

    def test_get(self):
        self.post(self.url_1, {'name' : "Hook 1", 'url' : 'http://example.com/webhook/1', 'secret_token' : 'token' })
        self.post(self.url_1, {'name' : "Hook 2", 'url' : 'http://example.com/webhook/2', 'secret_token' : 'token' })
        self.post(self.url_2, {'name' : "Hook 1", 'url' : 'http://example.com/webhook/3', 'secret_token' : 'token' })
        response = client.get(self.url_1)
        webhooks = self.project_1.webhooks.order_by('-pk')
        serializer = WebhookSerializer(webhooks, many=True)
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = client.get(self.url_2)
        webhooks = self.project_2.webhooks.order_by('-pk')
        serializer = WebhookSerializer(webhooks, many=True)
        self.assertEqual(response.data, serializer.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

class WebhookApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, data = self.create_project("Test Project 1", "test-project-1")
        self.project_id = data['id']
        create_url = reverse('api_project_webhooks', kwargs={'project_id' : self.project_id})

        response, data = self.post(create_url, {'name' : "Hook 1", 'url' : 'http://example.com/webhook/1', 'secret_token' : 'token1' })
        self.webhook_1_id = data['id']
        self.url_1 = reverse('api_project_webhook', kwargs={'project_id' : self.project_id, 'webhook_id' : self.webhook_1_id})
        self.webhook_1 = Webhook.objects.get(id=self.webhook_1_id)

        response, data = self.post(create_url, {'name' : "Hook 2", 'url' : 'http://example.com/webhook/2', 'secret_token' : 'token2' })
        self.webhook_2_id = data['id']
        self.url_2 = reverse('api_project_webhook', kwargs={'project_id' : self.project_id, 'webhook_id' : self.webhook_2_id})
        self.webhook_2 = Webhook.objects.get(id=self.webhook_2_id)

    def test_get(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = WebhookSerializer(self.webhook_1)
        self.assertEqual(response.data, serializer.data)

        response = client.get(self.url_2)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        serializer = WebhookSerializer(self.webhook_2)
        self.assertEqual(response.data, serializer.data)

    def test_get_invalid(self):
        response = client.get(reverse('api_project_webhook', kwargs={'project_id' : "invalid", 'webhook_id' : self.webhook_1_id}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = client.get(reverse('api_project_webhook', kwargs={'project_id' : self.project_id, 'webhook_id' : 123}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_modify(self):
        response = client.get(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        new_name = "New Hook"
        response.data['name'] = new_name
        response, data = self.put(self.url_1, response.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        webhook = Webhook.objects.get(id=self.webhook_1_id)
        self.assertEqual(webhook.name, new_name)

    def test_modify_invalid_url(self):
        response = client.get(self.url_2)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response.data['url'] = "Not a valid URL"
        response, data = self.put(self.url_2, response.data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_delete(self):
        response = client.delete(self.url_1)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Webhook.objects.count(), 1)
