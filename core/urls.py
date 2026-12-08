from django.urls import path

from . import views

urlpatterns = [
    path('', views.landing, name='landing'),
    path('signup/', views.signup_view, name='signup'),
    path('verify/<uuid:token>/', views.verify_email_view, name='verify_email'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('projects/', views.projects_list, name='projects'),
    path('tasks/', views.all_tasks, name='all_tasks'),
    path('activity/', views.activity, name='activity'),
    path('reports/', views.reports, name='reports'),
    path('deadlines/', views.deadlines, name='deadlines'),
    path('profile/', views.profile, name='profile'),
    path('projects/<int:project_id>/members/', views.project_members, name='project_members'),
    path('projects/<int:project_id>/members/<int:user_id>/', views.member_detail, name='member_detail'),
    path('projects/<int:project_id>/board/', views.task_board, name='task_board'),
    path('projects/<int:project_id>/chat/', views.project_chat, name='project_chat'),
    path('projects/<int:project_id>/leave/', views.leave_project, name='leave_project'),
    path('projects/<int:project_id>/transfer-leadership/<int:user_id>/', views.transfer_project_leadership, name='transfer_project_leadership'),
    path('projects/<int:project_id>/complete/', views.complete_project, name='complete_project'),
    path('projects/<int:project_id>/board/<int:task_id>/', views.task_detail, name='task_detail'),
]
