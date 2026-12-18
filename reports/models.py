
from uuid import uuid4

from django.db import models, transaction
from django.contrib.auth.models import User


class Issue(models.Model):

    CATEGORY_CHOICES = [
        ('Infrastructure', 'Infrastructure'),
        ('IT & Wi-Fi', 'IT & Wi-Fi'),
        ('Electrical', 'Electrical'),
        ('Water & Sanitation', 'Water & Sanitation'),
        ('Laboratory', 'Laboratory'),
        ('Other', 'Other'),
    ]

    PRIORITY_CHOICES = [
        ('Low', 'Low'),
        ('Medium', 'Medium'),
        ('High', 'High'),
    ]

    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('In Progress', 'In Progress'),
        ('Resolved', 'Resolved'),
    ]

    ticket_id = models.CharField(max_length=20, unique=True, blank=True)

    title = models.CharField(max_length=200)
    description = models.TextField()

    category = models.CharField(
        max_length=50,
        choices=CATEGORY_CHOICES
    )

    location = models.CharField(max_length=150)

    priority = models.CharField(
        max_length=10,
        choices=PRIORITY_CHOICES,
        default='Medium'
    )

    image = models.ImageField(
        upload_to='issues/',
        blank=True,
        null=True
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='Pending'
    )

    resolution_remarks = models.TextField(blank=True)

    created_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if self.ticket_id or not self._state.adding:
            return super().save(*args, **kwargs)

        with transaction.atomic(using=kwargs.get('using')):
            self.ticket_id = f'CF-TMP-{uuid4().hex[:12]}'
            super().save(*args, **kwargs)

            ticket_id = f'CF-{self.pk + 1000}'
            issues = type(self).objects.using(self._state.db)
            if issues.filter(ticket_id=ticket_id).exclude(pk=self.pk).exists():
                ticket_id = f'CF-{uuid4().hex[:16].upper()}'
                while issues.filter(ticket_id=ticket_id).exists():
                    ticket_id = f'CF-{uuid4().hex[:16].upper()}'

            issues.filter(pk=self.pk).update(ticket_id=ticket_id)
            self.ticket_id = ticket_id

    def __str__(self):
        return f"{self.ticket_id} - {self.title}"


class IssueUpdate(models.Model):
    issue = models.ForeignKey(Issue, on_delete=models.CASCADE, related_name='updates')
    previous_status = models.CharField(max_length=20, choices=Issue.STATUS_CHOICES)
    new_status = models.CharField(max_length=20, choices=Issue.STATUS_CHOICES)
    resolution_remarks = models.TextField(blank=True)
    updated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='issue_updates',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)

    def __str__(self):
        return f'{self.issue.ticket_id}: {self.previous_status} to {self.new_status}'


class StudentProfile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='student_profile',
    )
    full_name = models.CharField(max_length=150)
    department = models.CharField(max_length=120)
    college_name = models.CharField(max_length=200)
    email = models.EmailField(unique=True)
    phone_number = models.CharField(max_length=15, unique=True)

    def __str__(self):
        return f'{self.full_name} ({self.user.username})'
