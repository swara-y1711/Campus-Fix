"""
URL configuration for campusfix project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.contrib.auth import urls as auth_urls
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from reports.views import (
    CampusFixAdminLoginView,
    CampusFixLoginView,
    login_choice,
)

auth_urlpatterns = [
    path('login/', login_choice, name='login'),
    path('login/student/', CampusFixLoginView.as_view(), name='student_login'),
    path('login/admin/', CampusFixAdminLoginView.as_view(), name='admin_login'),
    *[url_pattern for url_pattern in auth_urls.urlpatterns if url_pattern.name != 'login'],
]

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include(auth_urlpatterns)),
    path('', include('reports.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
