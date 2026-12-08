import math
import logging
import smtplib
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Avg, Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    CreateProjectForm, CreateTaskForm, JoinProjectForm, LoginForm,
    RecordContributionForm, SignupForm, UpdateProgressForm,
)
from .models import (
    ActivityLog, ChatMessage, Contribution, EmailVerificationToken, Project,
    ProjectMember, Task, TaskProgressSnapshot,
)

logger = logging.getLogger(__name__)


def _send_verification_email(request, user):
    if not settings.EMAIL_IS_CONFIGURED:
        raise RuntimeError('Gmail SMTP is not configured.')
    token = EmailVerificationToken.objects.create(user=user)
    verify_url = request.build_absolute_uri(reverse('verify_email', args=[str(token.token)]))
    sent_count = send_mail(
        subject='Verify your G.A.C. account',
        message=(
            f'Hi {user.full_name},\n\n'
            f'Click the link below to verify your email and activate your G.A.C. account:\n\n'
            f'{verify_url}\n\n'
            f'This link expires in {EmailVerificationToken.EXPIRY_HOURS} hours.\n\n'
            f'If you did not sign up for G.A.C., you can ignore this email.'
        ),
        from_email=None,
        recipient_list=[user.email],
    )
    if sent_count != 1:
        raise RuntimeError('Gmail did not accept the verification email.')


def _annotate_task_risk(tasks, today=None):
    today = today or timezone.localdate()
    for task in tasks:
        task.risk_label = ''
        task.risk_reason = ''
        if task.status == 'Completed' or not task.due_date:
            continue
        days_left = (task.due_date - today).days
        created_day = timezone.localtime(task.created_at).date()
        planned_days = max((task.due_date - created_day).days, 1)
        elapsed_days = max((today - created_day).days, 0)
        expected_progress = min(100, round(elapsed_days / planned_days * 100))
        behind_schedule = expected_progress - task.progress >= 30
        reasons = []
        if days_left < 0:
            overdue_days = -days_left
            reasons.append(f'Overdue by {overdue_days} day{"s" if overdue_days != 1 else ""}.')
        if days_left <= 2 and task.progress < 50:
            if days_left < 0:
                reasons.append(f'Progress is only {task.progress}%.')
            elif days_left == 0:
                reasons.append(f'Due today with {task.progress}% complete.')
            else:
                reasons.append(f'Due in {days_left} day{"s" if days_left != 1 else ""} with {task.progress}% complete.')
        if days_left <= 7 and behind_schedule:
            reasons.append(f'Progress is {task.progress}%; about {expected_progress}% was expected by now.')
        if reasons:
            task.risk_label = 'At Risk'
            task.risk_reason = ' '.join(reasons)
    return tasks


def landing(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'core/landing.html')


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    if request.method == 'POST':
        form = SignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            try:
                _send_verification_email(request, user)
            except (smtplib.SMTPException, OSError, TimeoutError, RuntimeError, ValueError):
                logger.exception('Could not send the signup verification email.')
                user.delete()
                form.add_error(None, 'We could not send the verification email. Confirm the Gmail app password is configured, then try again.')
                return render(request, 'core/signup.html', {'form': form})
            return render(request, 'core/check_email.html', {'email': user.email})
    else:
        form = SignupForm()
    return render(request, 'core/signup.html', {'form': form})


def verify_email_view(request, token):
    verification = EmailVerificationToken.objects.filter(token=token).select_related('user').first()

    if verification is None:
        return render(request, 'core/verify_result.html', {
            'success': False,
            'message': 'This verification link is invalid. It may have already been used.',
        })

    if verification.is_expired:
        return render(request, 'core/verify_result.html', {
            'success': False,
            'message': 'This verification link has expired. Please sign up again to get a new one.',
        })

    user = verification.user
    user.is_active = True
    user.email_verified = True
    user.save(update_fields=['is_active', 'email_verified'])
    verification.delete()

    login(request, user)
    return render(request, 'core/verify_result.html', {'success': True})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            login(request, form.cleaned_data['user'])
            return redirect('dashboard')
    else:
        form = LoginForm()
    return render(request, 'core/login.html', {'form': form})


