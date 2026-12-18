from pathlib import Path
import re
from uuid import uuid4

from django.conf import settings
from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils.text import slugify

from .models import Issue, StudentProfile
from .utils import normalize_phone_number


MAX_IMAGE_SIZE = 10 * 1024 * 1024
IMAGE_FORMATS = {
    '.jpg': 'JPEG',
    '.jpeg': 'JPEG',
    '.png': 'PNG',
}
UNSUPPORTED_IMAGE_MESSAGE = 'Unsupported file format. Please upload a JPG, JPEG or PNG image.'
OVERSIZED_IMAGE_MESSAGE = 'File size exceeds 10 MB. Please choose a smaller image.'


class IssueForm(forms.ModelForm):
    class Meta:
        model = Issue
        fields = ('title', 'description', 'category', 'location', 'priority', 'image')
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 5}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
            'priority': forms.Select(attrs={'class': 'form-select'}),
            'image': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'accept': '.jpg,.jpeg,.png,image/jpeg,image/png',
            }),
        }

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if not image:
            return image

        extension = Path(image.name).suffix.lower()
        expected_format = IMAGE_FORMATS.get(extension)
        actual_format = getattr(getattr(image, 'image', None), 'format', None)
        if expected_format is None or actual_format != expected_format:
            raise forms.ValidationError(UNSUPPORTED_IMAGE_MESSAGE)

        if image.size > MAX_IMAGE_SIZE:
            raise forms.ValidationError(OVERSIZED_IMAGE_MESSAGE)

        return image


class IssueManagementForm(forms.ModelForm):
    class Meta:
        model = Issue
        fields = ('status', 'resolution_remarks')
        widgets = {
            'status': forms.Select(attrs={'class': 'form-select'}),
            'resolution_remarks': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
        }


class StudentRegistrationForm(UserCreationForm):
    username = forms.CharField(required=False, widget=forms.HiddenInput)
    full_name = forms.CharField(
        max_length=150,
        label='Full Name',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'autocomplete': 'name',
            'placeholder': 'Your full name',
        }),
    )
    department = forms.ChoiceField(
        label='Department',
        choices=(
            ('', 'Select your department'),
            ('Computer Engineering', 'Computer Engineering'),
            ('Information Technology', 'Information Technology'),
            ('Artificial Intelligence and Machine Learning', 'AIML'),
            ('Data Science', 'Data Science'),
            ('Electronics and Telecommunications', 'Electronics and Telecommunications'),
            ('Mechanical Engineering', 'Mechanical Engineering'),
            ('Civil Engineering', 'Civil Engineering'),
            ('Other', 'Other'),
        ),
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    other_department = forms.CharField(
        max_length=120,
        required=False,
        label='Other Department',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your department',
        }),
    )
    college_name = forms.CharField(
        max_length=200,
        label='College Name',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'autocomplete': 'organization',
            'placeholder': 'Your college or institution',
        }),
    )
    email = forms.EmailField(
        required=True,
        label='Email Address',
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'autocomplete': 'email',
            'placeholder': 'you@example.com',
        }),
    )
    phone_number = forms.CharField(
        max_length=24,
        label='Phone Number',
        widget=forms.TelInput(attrs={
            'class': 'form-control',
            'autocomplete': 'tel',
            'placeholder': '+91 98765 43210',
        }),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'email', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields((
            'username',
            'full_name',
            'department',
            'other_department',
            'college_name',
            'email',
            'phone_number',
            'password1',
            'password2',
        ))
        self.fields['password1'].widget.attrs.update({
            'class': 'form-control',
            'autocomplete': 'new-password',
            'placeholder': 'Create a password',
        })
        self.fields['password2'].widget.attrs.update({
            'class': 'form-control',
            'autocomplete': 'new-password',
            'placeholder': 'Confirm your password',
        })
        self.fields['password1'].label = 'Password'
        self.fields['password2'].label = 'Confirm Password'

    def clean_username(self):
        full_name = self.data.get(self.add_prefix('full_name'), '').strip()
        base_username = slugify(full_name)[:140] or 'student'
        username = f'{base_username}-{uuid4().hex[:8]}'

        while User.objects.filter(username__iexact=username).exists():
            username = f'{base_username[:140]}-{uuid4().hex[:8]}'

        return username

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if (
            User.objects.filter(email__iexact=email).exists()
            or StudentProfile.objects.filter(email__iexact=email).exists()
        ):
            raise forms.ValidationError('An account with this email address already exists.')
        return email

    def clean_phone_number(self):
        phone_number = self.cleaned_data['phone_number'].strip()
        if not re.fullmatch(r'\+?[0-9().\-\s]+', phone_number):
            raise forms.ValidationError('Enter a valid phone number.')

        normalized_phone = normalize_phone_number(phone_number)
        if not 7 <= len(normalized_phone) <= 15:
            raise forms.ValidationError('Enter a phone number containing 7 to 15 digits.')
        if StudentProfile.objects.filter(phone_number=normalized_phone).exists():
            raise forms.ValidationError('An account with this phone number already exists.')
        return normalized_phone

    def clean(self):
        self.instance.first_name = self.data.get(
            self.add_prefix('full_name'),
            '',
        ).strip()
        self.instance.email = self.cleaned_data.get('email', '')
        self.instance.username = self.cleaned_data.get('username', '')
        cleaned_data = super().clean()
        if cleaned_data.get('department') == 'Other':
            other_department = cleaned_data.get('other_department', '').strip()
            if other_department:
                cleaned_data['department'] = other_department
            else:
                self.add_error('other_department', 'Enter your department.')
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        full_name = self.cleaned_data['full_name'].strip()
        email = self.cleaned_data['email']
        user.email = email
        user.first_name = full_name

        if commit:
            with transaction.atomic():
                user.save()
                StudentProfile.objects.create(
                    user=user,
                    full_name=full_name,
                    department=self.cleaned_data['department'],
                    college_name=self.cleaned_data['college_name'].strip(),
                    email=email,
                    phone_number=self.cleaned_data['phone_number'],
                )
        return user


class EmailOrPhoneAuthenticationForm(AuthenticationForm):
    username = forms.CharField(
        label='Email Address or Phone Number',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'autofocus': True,
            'autocomplete': 'username',
            'placeholder': 'you@example.com or phone number',
        }),
    )
    password = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'autocomplete': 'current-password',
            'placeholder': 'Enter your password',
        }),
    )
    remember_me = forms.BooleanField(
        required=False,
        initial=True,
        label='Remember me',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': 'The email/phone number or password is incorrect.',
    }


