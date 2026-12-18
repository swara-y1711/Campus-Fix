import hmac
from functools import wraps

from django.conf import settings
from django.contrib.auth import login
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, redirect_to_login
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import (
    AdminAuthenticationForm,
    AdminRegistrationForm,
    EmailOrPhoneAuthenticationForm,
    IssueForm,
    IssueManagementForm,
    StudentRegistrationForm,
)
from .models import Issue, IssueUpdate, StudentProfile


def is_staff_user(user):
    return user.is_active and user.is_staff


def demo_admin_username_matches(username):
    configured_username = settings.DEMO_ADMIN_USERNAME
    return bool(configured_username) and hmac.compare_digest(
        username.strip().casefold().encode('utf-8'),
        configured_username.casefold().encode('utf-8'),
    )


def demo_admin_credentials_match(username, password):
    configured_password = settings.DEMO_ADMIN_PASSWORD
    return (
        demo_admin_username_matches(username)
        and bool(configured_password)
        and hmac.compare_digest(
            password.encode('utf-8'),
            configured_password.encode('utf-8'),
        )
    )


def get_demo_admin_user():
    username = settings.DEMO_ADMIN_USERNAME
    with transaction.atomic():
        user, _created = User.objects.get_or_create(
            username=username,
            defaults={
                'is_active': True,
                'is_staff': True,
                'is_superuser': False,
            },
        )
        if not user.is_active or not user.is_staff or user.is_superuser:
            return None
        if user.has_usable_password():
            user.set_unusable_password()
            user.save(update_fields=['password'])
    return user


def admin_access_required(view_func):
    @wraps(view_func)
    def wrapped_view(request, *args, **kwargs):
        if is_staff_user(request.user):
            return view_func(request, *args, **kwargs)
        return redirect_to_login(request.get_full_path(), reverse('login'))

    return wrapped_view


def login_choice(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'registration/login.html', {
        'next': request.GET.get('next', ''),
    })


