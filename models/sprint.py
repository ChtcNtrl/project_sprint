from datetime import datetime

from odoo import models, fields, api
from odoo.exceptions import ValidationError

from odoo.addons.test_import_export.tests.test_load import message


class ProjectSprint(models.Model):
    _name = 'project.sprint'
    _description = 'Project Sprint'

    name = fields.Char(string='Sprint Name', required=True)
    start_date = fields.Date(string='Start Date', required=True)
    end_date = fields.Date(string='End Date', required=True)
    state = fields.Selection([
        ('planned', 'Planned'),
        ('active', 'Active'),
        ('closed', 'Closed')
    ], string='State', default='planned')
    team_id = fields.Many2one('project.project', string='Team/Project')
    sprint_goal = fields.Text(string='Sprint Goal')

    automatically_set_deadlines = fields.Boolean(
        string='Automatically Set Deadlines',
        default=True,
        help='When enabled, task deadlines will be automatically set to sprint end date'
    )

    @api.constrains('state', 'team_id')
    def _check_single_active_sprint(self):
        # noinspection PyTypeChecker
        for sprint in self:
            if sprint.state == 'active' and sprint.team_id:
                active_sprints = self.search([
                    ('team_id', '=', sprint.team_id.id),
                    ('state', '=', 'active'),
                    ('id', '!=', sprint.id)
                ])
                if active_sprints:
                    raise ValidationError("Only one active sprint allowed per team.")


class ProjectTask(models.Model):
    _inherit = 'project.task'

    sprint_id = fields.Many2one('project.sprint', string='Sprint')

    def action_set_deadline_date_from_sprint(self):
        if self.sprint_id:
            # noinspection PyAttributeOutsideInit
            self.date_deadline = datetime.combine(self.sprint_id.end_date, datetime.max.time())
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Deadline Updated',
                    'message': f'Task deadline set to sprint end date: {self.sprint_id.end_date}',
                    'sticky': False,
                    'type': 'success',
                }
            }
        return None

    @api.onchange('sprint_id', 'date_deadline')
    def _check_sprint_dates(self):
        if self.sprint_id:
            if self.sprint_id.automatically_set_deadlines:
                self.action_set_deadline_date_from_sprint()
            else:
                # Just warning, no actions if automatically_set_deadlines == False
                return {
                    'warning': {
                        'title': "Sprint Date Warning",
                        'message': f"Task deadline ({self.date_deadline.date()}) is outside sprint dates "
                                   f"({self.sprint_id.start_date} - {self.sprint_id.end_date})."
                    }
                }
        return None