class AdminAuthenticationForm(EmailOrPhoneAuthenticationForm):
    username = forms.CharField(
        label='Email Address or Username',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'autofocus': True,
            'autocomplete': 'username',
            'placeholder': 'Admin email or username',
        }),
    )

    error_messages = {
        **EmailOrPhoneAuthenticationForm.error_messages,
        'invalid_login': 'The email/username or password is incorrect.',
    }


class AdminRegistrationForm(forms.Form):
    full_name = forms.CharField(
        max_length=150,
        label='Full Name',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'autocomplete': 'name',
            'placeholder': 'Administrator full name',
        }),
    )
    email = forms.EmailField(
        label='Email Address',
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'autocomplete': 'email',
            'placeholder': 'admin@example.com',
        }),
    )
    password = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'autocomplete': 'new-password',
            'placeholder': 'Create a password',
        }),
    )
    confirm_password = forms.CharField(
        label='Confirm Password',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'autocomplete': 'new-password',
            'placeholder': 'Confirm your password',
        }),
    )
    setup_key = forms.CharField(
        label='Administrator Setup Key',
        required=False,
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'autocomplete': 'off',
            'placeholder': 'Enter the setup key',
        }),
        help_text='Required when CAMPUSFIX_ADMIN_SETUP_KEY is configured.',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not settings.ADMIN_SETUP_KEY:
            self.fields.pop('setup_key')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email address already exists.')
        return email

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('password'):
            try:
                validate_password(cleaned_data['password'])
            except forms.ValidationError as error:
                self.add_error('password', error)
        if cleaned_data.get('password') != cleaned_data.get('confirm_password'):
            self.add_error('confirm_password', 'The passwords do not match.')
        if settings.ADMIN_SETUP_KEY and cleaned_data.get('setup_key') != settings.ADMIN_SETUP_KEY:
            self.add_error('setup_key', 'The administrator setup key is invalid.')
        return cleaned_data

    def save(self):
        full_name = self.cleaned_data['full_name'].strip()
        email = self.cleaned_data['email']
        base_username = slugify(email.split('@', 1)[0])[:140] or 'admin'
        username = base_username
        suffix = 1
        while User.objects.filter(username__iexact=username).exists():
            username = f'{base_username[:135]}-{suffix}'
            suffix += 1

        user = User(
            username=username,
            email=email,
            first_name=full_name,
            is_staff=True,
            is_superuser=False,
            is_active=True,
        )
        user.set_password(self.cleaned_data['password'])
        user.save()
        return user