@require_POST
def logout_view(request):
    logout(request)
    return redirect('login')


@login_required
def dashboard(request):
    user = request.user
    today = timezone.localdate()
    week_out = today + timedelta(days=7)

    active_projects = Project.objects.filter(members=user, status='Active').count()

    tasks_due = Task.objects.filter(
        assigned_to=user,
        project__members=user,
        due_date__isnull=False,
        due_date__lte=week_out,
        due_date__gte=today,
    ).exclude(status='Completed').count()

    all_tasks = Task.objects.filter(project__members=user)
    total = all_tasks.count()
    completed = all_tasks.filter(status='Completed').count()
    completion_rate = round((completed / total) * 100) if total else 0

    team_members = ProjectMember.objects.filter(
        project__in=Project.objects.filter(members=user)
    ).values('user').distinct().count()

    primary_project = Project.objects.filter(members=user, status='Active').order_by('created_at').first()
    project_progress = None
    progress_circumference = None
    progress_offset = None
    if primary_project:
        proj_tasks = primary_project.tasks.all()
        status_counts = {'todo': 0, 'in_progress': 0, 'completed': 0}
        status_key_map = {'To Do': 'todo', 'In Progress': 'in_progress', 'Completed': 'completed'}
        for t in proj_tasks:
            key = status_key_map.get(t.status)
            if key:
                status_counts[key] += 1
        project_progress = {
            'id': primary_project.id,
            'name': primary_project.name,
            'avg_progress': primary_project.avg_progress,
            'status_counts': status_counts,
        }
        circumference = 2 * math.pi * 30
        progress_circumference = round(circumference, 2)
        progress_offset = round(circumference - (primary_project.avg_progress / 100) * circumference, 2)

    hour = timezone.localtime().hour
    if hour < 12:
        greeting = 'Good morning'
    elif hour < 18:
        greeting = 'Good afternoon'
    else:
        greeting = 'Good evening'

    my_tasks = Task.objects.filter(assigned_to=user).exclude(status='Completed').select_related('project').order_by('due_date')[:5]

    upcoming_deadlines = _annotate_task_risk(Task.objects.filter(
        project__members=user, due_date__isnull=False
    ).exclude(status='Completed').order_by('due_date')[:5])

    recent_activity = ActivityLog.objects.filter(project__members=user).select_related('user')[:5]

    context = {
        'stats': {
            'active_projects': active_projects,
            'tasks_due': tasks_due,
            'completion_rate': completion_rate,
            'team_members': team_members,
        },
        'project_progress': project_progress,
        'progress_circumference': progress_circumference,
        'progress_offset': progress_offset,
        'my_tasks': my_tasks,
        'upcoming_deadlines': upcoming_deadlines,
        'recent_activity': recent_activity,
        'greeting': greeting,
        'first_name': user.full_name.split()[0] if user.full_name else user.email,
    }
    return render(request, 'core/dashboard.html', context)


@login_required
def projects_list(request):
    projects = Project.objects.filter(members=request.user).prefetch_related('tasks', 'projectmember_set__user').order_by('-created_at')

    create_form = CreateProjectForm()
    join_form = JoinProjectForm()

    if request.method == 'POST':
        if 'create_submit' in request.POST:
            create_form = CreateProjectForm(request.POST)
            if create_form.is_valid():
                project = create_form.save(commit=False)
                project.created_by = request.user
                project.save()
                ProjectMember.objects.create(project=project, user=request.user, role='Owner')
                return redirect('projects')
        elif 'join_submit' in request.POST:
            join_form = JoinProjectForm(request.POST)
            if join_form.is_valid():
                code = join_form.cleaned_data['join_code']
                project = Project.objects.get(join_code=code)
                if ProjectMember.objects.filter(project=project, user=request.user).exists():
                    join_form.add_error('join_code', 'You are already a member of this project.')
                else:
                    ProjectMember.objects.create(project=project, user=request.user, role='Member')
                    return redirect('projects')

    project_data = []
    for p in projects:
        members = [m.user for m in p.projectmember_set.all()[:4]]
        project_data.append({
            'project': p,
            'avg_progress': p.avg_progress,
            'members': members,
            'member_count': p.projectmember_set.count(),
        })

    context = {
        'project_data': project_data,
        'create_form': create_form,
        'join_form': join_form,
    }
    return render(request, 'core/projects.html', context)


