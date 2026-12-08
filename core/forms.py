from decimal import Decimal

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.hashers import check_password
from django.core.validators import RegexValidator
from django.utils import timezone

from .models import User, Project, Task, Contribution


class SignupForm(forms.Form):
    first_name = forms.CharField(
        max_length=60, label='First Name',
        widget=forms.TextInput(attrs={'placeholder': 'Alex', 'autocomplete': 'given-name'})
    )
    middle_name = forms.CharField(
        max_length=60, label='Middle Name', required=False,
        widget=forms.TextInput(attrs={'placeholder': 'Optional', 'autocomplete': 'additional-name'})
    )
    last_name = forms.CharField(
        max_length=60, label='Last Name',
        widget=forms.TextInput(attrs={'placeholder': 'Mercer', 'autocomplete': 'family-name'})
    )
    email = forms.EmailField(
        label='School Email Address',
        widget=forms.EmailInput(attrs={'placeholder': 'alex.mercer@university.edu', 'autocomplete': 'email'})
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': 'At least 12 characters', 'autocomplete': 'new-password'}),
        min_length=12, label='Password',
        validators=[RegexValidator(
            regex=r'^(?=.*[A-Za-z])(?=.*\d).+$',
            message='Use at least one letter and one number.'
        )],
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': '••••••••', 'autocomplete': 'new-password'}),
        label='Confirm Password'
    )

    def clean_email(self):
        email = self.cleaned_data['email'].lower().strip()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError('An account with that email already exists.')
        return email

    def clean_first_name(self):
        return self.cleaned_data['first_name'].strip()

    def clean_middle_name(self):
        return self.cleaned_data['middle_name'].strip()

    def clean_last_name(self):
        return self.cleaned_data['last_name'].strip()

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get('password')
        confirm = cleaned.get('confirm_password')
        if password and confirm and password != confirm:
            raise forms.ValidationError('Passwords do not match.')
        return cleaned

    def save(self):
        return User.objects.create_user(
            email=self.cleaned_data['email'],
            full_name=' '.join(part for part in (
                self.cleaned_data['first_name'],
                self.cleaned_data.get('middle_name', ''),
                self.cleaned_data['last_name'],
            ) if part),
            password=self.cleaned_data['password'],
            is_active=False,
        )


class LoginForm(forms.Form):
    email = forms.EmailField(
        label='School Email Address',
        widget=forms.EmailInput(attrs={'placeholder': 'alex.mercer@university.edu', 'autocomplete': 'email'})
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': '••••••••', 'autocomplete': 'current-password'})
    )

    def clean(self):
        cleaned = super().clean()
        email = cleaned.get('email', '').lower().strip()
        password = cleaned.get('password')
        if email and password:
            existing = User.objects.filter(email=email).first()
            if existing and not existing.is_active and check_password(password, existing.password):
                raise forms.ValidationError(
                    'Please verify your email before logging in. Check your inbox for the verification link.'
                )
            user = authenticate(username=email, password=password)
            if user is None:
                raise forms.ValidationError('Invalid email or password.')
            cleaned['user'] = user
        return cleaned


class CreateProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ['name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. CS402 Thesis Writing'}),
            'description': forms.TextInput(attrs={'placeholder': 'Short description (optional)'}),
        }


class JoinProjectForm(forms.Form):
    join_code = forms.CharField(
        max_length=20, label='Join Code',
        widget=forms.TextInput(attrs={'placeholder': 'e.g. CS301-X7K2', 'style': 'text-transform:uppercase;'})
    )

    def clean_join_code(self):
        code = self.cleaned_data['join_code'].strip().upper()
        if not Project.objects.filter(join_code=code).exists():
            raise forms.ValidationError('No project found with that join code.')
        return code


class CreateTaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ['title', 'description', 'assigned_to', 'priority', 'due_date']
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. Write unit tests for auth module'}),
            'description': forms.Textarea(attrs={'placeholder': 'Details about this task (optional)', 'rows': 3}),
            'due_date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        if project is not None:
            self.fields['assigned_to'].queryset = User.objects.filter(projects=project)
        self.fields['assigned_to'].required = False
        self.fields['assigned_to'].empty_label = 'Unassigned'
        self.fields['due_date'].widget.attrs['min'] = timezone.localdate().isoformat()

    def clean_due_date(self):
        due_date = self.cleaned_data.get('due_date')
        if due_date and due_date < timezone.localdate():
            raise forms.ValidationError('Due date cannot be in the past.')
        return due_date


class DecimalRangeInput(forms.NumberInput):
    input_type = 'range'


class UpdateProgressForm(forms.Form):
    status = forms.ChoiceField(choices=Task.STATUS_CHOICES)
    progress = forms.IntegerField(min_value=0, max_value=100)
    note = forms.CharField(
        required=False,
        max_length=500,
        widget=forms.Textarea(attrs={
            'rows': 2,
            'placeholder': 'What changed? (optional; saved in progress history)',
        }),
    )


class RecordContributionForm(forms.ModelForm):
    hours_spent = forms.DecimalField(
        min_value=Decimal('0.25'),
        max_value=Decimal('12'),
        max_digits=5,
        decimal_places=2,
        initial=Decimal('1'),
        widget=DecimalRangeInput(attrs={
            'min': '0.25',
            'max': '12',
            'step': '0.25',
        }),
    )

    class Meta:
        model = Contribution
        fields = ['description', 'hours_spent']
        widgets = {
            'description': forms.Textarea(attrs={'placeholder': 'What did you work on?', 'rows': 3}),
        }

    def clean_hours_spent(self):
        hours = self.cleaned_data.get('hours_spent')
        if hours is None or hours <= 0:
            raise forms.ValidationError('Choose a value greater than 0 hours.')
        if hours % Decimal('0.25'):
            raise forms.ValidationError('Choose hours in 15-minute increments.')
        return hours
