# noinspection PyStatementEffect
{
    'name': 'Project Sprint',
    'version': '1.0',
    'category': 'Project',
    'summary': 'Adds sprint layer on top of Kanban projects',
    'description': """
        This module introduces sprints as a lightweight planning and tracking layer
        on top of Odoo Projects (Kanban). Each task can be assigned to one active
        sprint at a time.
    """,
    'author': 'Your Name / Company',
    'website': 'https://example.com',
    'license': 'Other proprietary',
    'depends': ['project', 'mail'],
    'data': [
        'views/sprint_views.xml',
        'security/ir.model.access.csv',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}