def _get_member_project_or_404(user, project_id):
    project = get_object_or_404(Project, id=project_id)
    if not ProjectMember.objects.filter(project=project, user=user).exists():
        raise Http404('Not a member of this project.')
    return project


@login_required
@require_POST
def leave_project(request, project_id):
    project = _get_member_project_or_404(request.user, project_id)
    membership = get_object_or_404(ProjectMember, project=project, user=request.user)
    if membership.role == 'Owner':
        messages.error(request, 'Transfer project leadership to another member before leaving.')
        return redirect('task_board', project_id=project.id)
    membership.delete()
    return redirect('projects')


@login_required
@require_POST
def transfer_project_leadership(request, project_id, user_id):
    project = _get_member_project_or_404(request.user, project_id)
    current_membership = get_object_or_404(ProjectMember, project=project, user=request.user)
    if current_membership.role != 'Owner':
        raise PermissionDenied('Only the current project leader can transfer leadership.')

    with transaction.atomic():
        memberships = ProjectMember.objects.select_for_update().filter(project=project)
        current_membership = get_object_or_404(memberships, user=request.user)
        new_leader = get_object_or_404(memberships, user_id=user_id, role='Member')
        current_membership.role = 'Member'
        current_membership.save(update_fields=['role'])
        new_leader.role = 'Owner'
        new_leader.save(update_fields=['role'])
        ActivityLog.objects.create(
            project=project,
            user=request.user,
            action='transferred project leadership to',
            target=new_leader.user.full_name,
        )

    messages.success(request, f'Project leadership transferred to {new_leader.user.full_name}.')
    return redirect('project_members', project_id=project.id)


@login_required
@require_POST
def complete_project(request, project_id):
    project = _get_member_project_or_404(request.user, project_id)
    membership = get_object_or_404(ProjectMember, project=project, user=request.user)
    if membership.role != 'Owner':
        raise PermissionDenied('Only the project leader can mark the project complete.')
    project.status = 'Completed'
    project.save(update_fields=['status'])
    return redirect('task_board', project_id=project.id)


@login_required
def project_chat(request, project_id):
    project = _get_member_project_or_404(request.user, project_id)
    current_membership = get_object_or_404(ProjectMember, project=project, user=request.user)
    error = ''

    if request.method == 'POST':
        message_text = request.POST.get('message', '').strip()
        if message_text and len(message_text) <= 2000:
            ChatMessage.objects.create(project=project, user=request.user, message=message_text)
            return redirect('project_chat', project_id=project.id)
        error = 'Enter a message of up to 2,000 characters.'

    members = ProjectMember.objects.filter(project=project).select_related('user').order_by('-role', 'user__full_name')
    member_roles = dict(ProjectMember.objects.filter(project=project).values_list('user_id', 'role'))
    messages = list(project.chat_messages.select_related('user').all())
    for chat_message in messages:
        chat_message.author_role = member_roles.get(chat_message.user_id, 'Member')
    return render(request, 'core/project_chat.html', {
        'project': project,
        'messages': messages,
        'members': members,
        'current_membership': current_membership,
        'error': error,
    })


@login_required
def task_board(request, project_id):
    project = _get_member_project_or_404(request.user, project_id)
    current_membership = get_object_or_404(ProjectMember, project=project, user=request.user)

    create_form = CreateTaskForm(project=project)
    if request.method == 'POST' and 'create_task_submit' in request.POST:
        create_form = CreateTaskForm(request.POST, project=project)
        if create_form.is_valid():
            task = create_form.save(commit=False)
            task.project = project
            task.save()
            TaskProgressSnapshot.objects.create(
                task=task,
                changed_by=request.user,
                status=task.status,
                progress=task.progress,
                note='Task created.',
            )
            ActivityLog.objects.create(
                project=project, user=request.user,
                action='created task', target=task.title,
            )
            return redirect('task_board', project_id=project.id)

    tasks = project.tasks.select_related('assigned_to').all()
    tasks = _annotate_task_risk(tasks)
    columns = {
        'todo': [t for t in tasks if t.status == 'To Do'],
        'in_progress': [t for t in tasks if t.status == 'In Progress'],
        'completed': [t for t in tasks if t.status == 'Completed'],
    }

    context = {
        'project': project,
        'current_membership': current_membership,
        'columns': columns,
        'create_form': create_form,
    }
    return render(request, 'core/task_board.html', context)


