from django.contrib import admin
from .models import Issue, IssueUpdate


@admin.register(Issue)
class IssueAdmin(admin.ModelAdmin):
    list_display = ('ticket_id', 'title', 'category', 'status', 'created_by', 'created_at')
    list_filter = ('status', 'category', 'priority')
    search_fields = ('ticket_id', 'title', 'description', 'created_by__username')
    readonly_fields = ('ticket_id', 'created_at', 'updated_at')


@admin.register(IssueUpdate)
class IssueUpdateAdmin(admin.ModelAdmin):
    list_display = ('issue', 'previous_status', 'new_status', 'updated_by', 'created_at')
    list_filter = ('previous_status', 'new_status')
    readonly_fields = ('issue', 'previous_status', 'new_status', 'resolution_remarks',
                       'updated_by', 'created_at')
