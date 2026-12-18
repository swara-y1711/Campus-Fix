import re

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

from .models import StudentProfile
from .utils import normalize_phone_number


class EmailOrPhoneBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        identifier = username or kwargs.get('email') or kwargs.get('phone_number')
        if identifier is None or password is None:
            return None

        identifier = str(identifier).strip()
        user_model = get_user_model()

        if '@' in identifier:
            try:
                user = user_model._default_manager.get(email__iexact=identifier)
            except user_model.DoesNotExist:
                pass
            except user_model.MultipleObjectsReturned:
                return None
            else:
                return self._authenticate_user(user, password)

        if re.fullmatch(r'\+?[0-9().\-\s]+', identifier):
            phone_number = normalize_phone_number(identifier)
            if 7 <= len(phone_number) <= 15:
                try:
                    profile = StudentProfile.objects.select_related('user').get(
                        phone_number=phone_number
                    )
                except StudentProfile.DoesNotExist:
                    pass
                else:
                    return self._authenticate_user(profile.user, password)

        return super().authenticate(
            request,
            username=identifier,
            password=password,
            **kwargs,
        )

    def _authenticate_user(self, user, password):
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