@login_required
def task_detail(request, project_id, task_id):
    project = _get_member_project_or_404(request.user, project_id)
    task = get_object_or_404(Task, id=task_id, project=project)
    _annotate_task_risk([task])

    progress_form = UpdateProgressForm(initial={'status': task.status, 'progress': task.progress})
    contribution_form = RecordContributionForm()

    if request.method == 'POST':
        if 'update_progress_submit' in request.POST or 'quick_status' in request.POST:
            progress_data = request.POST.copy()
            if 'quick_status' in request.POST:
                progress_data['status'] = request.POST['quick_status']
                if request.POST['quick_status'] == 'Completed':
                    progress_data['progress'] = 100
            progress_form = UpdateProgressForm(progress_data)
            if progress_form.is_valid():
                old_status = task.status
                old_progress = task.progress
                task.status = progress_form.cleaned_data['status']
                task.progress = progress_form.cleaned_data['progress']
                if task.status == 'To Do' and task.progress > 0:
                    task.status = 'In Progress'
                if task.status == 'Completed':
                    task.progress = 100
                task.save()
                note = progress_form.cleaned_data.get('note', '').strip()
                if old_status != task.status or old_progress != task.progress or note:
                    TaskProgressSnapshot.objects.create(
                        task=task,
                        changed_by=request.user,
                        status=task.status,
                        progress=task.progress,
                        note=note,
                    )
                if old_status != task.status:
                    ActivityLog.objects.create(
                        project=project, user=request.user,
                        action=f'moved to {task.status} —', target=task.title,
                    )
                else:
                    ActivityLog.objects.create(
                        project=project, user=request.user,
                        action='updated progress on', target=task.title,
                    )
                return redirect('task_detail', project_id=project.id, task_id=task.id)
        elif 'record_contribution_submit' in request.POST:
            contribution_form = RecordContributionForm(request.POST)
            if contribution_form.is_valid():
                contribution = contribution_form.save(commit=False)
                contribution.task = task
                contribution.user = request.user
                contribution.save()
                ActivityLog.objects.create(
                    project=project, user=request.user,
                    action='logged a contribution on', target=task.title,
                )
                return redirect('task_detail', project_id=project.id, task_id=task.id)

    contributions = task.contributions.select_related('user').all()
    progress_history = task.progress_history.select_related('changed_by').all()[:12]

    context = {
        'project': project,
        'task': task,
        'progress_form': progress_form,
        'contribution_form': contribution_form,
        'contributions': contributions,
        'progress_history': progress_history,
    }
    return render(request, 'core/task_detail.html', context)


@login_required
def all_tasks(request):
    tasks = _annotate_task_risk(list(Task.objects.filter(project__members=request.user).select_related('project', 'assigned_to')))
    context = {
        'tasks': tasks,
        'columns': {
            'todo': [task for task in tasks if task.status == 'To Do'],
            'in_progress': [task for task in tasks if task.status == 'In Progress'],
            'completed': [task for task in tasks if task.status == 'Completed'],
        },
    }
    return render(request, 'core/all_tasks.html', context)


@login_required
def activity(request):
    entries = ActivityLog.objects.filter(project__members=request.user).select_related('user', 'project')[:100]
    return render(request, 'core/activity.html', {'entries': entries})


