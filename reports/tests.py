from io import BytesIO
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from django.urls import reverse
from PIL import Image

from .forms import (
    MAX_IMAGE_SIZE,
    OVERSIZED_IMAGE_MESSAGE,
    UNSUPPORTED_IMAGE_MESSAGE,
    IssueForm,
)
from .models import Issue, IssueUpdate, StudentProfile


class CampusFixFlowTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(username='student', password='safe-password-123')
        self.other_student = User.objects.create_user(username='other', password='safe-password-123')
        self.staff = User.objects.create_user(
            username='staff', password='safe-password-123', is_staff=True
        )
        self.issue = Issue.objects.create(
            title='Broken light',
            description='The corridor light is not working.',
            category='Electrical',
            location='Block A',
            priority='High',
            created_by=self.student,
        )

    def issue_payload(self, **overrides):
        payload = {
            'title': 'Leaking tap',
            'description': 'Water is leaking in the washroom.',
            'category': 'Water & Sanitation',
            'location': 'Library',
            'priority': 'Medium',
        }
        payload.update(overrides)
        return payload

    def image_upload(self, name, image_format):
        image_buffer = BytesIO()
        Image.new('RGB', (1, 1), color='blue').save(image_buffer, format=image_format)
        return SimpleUploadedFile(
            name,
            image_buffer.getvalue(),
            content_type=Image.MIME[image_format],
        )

    def post_issue_update(self, status='Resolved', remarks='Bulb replaced.'):
        self.client.force_login(self.staff)
        return self.client.post(
            reverse('update_issue', args=[self.issue.ticket_id]),
            {'status': status, 'resolution_remarks': remarks},
        )

    def test_student_registration(self):
        response = self.client.post(reverse('register'), {
            'full_name': 'New Student',
            'department': 'Computer Engineering',
            'college_name': 'CampusFix Engineering College',
            'email': 'newstudent@example.com',
            'phone_number': '+91 98765 43210',
            'password1': 'CampusFix!StrongPass2026',
            'password2': 'CampusFix!StrongPass2026',
        })

        self.assertRedirects(response, reverse('dashboard'))
        user = User.objects.get(email='newstudent@example.com')
        self.assertFalse(user.is_staff)
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)

    def test_student_login(self):
        response = self.client.post(reverse('student_login'), {
            'username': self.student.username,
            'password': 'safe-password-123',
        })

        self.assertRedirects(response, reverse('dashboard'))
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)

    def test_student_can_submit_an_issue_with_initial_pending_status(self):
        self.client.force_login(self.student)
        response = self.client.post(reverse('report_issue'), self.issue_payload())

        self.assertRedirects(response, reverse('my_issues'))
        issue = Issue.objects.get(title='Leaking tap')
        self.assertEqual(issue.created_by, self.student)
        self.assertEqual(issue.status, 'Pending')
        self.assertTrue(issue.ticket_id)

    def test_invalid_issue_submission_does_not_save(self):
        self.client.force_login(self.student)
        response = self.client.post(
            reverse('report_issue'),
            self.issue_payload(location=''),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('location', response.context['form'].errors)
        self.assertFalse(Issue.objects.filter(title='Leaking tap').exists())

    def test_ticket_ids_are_generated_uniquely(self):
        second_issue = Issue.objects.create(
            title='Broken window',
            description='A window is broken.',
            category='Infrastructure',
            location='Block B',
            created_by=self.student,
        )

        self.assertEqual(self.issue.ticket_id, 'CF-1001')
        self.assertEqual(second_issue.ticket_id, 'CF-1002')
        self.assertEqual(
            Issue.objects.filter(ticket_id__in=[self.issue.ticket_id, second_issue.ticket_id]).count(),
            2,
        )

    def test_image_upload_is_saved_served_and_displayed(self):
        self.client.force_login(self.student)

        payload = self.issue_payload()
        payload['image'] = self.image_upload('campus.png', 'PNG')
        response = self.client.post(reverse('report_issue'), payload)

        self.assertRedirects(response, reverse('my_issues'))
        issue = Issue.objects.get(title='Leaking tap')
        self.addCleanup(issue.image.delete, save=False)
        self.assertTrue(issue.image.name.startswith('issues/'))
        self.assertTrue(issue.image.storage.exists(issue.image.name))
        self.assertEqual(issue.image.url, f'/media/{issue.image.name}')
        with issue.image.open('rb') as saved_image:
            self.assertEqual(saved_image.read(8), b'\x89PNG\r\n\x1a\n')

        detail = self.client.get(reverse('issue_detail', args=[issue.ticket_id]))
        self.assertContains(detail, f'<img class="issue-image img-fluid rounded" src="{issue.image.url}"')

    def test_jpg_upload_is_accepted(self):
        self.client.force_login(self.student)
        payload = self.issue_payload(title='JPG attachment')
        payload['image'] = self.image_upload('campus.jpg', 'JPEG')

        response = self.client.post(reverse('report_issue'), payload)

        self.assertRedirects(response, reverse('my_issues'))
        issue = Issue.objects.get(title='JPG attachment')
        self.addCleanup(issue.image.delete, save=False)
        self.assertEqual(issue.image.name.rsplit('.', 1)[-1], 'jpg')

    def test_unsupported_image_format_is_rejected(self):
        self.client.force_login(self.student)
        payload = self.issue_payload(title='Unsupported attachment')
        payload['image'] = self.image_upload('campus.gif', 'GIF')

        response = self.client.post(reverse('report_issue'), payload)

        self.assertEqual(response.status_code, 200)
        self.assertIn(UNSUPPORTED_IMAGE_MESSAGE, response.context['form'].errors['image'])
        self.assertFalse(Issue.objects.filter(title='Unsupported attachment').exists())

    def test_image_over_10_mb_is_rejected(self):
        oversized_upload = self.image_upload('campus.png', 'PNG')
        oversized_upload.size = MAX_IMAGE_SIZE + 1
        form = IssueForm(
            data=self.issue_payload(title='Oversized attachment'),
            files={'image': oversized_upload},
        )

        self.assertFalse(form.is_valid())
        self.assertIn(OVERSIZED_IMAGE_MESSAGE, form.errors['image'])

    def test_issue_without_image_shows_attachment_message(self):
        self.client.force_login(self.student)

        response = self.client.get(reverse('issue_detail', args=[self.issue.ticket_id]))

        self.assertContains(response, 'No image was uploaded for this issue.')

    def test_student_sees_only_own_issues(self):
        other_issue = Issue.objects.create(
            title='Other student issue',
            description='Private complaint.',
            category='Other',
            location='Block C',
            created_by=self.other_student,
        )
        self.client.force_login(self.student)

        response = self.client.get(reverse('my_issues'))

        self.assertContains(response, self.issue.title)
        self.assertNotContains(response, other_issue.title)

    def test_admin_sees_all_issues(self):
        other_issue = Issue.objects.create(
            title='Other student issue',
            description='Another complaint.',
            category='Other',
            location='Block C',
            created_by=self.other_student,
        )
        self.client.force_login(self.staff)

        response = self.client.get(reverse('manage_issues'))

        self.assertContains(response, self.issue.title)
        self.assertContains(response, other_issue.title)

    def test_admin_dashboard_counts_all_statuses_and_lists_latest_issues(self):
        StudentProfile.objects.create(
            user=self.other_student,
            full_name='Taylor Example',
            department='Civil Engineering',
            college_name='Campus College',
            email='taylor@example.com',
            phone_number='919876543210',
        )
        in_progress_issue = Issue.objects.create(
            title='Network outage',
            description='Network is unavailable.',
            category='IT & Wi-Fi',
            location='Block B',
            created_by=self.other_student,
            status='In Progress',
        )
        resolved_issue = Issue.objects.create(
            title='Broken desk',
            description='Desk repaired.',
            category='Infrastructure',
            location='Room 12',
            created_by=self.other_student,
            status='Resolved',
        )
        Issue.objects.filter(pk=in_progress_issue.pk).update(
            created_at=timezone.now() + timedelta(days=1)
        )

        self.client.force_login(self.staff)
        response = self.client.get(reverse('admin_dashboard'))

        self.assertEqual(response.context['total_issues'], 3)
        self.assertEqual(response.context['pending_issues'], 1)
        self.assertEqual(response.context['progress_issues'], 1)
        self.assertEqual(response.context['resolved_issues'], 1)
        self.assertEqual(response.context['recent_issues'][0], in_progress_issue)
        self.assertContains(response, self.issue.title)
        self.assertContains(response, in_progress_issue.title)
        self.assertContains(response, resolved_issue.title)
        self.assertContains(response, 'Taylor Example')
        self.assertContains(response, 'Student Name')
        self.assertContains(response, 'Submission Date')

    def test_new_complaints_from_different_students_appear_after_dashboard_refresh(self):
        self.client.force_login(self.staff)
        first_response = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(first_response.context['total_issues'], 1)

        self.client.force_login(self.other_student)
        response = self.client.post(
            reverse('report_issue'),
            self.issue_payload(title='New cross-account report'),
        )
        self.assertRedirects(response, reverse('my_issues'))

        self.client.force_login(self.staff)
        refreshed_response = self.client.get(reverse('admin_dashboard'))

        self.assertEqual(refreshed_response.context['total_issues'], 2)
        self.assertEqual(refreshed_response.context['pending_issues'], 2)
        self.assertContains(refreshed_response, 'New cross-account report')

    def test_admin_can_search_by_ticket_or_student_name_and_filter_status(self):
        StudentProfile.objects.create(
            user=self.other_student,
            full_name='Taylor Example',
            department='Civil Engineering',
            college_name='Campus College',
            email='taylor@example.com',
            phone_number='919876543210',
        )
        target_issue = Issue.objects.create(
            title='Drain repair',
            description='Drain is blocked.',
            category='Water & Sanitation',
            location='Block C',
            created_by=self.other_student,
            status='Resolved',
        )
        self.client.force_login(self.staff)

        by_ticket = self.client.get(
            reverse('manage_issues'),
            {'q': target_issue.ticket_id},
        )
        self.assertContains(by_ticket, target_issue.title)
        self.assertNotContains(by_ticket, self.issue.title)

        by_student_and_status = self.client.get(
            reverse('manage_issues'),
            {'q': 'Taylor Example', 'status': 'Resolved'},
        )
        self.assertContains(by_student_and_status, target_issue.title)
        self.assertNotContains(by_student_and_status, self.issue.title)

    def test_admin_can_open_issue_details(self):
        self.client.force_login(self.staff)

        response = self.client.get(reverse('update_issue', args=[self.issue.ticket_id]))

        self.assertContains(response, self.issue.description)
        self.assertContains(response, self.issue.location)

    def test_admin_can_update_status_and_resolution_remarks(self):
        response = self.post_issue_update()

        self.assertRedirects(response, reverse('manage_issues'))
        self.issue.refresh_from_db()
        self.assertEqual(self.issue.status, 'Resolved')
        self.assertEqual(self.issue.resolution_remarks, 'Bulb replaced.')

    def test_admin_status_update_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.staff)
        update_url = reverse('update_issue', args=[self.issue.ticket_id])
        payload = {'status': 'Resolved', 'resolution_remarks': 'Bulb replaced.'}

        self.assertEqual(client.post(update_url, payload).status_code, 403)
        client.get(update_url)
        response = client.post(
            update_url,
            payload,
            HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value,
        )

        self.assertEqual(response.status_code, 302)
        self.issue.refresh_from_db()
        self.assertEqual(self.issue.status, 'Resolved')

    def test_status_change_creates_history(self):
        self.post_issue_update(status='In Progress', remarks='Repair scheduled.')

        update = IssueUpdate.objects.get(issue=self.issue)
        self.assertEqual(update.previous_status, 'Pending')
        self.assertEqual(update.new_status, 'In Progress')
        self.assertEqual(update.resolution_remarks, 'Repair scheduled.')
        self.assertEqual(update.updated_by, self.staff)

    def test_student_sees_updated_status_remarks_and_history(self):
        self.post_issue_update()
        self.client.force_login(self.student)

        response = self.client.get(reverse('issue_detail', args=[self.issue.ticket_id]))

        self.assertContains(response, 'Resolved')
        self.assertContains(response, 'Bulb replaced.')
        self.assertContains(response, 'Status history')

    def test_student_cannot_access_another_students_issue_details(self):
        self.client.force_login(self.other_student)

        response = self.client.get(reverse('issue_detail', args=[self.issue.ticket_id]))

        self.assertEqual(response.status_code, 404)

    def test_student_cannot_access_admin_management_pages(self):
        self.client.force_login(self.student)

        for url in (
            reverse('admin_dashboard'),
            reverse('manage_issues'),
            reverse('update_issue', args=[self.issue.ticket_id]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 302)

    def test_staff_can_view_dashboard_and_issue_management(self):
        self.client.force_login(self.staff)

        self.assertRedirects(self.client.get(reverse('dashboard')), reverse('admin_dashboard'))

        for url in (
            reverse('admin_dashboard'),
            reverse('manage_issues'),
            reverse('update_issue', args=[self.issue.ticket_id]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)


class StudentAuthenticationTests(TestCase):
    password = 'Secure-Campus-2026!'

    def test_root_url_shows_login_choice(self):
        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'registration/login.html')
        self.assertContains(response, 'Student Login')
        self.assertContains(response, 'Admin Login')

    def test_authenticated_root_redirects_to_role_dashboard(self):
        student = User.objects.create_user(username='root-student', password=self.password)
        self.client.force_login(student)

        self.assertRedirects(self.client.get('/'), reverse('dashboard'))

        admin = User.objects.create_user(
            username='root-admin',
            password=self.password,
            is_staff=True,
        )
        self.client.force_login(admin)

        response = self.client.get('/')
        self.assertRedirects(
            response,
            reverse('dashboard'),
            fetch_redirect_response=False,
        )
        self.assertRedirects(
            self.client.get(response.url),
            reverse('admin_dashboard'),
        )

    def registration_payload(self, **overrides):
        payload = {
            'full_name': 'Morgan Student',
            'department': 'Computer Engineering',
            'college_name': 'North Campus College',
            'email': 'morgan@example.com',
            'phone_number': '+91 98765 43210',
            'password1': self.password,
            'password2': self.password,
        }
        payload.update(overrides)
        return payload

    def register_student(self, **overrides):
        return self.client.post(
            reverse('register'),
            self.registration_payload(**overrides),
        )

    def test_login_choice_shows_student_and_admin_options(self):
        response = self.client.get(reverse('login'))

        self.assertContains(response, 'Student Login')
        self.assertContains(response, 'Admin Login')
        self.assertContains(response, reverse('student_login'))
        self.assertContains(response, reverse('admin_login'))
        self.assertContains(response, reverse('register'))
        self.assertNotContains(response, 'Initial administrator setup')

    def test_first_admin_can_register_through_browser(self):
        response = self.client.post(reverse('admin_register'), {
            'full_name': 'Campus Administrator',
            'email': 'admin@example.com',
            'password': self.password,
            'confirm_password': self.password,
        })

        self.assertRedirects(response, reverse('admin_login'))
        admin = User.objects.get(email='admin@example.com')
        self.assertTrue(admin.is_active)
        self.assertTrue(admin.is_staff)
        self.assertFalse(admin.is_superuser)
        self.assertTrue(admin.check_password(self.password))
        self.assertNotEqual(admin.password, self.password)

    def test_second_admin_registration_is_blocked(self):
        User.objects.create_user(
            username='existing-admin',
            email='existing-admin@example.com',
            password=self.password,
            is_staff=True,
        )

        response = self.client.get(reverse('admin_register'))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'Administrator registration is closed', status_code=403)

    @override_settings(ADMIN_SETUP_KEY='campusfix-initial-key')
    def test_admin_registration_requires_configured_setup_key(self):
        payload = {
            'full_name': 'Campus Administrator',
            'email': 'admin@example.com',
            'password': self.password,
            'confirm_password': self.password,
        }
        response = self.client.post(reverse('admin_register'), payload)
        self.assertEqual(response.status_code, 200)
        self.assertIn('setup_key', response.context['form'].errors)
        self.assertFalse(User.objects.filter(email='admin@example.com').exists())

        payload['setup_key'] = 'campusfix-initial-key'
        response = self.client.post(reverse('admin_register'), payload)
        self.assertRedirects(response, reverse('admin_login'))

    def test_registration_creates_user_and_student_profile(self):
        response = self.register_student()

        self.assertRedirects(response, reverse('dashboard'))
        user = User.objects.get(email='morgan@example.com')
        profile = StudentProfile.objects.get(user=user)
        self.assertEqual(profile.full_name, 'Morgan Student')
        self.assertEqual(profile.department, 'Computer Engineering')
        self.assertEqual(profile.college_name, 'North Campus College')
        self.assertEqual(profile.email, 'morgan@example.com')
        self.assertEqual(profile.phone_number, '919876543210')
        self.assertTrue(user.check_password(self.password))
        self.assertNotEqual(user.password, self.password)

    def test_registration_accepts_custom_department(self):
        response = self.register_student(
            department='Other',
            other_department='Environmental Engineering',
        )

        self.assertRedirects(response, reverse('dashboard'))
        profile = StudentProfile.objects.get(email='morgan@example.com')
        self.assertEqual(profile.department, 'Environmental Engineering')

    def test_duplicate_email_is_rejected_case_insensitively(self):
        User.objects.create_user(
            username='existing-student',
            email='morgan@example.com',
            password=self.password,
        )

        response = self.register_student(email='MORGAN@example.com')

        self.assertEqual(response.status_code, 200)
        self.assertIn('email', response.context['form'].errors)
        self.assertEqual(User.objects.filter(email__iexact='morgan@example.com').count(), 1)

    def test_duplicate_phone_number_is_rejected_after_normalization(self):
        user = User.objects.create_user(
            username='existing-student',
            email='existing@example.com',
            password=self.password,
        )
        StudentProfile.objects.create(
            user=user,
            full_name='Existing Student',
            department='Civil Engineering',
            college_name='North Campus College',
            email='existing@example.com',
            phone_number='919876543210',
        )

        response = self.register_student(phone_number='91987-654-3210')

        self.assertEqual(response.status_code, 200)
        self.assertIn('phone_number', response.context['form'].errors)
        self.assertEqual(StudentProfile.objects.filter(phone_number='919876543210').count(), 1)

    def test_password_confirmation_mismatch_is_rejected(self):
        response = self.register_student(password2='Different-Campus-2026!')

        self.assertEqual(response.status_code, 200)
        self.assertIn('password2', response.context['form'].errors)
        self.assertFalse(User.objects.filter(email='morgan@example.com').exists())

    def test_password_validators_check_student_details(self):
        similar_password = 'Morgan Student!2026'
        response = self.register_student(
            password1=similar_password,
            password2=similar_password,
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('password2', response.context['form'].errors)
        self.assertFalse(User.objects.filter(email='morgan@example.com').exists())

    def test_student_can_login_with_email(self):
        self.register_student()
        self.client.logout()

        response = self.client.post(reverse('student_login'), {
            'username': 'morgan@example.com',
            'password': self.password,
            'remember_me': 'on',
        })

        self.assertRedirects(response, reverse('dashboard'))
        self.assertFalse(self.client.session.get_expire_at_browser_close())
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)

    def test_student_can_login_with_phone_number(self):
        self.register_student()
        self.client.logout()

        response = self.client.post(reverse('student_login'), {
            'username': '+91 (98765) 43210',
            'password': self.password,
        })

        self.assertRedirects(response, reverse('dashboard'))
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)

    def test_invalid_password_is_rejected(self):
        self.register_student()
        self.client.logout()

        response = self.client.post(reverse('student_login'), {
            'username': 'morgan@example.com',
            'password': 'incorrect-password',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'The email/phone number or password is incorrect.')

    def test_existing_account_without_profile_can_login_by_email_and_username(self):
        User.objects.create_user(
            username='legacy-student',
            email='legacy@example.com',
            password=self.password,
        )

        for identifier in ('legacy@example.com', 'legacy-student'):
            with self.subTest(identifier=identifier):
                self.client.logout()
                response = self.client.post(reverse('student_login'), {
                    'username': identifier,
                    'password': self.password,
                })
                self.assertRedirects(response, reverse('dashboard'))

    @override_settings(
        DEBUG=False,
        DEMO_ADMIN_USERNAME='demo-admin@example.com',
        DEMO_ADMIN_PASSWORD='Demo-Only-Strong-Password-2026!',
    )
    def test_admin_demo_login_provisions_non_superuser_and_manages_issues(self):
        student = User.objects.create_user(username='demo-student', password=self.password)
        issue = Issue.objects.create(
            title='Demo issue',
            description='Issue for the local admin demo.',
            category='Infrastructure',
            location='Library',
            created_by=student,
        )
        response = self.client.post(reverse('admin_login'), {
            'username': 'DEMO-ADMIN@example.com',
            'password': 'Demo-Only-Strong-Password-2026!',
        })

        self.assertRedirects(response, reverse('admin_dashboard'))
        demo_admin = User.objects.get(username='demo-admin@example.com')
        self.assertTrue(demo_admin.is_active)
        self.assertTrue(demo_admin.is_staff)
        self.assertFalse(demo_admin.is_superuser)
        self.assertFalse(demo_admin.has_usable_password())
        self.assertEqual(
            self.client.session.get('_auth_user_id'),
            str(demo_admin.pk),
        )

        dashboard = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, 'Manage Issues')
        self.assertEqual(self.client.get(reverse('manage_issues')).status_code, 200)

        update_response = self.client.post(
            reverse('update_issue', args=[issue.ticket_id]),
            {'status': 'Resolved', 'resolution_remarks': 'Demo update.'},
        )
        self.assertRedirects(update_response, reverse('manage_issues'))
        issue.refresh_from_db()
        self.assertEqual(issue.status, 'Resolved')
        self.assertEqual(issue.updates.get().updated_by, demo_admin)

    @override_settings(
        DEMO_ADMIN_USERNAME='demo-admin',
        DEMO_ADMIN_PASSWORD='Demo-Only-Strong-Password-2026!',
    )
    def test_admin_demo_login_rejects_wrong_environment_password(self):
        response = self.client.post(reverse('admin_login'), {
            'username': 'demo-admin',
            'password': 'incorrect-password',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'The email/username or password is incorrect.')
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertFalse(User.objects.filter(username='demo-admin').exists())

    @override_settings(
        DEBUG=True,
        DEMO_ADMIN_USERNAME='demo-admin',
        DEMO_ADMIN_PASSWORD='Demo-Only-Strong-Password-2026!',
    )
    def test_demo_admin_does_not_promote_an_existing_student(self):
        student = User.objects.create_user(username='demo-admin', password=self.password)
        response = self.client.post(reverse('admin_login'), {
            'username': 'demo-admin',
            'password': 'Demo-Only-Strong-Password-2026!',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'The configured demo admin account conflicts')
        self.assertNotIn('_auth_user_id', self.client.session)
        student.refresh_from_db()
        self.assertFalse(student.is_staff)

    @override_settings(DEBUG=True)
    def test_unconfigured_demo_credentials_and_legacy_session_flag_do_not_grant_access(self):
        response = self.client.post(reverse('admin_login'), {
            'username': 'any-user',
            'password': 'any-password',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'The email/username or password is incorrect.')
        self.assertNotIn('_auth_user_id', self.client.session)

        session = self.client.session
        session['campusfix_demo_admin'] = True
        session.save()
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code, 302)

    @override_settings(DEBUG=False)
    def test_staff_authentication_still_works_outside_debug(self):
        staff = User.objects.create_user(
            username='production-staff',
            password=self.password,
            is_staff=True,
        )
        response = self.client.post(reverse('admin_login'), {
            'username': staff.username,
            'password': self.password,
        })

        self.assertRedirects(response, reverse('admin_dashboard'))
        self.assertTrue(self.client.session.get('_auth_user_id'))
        self.assertNotIn('campusfix_demo_admin', self.client.session)

    def test_staff_can_login_with_existing_username_on_site_and_admin(self):
        staff = User.objects.create_user(
            username='campus-staff',
            email='staff@example.com',
            password=self.password,
            is_staff=True,
        )

        site_response = self.client.post(reverse('student_login'), {
            'username': staff.username,
            'password': self.password,
        })
        self.assertEqual(site_response.status_code, 200)
        self.assertContains(site_response, 'Administrators must use Admin Login.')
        self.client.logout()

        for identifier in (staff.username, staff.email):
            with self.subTest(identifier=identifier):
                site_response = self.client.post(reverse('admin_login'), {
                    'username': identifier,
                    'password': self.password,
                })
                self.assertRedirects(site_response, reverse('admin_dashboard'))
                self.client.logout()

        admin_login_url = reverse('admin:login')
        admin_login_page = self.client.get(admin_login_url)
        admin_response = self.client.post(admin_login_url, {
            'username': staff.username,
            'password': self.password,
            'next': admin_login_page.context['next'],
        })
        self.assertRedirects(admin_response, reverse('admin:index'))

    def test_unchecked_remember_me_expires_at_browser_close(self):
        self.register_student()
        self.client.logout()

        response = self.client.post(reverse('student_login'), {
            'username': 'morgan@example.com',
            'password': self.password,
        })

        self.assertRedirects(response, reverse('dashboard'))
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_anonymous_users_are_redirected_from_protected_pages(self):
        for url in (reverse('dashboard'), reverse('report_issue'), reverse('my_issues')):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse('login')))
