from django.urls import path
from . import views

urlpatterns = [
    path('', views.login_choice, name='login_choice'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('staff/dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('register/', views.register, name='register'),
    path('admin-register/', views.admin_register, name='admin_register'),
    path('report/', views.report_issue, name='report_issue'),
    path('my-issues/', views.my_issues, name='my_issues'),
    path('my-issues/<str:ticket_id>/', views.issue_detail, name='issue_detail'),
    path('manage/', views.manage_issues, name='manage_issues'),
    path('manage/<str:ticket_id>/', views.update_issue, name='update_issue'),
]