@login_required
def reports(request):
    projects = Project.objects.filter(members=request.user).order_by('name')
    selected_project = projects.filter(id=request.GET.get('project')).first() if request.GET.get('project') else projects.first()
    tasks = selected_project.tasks.select_related('assigned_to').all() if selected_project else Task.objects.none()
    task_list = list(tasks)
    total = len(task_list)
    completed = sum(task.status == 'Completed' for task in task_list)
    in_progress = sum(task.status == 'In Progress' for task in task_list)
    todo = sum(task.status == 'To Do' for task in task_list)
    members = []
    if selected_project:
        for membership in ProjectMember.objects.filter(project=selected_project).select_related('user'):
            assigned = [task for task in task_list if task.assigned_to_id == membership.user_id]
            done = sum(task.status == 'Completed' for task in assigned)
            contribution_qs = Contribution.objects.filter(task__project=selected_project, user=membership.user)
            members.append({
                'user': membership.user,
                'role': membership.role,
                'assigned': len(assigned),
                'completed': done,
                'rate': round(done * 100 / len(assigned)) if assigned else 0,
                'contributions': contribution_qs.count(),
                'hours': sum(float(c.hours_spent or 0) for c in contribution_qs),
            })
    context = {
        'projects': projects,
        'selected_project': selected_project,
        'task_total': total,
        'completed_count': completed,
        'in_progress_count': in_progress,
        'todo_count': todo,
        'completion_rate': round(completed * 100 / total) if total else 0,
        'avg_progress': round(sum(task.progress for task in task_list) / total) if total else 0,
        'members': members,
    }
    return render(request, 'core/reports.html', context)


@login_required
def deadlines(request):
    today = timezone.localdate()
    tasks = Task.objects.filter(
        project__members=request.user,
        due_date__isnull=False,
    ).exclude(status='Completed').select_related('project', 'assigned_to').order_by('due_date')
    activity_feed = ActivityLog.objects.filter(project__members=request.user).select_related('user', 'project')[:20]
    return render(request, 'core/deadlines.html', {
        'tasks': tasks,
        'activity_feed': activity_feed,
        'today': today,
    })


@login_required
def profile(request):
    delete_error = ''
    if request.method == 'POST' and 'delete_account_submit' in request.POST:
        if request.POST.get('confirmation', '') == 'OKAY':
            user = request.user
            logout(request)
            user.delete()
            return redirect('landing')
        delete_error = 'Type OKAY exactly to confirm account deletion.'

    tasks = Task.objects.filter(assigned_to=request.user, project__members=request.user)
    context = {
        'assigned_count': tasks.count(),
        'completed_count': tasks.filter(status='Completed').count(),
        'contribution_count': Contribution.objects.filter(user=request.user).count(),
        'hours_logged': sum(float(hours or 0) for hours in Contribution.objects.filter(user=request.user).values_list('hours_spent', flat=True)),
        'delete_error': delete_error,
    }
    return render(request, 'core/profile.html', context)


@login_required
def project_members(request, project_id):
    project = _get_member_project_or_404(request.user, project_id)
    current_membership = get_object_or_404(ProjectMember, project=project, user=request.user)
    task_list = list(project.tasks.select_related('assigned_to').all())
    memberships = ProjectMember.objects.filter(project=project).select_related('user').order_by('-role', 'user__full_name')
    members = []
    for membership in memberships:
        assigned = [task for task in task_list if task.assigned_to_id == membership.user_id]
        done = sum(task.status == 'Completed' for task in assigned)
        members.append({
            'membership': membership,
            'assigned': len(assigned),
            'completed': done,
            'rate': round(done * 100 / len(assigned)) if assigned else 0,
            'last_activity': ActivityLog.objects.filter(project=project, user=membership.user).first(),
        })
    return render(request, 'core/members.html', {
        'project': project,
        'members': members,
        'current_membership': current_membership,
    })


@login_required
def member_detail(request, project_id, user_id):
    project = _get_member_project_or_404(request.user, project_id)
    membership = get_object_or_404(ProjectMember.objects.select_related('user'), project=project, user_id=user_id)
    tasks = Task.objects.filter(project=project, assigned_to=membership.user)
    contributions = Contribution.objects.filter(task__project=project, user=membership.user).select_related('task')
    context = {
        'project': project,
        'member': membership.user,
        'membership': membership,
        'tasks': tasks,
        'contributions': contributions,
        'assigned_count': tasks.count(),
        'completed_count': tasks.filter(status='Completed').count(),
        'contribution_count': contributions.count(),
        'completion_rate': round(tasks.filter(status='Completed').count() * 100 / tasks.count()) if tasks.exists() else 0,
    }
    return render(request, 'core/member_detail.html', context)