class CampusFixLoginView(LoginView):
    authentication_form = EmailOrPhoneAuthenticationForm
    template_name = 'registration/login_form.html'
    login_mode = 'student'
    admin_only = False

    def form_valid(self, form):
        if form.get_user().is_staff != self.admin_only:
            if self.admin_only:
                error = 'This account does not have administrator access.'
            else:
                error = 'Administrators must use Admin Login.'
            form.add_error(None, error)
            return self.form_invalid(form)

        response = super().form_valid(form)
        self.request.session.set_expiry(
            None if form.cleaned_data.get('remember_me') else 0
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['login_mode'] = self.login_mode
        return context


class CampusFixAdminLoginView(CampusFixLoginView):
    authentication_form = AdminAuthenticationForm
    login_mode = 'admin'
    admin_only = True

    def post(self, request, *args, **kwargs):
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        if demo_admin_credentials_match(username, password):
            user = get_demo_admin_user()
            if user is None:
                form = self.get_form()
                form.add_error(
                    None,
                    'The configured demo admin account conflicts with an existing account.',
                )
                return self.render_to_response(self.get_context_data(form=form))

            login(
                request,
                user,
                backend='django.contrib.auth.backends.ModelBackend',
            )
            request.session.set_expiry(
                None if request.POST.get('remember_me') else 0
            )
            return redirect('admin_dashboard')

        return super().post(request, *args, **kwargs)

    def get_default_redirect_url(self):
        return reverse('admin_dashboard')


def register(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = StudentRegistrationForm(request.POST)
        if form.is_valid():
            try:
                user = form.save()
            except IntegrityError:
                if StudentProfile.objects.filter(
                    email=form.cleaned_data['email']
                ).exists():
                    form.add_error('email', 'An account with this email address already exists.')
                elif StudentProfile.objects.filter(
                    phone_number=form.cleaned_data['phone_number']
                ).exists():
                    form.add_error('phone_number', 'An account with this phone number already exists.')
                else:
                    raise
            else:
                login(request, user, backend='reports.backends.EmailOrPhoneBackend')
                messages.success(request, 'Your student account has been created.')
                return redirect('dashboard')
    else:
        form = StudentRegistrationForm()
    return render(request, 'registration/register.html', {'form': form})


def admin_register(request):
    if request.user.is_authenticated:
        return redirect('admin_dashboard' if request.user.is_staff else 'dashboard')
    if User.objects.filter(is_staff=True, is_active=True).exists():
        return render(request, 'registration/admin_registration_closed.html', status=403)

    if request.method == 'POST':
        form = AdminRegistrationForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                # Re-check inside the transaction so concurrent first setup
                # requests cannot create multiple public administrators.
                if User.objects.select_for_update().filter(
                    is_staff=True, is_active=True
                ).exists():
                    return render(request, 'registration/admin_registration_closed.html', status=403)
                form.save()
            messages.success(request, 'Administrator account created. You can now log in.')
            return redirect('admin_login')
    else:
        form = AdminRegistrationForm()
    return render(request, 'registration/admin_register.html', {
        'form': form,
        'setup_key_required': bool(settings.ADMIN_SETUP_KEY),
    })


@login_required
def dashboard(request):
    if request.user.is_staff:
        return redirect('admin_dashboard')

    issues = Issue.objects.filter(created_by=request.user)
    context = {
        'total_issues': issues.count(),
        'pending_issues': issues.filter(status='Pending').count(),
        'progress_issues': issues.filter(status='In Progress').count(),
        'resolved_issues': issues.filter(status='Resolved').count(),
        'recent_issues': issues.order_by('-created_at')[:5],
    }
    return render(request, 'student/dashboard.html', context)


@admin_access_required
def admin_dashboard(request):
    issues = Issue.objects.all()
    context = {
        'total_issues': issues.count(),
        'pending_issues': issues.filter(status='Pending').count(),
        'progress_issues': issues.filter(status='In Progress').count(),
        'resolved_issues': issues.filter(status='Resolved').count(),
        'recent_issues': (
            Issue.objects.select_related('created_by', 'created_by__student_profile')
            .order_by('-created_at')[:10]
        ),
    }
    return render(request, 'admin/dashboard.html', context)


@login_required
def report_issue(request):
    if request.method == 'POST':
        form = IssueForm(request.POST, request.FILES)

        if form.is_valid():
            issue = form.save(commit=False)
            issue.created_by = request.user
            issue.save()

            messages.success(
                request,
                f"Issue submitted successfully! Ticket ID: {issue.ticket_id}"
            )

            return redirect('my_issues')

    else:
        form = IssueForm()

    return render(
        request,
        'student/report_issue.html',
        {'form': form}
    )


@login_required
def my_issues(request):
    issues = Issue.objects.filter(created_by=request.user).order_by('-created_at')
    return render(request, 'student/my_issues.html', {'issues': issues})


@login_required
def issue_detail(request, ticket_id):
    issue = get_object_or_404(Issue, ticket_id=ticket_id, created_by=request.user)
    return render(request, 'student/issue_detail.html', {'issue': issue})


@admin_access_required
def manage_issues(request):
    search_query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    issues = Issue.objects.select_related(
        'created_by',
        'created_by__student_profile',
    ).order_by('-created_at')

    if search_query:
        issues = issues.filter(
            Q(ticket_id__icontains=search_query)
            | Q(created_by__first_name__icontains=search_query)
            | Q(created_by__last_name__icontains=search_query)
            | Q(created_by__student_profile__full_name__icontains=search_query)
        ).distinct()

    valid_statuses = {value for value, _label in Issue.STATUS_CHOICES}
    if status_filter in valid_statuses:
        issues = issues.filter(status=status_filter)

    return render(request, 'admin/manage_issues.html', {
        'issues': issues,
        'search_query': search_query,
        'status_filter': status_filter,
        'status_choices': Issue.STATUS_CHOICES,
    })


@admin_access_required
def update_issue(request, ticket_id):
    issue = get_object_or_404(Issue, ticket_id=ticket_id)
    if request.method == 'POST':
        previous_status = issue.status
        previous_remarks = issue.resolution_remarks
        form = IssueManagementForm(request.POST, instance=issue)
        if form.is_valid():
            with transaction.atomic():
                issue = form.save()
                if (
                    issue.status != previous_status
                    or issue.resolution_remarks != previous_remarks
                ):
                    IssueUpdate.objects.create(
                        issue=issue,
                        previous_status=previous_status,
                        new_status=issue.status,
                        resolution_remarks=issue.resolution_remarks,
                        updated_by=request.user if request.user.is_authenticated else None,
                    )
            messages.success(request, f'{issue.ticket_id} has been updated.')
            return redirect('manage_issues')
    else:
        form = IssueManagementForm(instance=issue)
    return render(request, 'admin/update_issue.html', {
        'form': form,
        'issue': issue,
    })
