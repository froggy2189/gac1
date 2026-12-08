from django.core.management.base import BaseCommand

from core.models import ActivityLog, Contribution, Project, ProjectMember, Task, User


class Command(BaseCommand):
    help = 'Wipe and reseed the database with demo data.'

    def handle(self, *args, **options):
        ActivityLog.objects.all().delete()
        Contribution.objects.all().delete()
        Task.objects.all().delete()
        ProjectMember.objects.all().delete()
        Project.objects.all().delete()
        User.objects.all().delete()

        users = {}
        for full_name, email in [
            ('Alex Mercer', 'alex.mercer@university.edu'),
            ('Sarah Chen', 'sarah.chen@university.edu'),
            ('David Kim', 'david.kim@university.edu'),
            ('Marcus Nunez', 'marcus.nunez@university.edu'),
            ('Your Rival', 'your.rival@university.edu'),
        ]:
            users[full_name] = User.objects.create_user(
                email=email, full_name=full_name, password='password123',
                is_active=True, email_verified=True,
            )

        alex, sarah, david, marcus, rival = (
            users['Alex Mercer'], users['Sarah Chen'], users['David Kim'],
            users['Marcus Nunez'], users['Your Rival']
        )

        projects = {}
        for name, description, status, owner in [
            ('CS301 App Dev', 'Mobile app development group project for CS301.', 'Active', alex),
            ('CS301 Software Engineering', 'Software engineering lifecycle project.', 'Active', alex),
            ('Database Systems Design', 'Relational database design and normalization project.', 'Active', sarah),
            ('UI/UX Capstone Study', 'User research and interface design capstone.', 'Active', david),
            ('Data Structures Lab', 'Algorithms and data structures lab exercises.', 'Completed', marcus),
        ]:
            p = Project(name=name, description=description, status=status, created_by=owner)
            p.save()
            projects[name] = p

        cs_app_dev = projects['CS301 App Dev']
        soft_eng = projects['CS301 Software Engineering']
        db_design = projects['Database Systems Design']
        ux_capstone = projects['UI/UX Capstone Study']
        dsa_lab = projects['Data Structures Lab']

        memberships = [
            (cs_app_dev, alex, 'Owner'), (cs_app_dev, sarah, 'Member'), (cs_app_dev, david, 'Member'),
            (soft_eng, alex, 'Owner'), (soft_eng, sarah, 'Member'),
            (db_design, sarah, 'Owner'), (db_design, alex, 'Member'), (db_design, marcus, 'Member'),
            (ux_capstone, david, 'Owner'), (ux_capstone, alex, 'Member'),
            (dsa_lab, marcus, 'Owner'), (dsa_lab, rival, 'Member'), (dsa_lab, alex, 'Member'),
        ]
        for project, user, role in memberships:
            ProjectMember.objects.create(project=project, user=user, role=role)

        tasks_data = [
            (cs_app_dev, 'Setup backend API schema', 'Define REST endpoints and DB schema.', alex, 'High', 'Completed', 100, '2026-10-05'),
            (cs_app_dev, 'Design UI mockups & high-fidelity', 'Figma mockups for all core screens.', sarah, 'Medium', 'In Progress', 65, '2026-12-05'),
            (cs_app_dev, 'Write API endpoint tests', 'Unit + integration tests for API.', alex, 'Medium', 'To Do', 0, '2026-12-10'),
            (cs_app_dev, 'Submit database docs', 'ER diagram and schema documentation.', david, 'Low', 'In Progress', 40, '2026-12-07'),
            (cs_app_dev, 'Review footer layout', 'Polish footer spacing and links.', sarah, 'Low', 'To Do', 10, '2026-12-03'),
            (soft_eng, 'Finalize requirements doc', 'SRS document for proposal.', alex, 'High', 'In Progress', 70, '2026-12-04'),
            (soft_eng, 'Draft system architecture diagram', 'High-level component diagram.', sarah, 'Medium', 'To Do', 20, '2026-12-09'),
            (db_design, 'Normalize schema to 3NF', 'Review and refactor table design.', sarah, 'High', 'In Progress', 60, '2026-12-06'),
            (db_design, 'Write stored procedures', 'CRUD procedures for core tables.', marcus, 'Medium', 'To Do', 0, '2026-12-12'),
            (ux_capstone, 'Conduct user interviews', 'Interview 5 target users.', david, 'High', 'Completed', 100, '2026-11-15'),
            (ux_capstone, 'Build interactive prototype', 'Clickable Figma prototype.', david, 'Medium', 'In Progress', 35, '2026-12-08'),
        ]
        tasks = []
        for project, title, description, assignee, priority, status, progress, due_date in tasks_data:
            t = Task.objects.create(
                project=project, title=title, description=description, assigned_to=assignee,
                priority=priority, status=status, progress=progress, due_date=due_date
            )
            tasks.append(t)

        Contribution.objects.create(task=tasks[0], user=alex, description='Implemented user and project schema, set up migrations.', hours_spent=4.5)
        Contribution.objects.create(task=tasks[1], user=sarah, description='Completed dashboard and projects list mockups.', hours_spent=3.0)
        Contribution.objects.create(task=tasks[3], user=david, description='Drafted ER diagram for review.', hours_spent=2.0)
        Contribution.objects.create(task=tasks[5], user=alex, description='Wrote functional requirements section.', hours_spent=2.5)
        Contribution.objects.create(task=tasks[7], user=sarah, description='Normalized users and tasks tables.', hours_spent=3.5)

        ActivityLog.objects.create(project=cs_app_dev, user=sarah, action='updated progress on', target='Design UI mockups & high-fidelity')
        ActivityLog.objects.create(project=cs_app_dev, user=alex, action='completed', target='Setup backend API schema')
        ActivityLog.objects.create(project=cs_app_dev, user=david, action='joined project', target='CS301 App Dev')
        ActivityLog.objects.create(project=db_design, user=marcus, action='added a comment on', target='Write stored procedures')
        ActivityLog.objects.create(project=soft_eng, user=alex, action='created task', target='Finalize requirements doc')

        self.stdout.write(self.style.SUCCESS('Seed complete.'))
        self.stdout.write('Demo accounts (all passwords: password123):')
        for full_name, email in [
            ('Alex Mercer', 'alex.mercer@university.edu'),
            ('Sarah Chen', 'sarah.chen@university.edu'),
            ('David Kim', 'david.kim@university.edu'),
            ('Marcus Nunez', 'marcus.nunez@university.edu'),
            ('Your Rival', 'your.rival@university.edu'),
        ]:
            self.stdout.write(f'  - {email} ({full_name})')
