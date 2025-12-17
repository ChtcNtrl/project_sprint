from datetime import datetime

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ProjectSprint(models.Model):
    _name = 'project.sprint'
    _description = 'Project Sprint'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    class State:
        PLANNED = 'planned'
        ACTIVE = 'active'
        CLOSED = 'closed'

    STATE_CHOICES = [
        (State.PLANNED, _('Planned')),
        (State.ACTIVE, _('Active')),
        (State.CLOSED, _('Closed')),
    ]

    IMMUTABLE_FIELDS = {
        'name',
        'start_date',
        'end_date',
        'team_id',
        'sprint_goal',
        'automatically_set_deadlines',
    }

    name = fields.Char(string='Sprint Name', required=True)
    start_date = fields.Date(string='Start Date', required=True)
    end_date = fields.Date(string='End Date', required=True)
    state = fields.Selection(
        STATE_CHOICES,
        string='State',
        default=State.PLANNED,
        tracking=True,
    )
    team_id = fields.Many2one('project.project', string='Team/Project')
    sprint_goal = fields.Text(string='Sprint Goal')

    automatically_set_deadlines = fields.Boolean(
        string='Automatically Set Deadlines',
        default=True,
        help='When enabled, task deadlines will be automatically set to sprint end date'
    )

    task_ids = fields.One2many('project.task', 'sprint_id', string='Tasks')

    is_planned = fields.Boolean(compute='_compute_state_booleans')
    is_active = fields.Boolean(compute='_compute_state_booleans')
    is_closed = fields.Boolean(compute='_compute_state_booleans')

    is_immutable = fields.Boolean(compute='_compute_state_booleans')

    @api.depends('state')
    def _compute_state_booleans(self):
        # noinspection PyTypeChecker
        for sprint in self:
            sprint.is_planned = sprint.state == self.State.PLANNED
            sprint.is_active = sprint.state == self.State.ACTIVE
            sprint.is_closed = sprint.state == self.State.CLOSED

            sprint.is_immutable = sprint.state != self.State.PLANNED

    @api.onchange('start_date', 'end_date')
    def _onchange_dates(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            return {
                'warning': {
                    'title': _("Dates mismatch"),
                    'message': _("Start date cannot be after end date."),
                }
            }
        return None

    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for sprint in self:
            if sprint.start_date and sprint.end_date and sprint.start_date > sprint.end_date:
                raise ValidationError(_("Start date cannot be after end date."))

    @api.onchange('state')
    def onchange_state(self):
        if not self._origin.id:
            return

        old_state = self._origin.state
        new_state = self.state

        allowed_transitions = {
            self.State.PLANNED: [self.State.ACTIVE],
            self.State.ACTIVE: [self.State.CLOSED],
            self.State.CLOSED: [],
        }

        if new_state not in allowed_transitions.get(old_state, []):
            self.state = old_state
            return {
                'warning': {
                    'title': _("Invalid State Transition"),
                    'message': _(
                        "Please use the 'Start Sprint' and 'Close Sprint' buttons "
                        "to change the sprint state."
                    ),
                }
            }

        return None

    def handle_state_change(self, old_state, new_state):
        self.ensure_one()

        if old_state == self.State.PLANNED and new_state == self.State.ACTIVE:
            self.message_post(body=_("Sprint started"))

        elif old_state == self.State.ACTIVE and new_state == self.State.CLOSED:
            unfinished = self.task_ids.filtered(lambda t: not t.stage_id.fold)
            if unfinished:
                self.message_post(
                    body=_("Sprint closed with %s unfinished task(s).", len(unfinished)),
                    subtype_xmlid="mail.mt_note",
                )
            else:
                self.message_post(
                    body=_("Sprint closed successfully. All tasks completed!")
                )

    def write(self, vals):
        # Allow explicit bypass (admin tools, migrations, etc.)
        if self.env.context.get('allow_sprint_edit'):
            return super().write(vals)

        for sprint in self:
            # Enforce immutability once sprint is active or closed
            if sprint.state != self.State.PLANNED:
                forbidden = self.IMMUTABLE_FIELDS & set(vals.keys())
                if forbidden:
                    raise ValidationError(
                        _(
                            "Sprint is already active or closed. "
                            "The following fields can no longer be modified:\n%s"
                        ) % ", ".join(sorted(forbidden))
                    )

        if 'state' in vals:
            for sprint in self:
                old_state = sprint.state
                new_state = vals['state']

                if old_state != new_state:
                    super(ProjectSprint, sprint).write(vals)
                    sprint.handle_state_change(old_state, new_state)
                else:
                    super(ProjectSprint, sprint).write(vals)
            return True

        return super().write(vals)

    def action_start_sprint(self):
        self.ensure_one()
        if self.is_planned:
            self.write({'state': self.State.ACTIVE})

    def action_close_sprint(self):
        self.ensure_one()
        if self.is_active:
            self.write({'state': self.State.CLOSED})

    def action_edit_sprint(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'project.sprint',
            'res_id': self.id,
            'target': 'current',
            'flags': {'mode': 'edit'},
        }

    @api.constrains('state', 'team_id')
    def _check_single_active_sprint(self):
        for sprint in self:
            if sprint.state == self.State.ACTIVE and sprint.team_id:
                active_sprints = self.search([
                    ('team_id', '=', sprint.team_id.id),
                    ('state', '=', self.State.ACTIVE),
                    ('id', '!=', sprint.id),
                ])
                if active_sprints:
                    raise ValidationError(_("Only one active sprint allowed per team."))


class ProjectTask(models.Model):
    _inherit = 'project.task'

    sprint_id = fields.Many2one('project.sprint', string='Sprint', tracking=True)

    def write(self, vals):
        if 'sprint_id' in vals:
            new_sprint_id = vals['sprint_id']
            new_sprint = self.env['project.sprint'].browse(new_sprint_id) if new_sprint_id else False

            if new_sprint and new_sprint.automatically_set_deadlines:
                deadline = datetime.combine(new_sprint.end_date, datetime.max.time())
                vals['date_deadline'] = deadline

        result = super().write(vals)

        return result
