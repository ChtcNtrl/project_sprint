from datetime import datetime

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ProjectSprint(models.Model):
    """
    ProjectSprint model represents a sprint in a project.

    Features:
    - Tracks sprint name, start/end dates, team, goal, and state.
    - Enforces a simple state machine: planned → active → closed.
    - Immutable fields once sprint is active or closed.
    - Automatically updates task deadlines if enabled.
    - Logs key events in chatter (mail.thread).
    """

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

    # Fields that cannot be changed once sprint has started
    IMMUTABLE_FIELDS = {
        'name',
        'start_date',
        'end_date',
        'team_id',
        'sprint_goal',
        'automatically_set_deadlines',
    }

    # Sprint fields
    name = fields.Char(string='Sprint Name', tracking=True, required=True)
    start_date = fields.Date(string='Start Date', tracking=True, required=True)
    end_date = fields.Date(string='End Date', tracking=True, required=True)
    state = fields.Selection(
        STATE_CHOICES,
        string='State',
        default=State.PLANNED,
        tracking=True,  # Tracks changes in chatter
    )
    team_id = fields.Many2one('project.project', string='Team/Project', tracking=True)
    sprint_goal = fields.Text(string='Sprint Goal', tracking=True)

    automatically_set_deadlines = fields.Boolean(
        string='Automatically Set Deadlines',
        default=True,
        help='When enabled, task deadlines will be automatically set to sprint end date'
    )

    task_ids = fields.One2many('project.task', 'sprint_id', string='Tasks', tracking=True)

    # Computed booleans for state display and readonly logic
    is_planned = fields.Boolean(compute='_compute_state_booleans')
    is_active = fields.Boolean(compute='_compute_state_booleans')
    is_closed = fields.Boolean(compute='_compute_state_booleans')
    is_immutable = fields.Boolean(compute='_compute_state_booleans')

    @api.depends('state')
    def _compute_state_booleans(self):
        """
        Compute helper booleans for views and logic:
        - is_planned, is_active, is_closed: for statusbar / decorations
        - is_immutable: for readonly fields after sprint start
        """
        for sprint in self:
            sprint.is_planned = sprint.state == self.State.PLANNED
            sprint.is_active = sprint.state == self.State.ACTIVE
            sprint.is_closed = sprint.state == self.State.CLOSED

            sprint.is_immutable = sprint.state != self.State.PLANNED

    # -------------------------
    # Date validation
    # -------------------------
    @api.onchange('start_date', 'end_date')
    def _onchange_dates(self):
        """
        Warn user in the form if start_date is after end_date.
        """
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
        """
        Ensure start_date is not after end_date on create or write.
        Raises ValidationError if violated.
        """
        for sprint in self:
            if sprint.start_date and sprint.end_date and sprint.start_date > sprint.end_date:
                raise ValidationError(_("Start date cannot be after end date."))

    # -------------------------
    # State handling
    # -------------------------
    @api.onchange('state')
    def onchange_state(self):
        """
        Warn users if they try to manually change the state
        in the form view to an invalid transition.
        Allowed transitions:
        - planned → active
        - active → closed
        """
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
        """
        Central handler for all state transitions.
        Posts messages in chatter based on the transition.
        """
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

    # -------------------------
    # Immutability enforcement
    # -------------------------
    def write(self, vals):
        """
        Enforces field immutability once sprint is active/closed.
        Handles state transitions and posts messages in chatter.

        Notes:
        - Only fields in IMMUTABLE_FIELDS are locked.
        - 'state' can always be changed via workflow.
        - Admins can bypass via context: {'allow_sprint_edit': True}
        """
        if self.env.context.get('allow_sprint_edit'):
            return super().write(vals)

        for sprint in self:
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

    # -------------------------
    # Action buttons
    # -------------------------
    def action_start_sprint(self):
        """Button to start the sprint from planned → active."""
        self.ensure_one()
        if self.is_planned:
            self.write({'state': self.State.ACTIVE})

    def action_close_sprint(self):
        """Button to close the sprint from active → closed."""
        self.ensure_one()
        if self.is_active:
            self.write({'state': self.State.CLOSED})

    def action_edit_sprint(self):
        """Opens the sprint form in edit mode."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'project.sprint',
            'res_id': self.id,
            'target': 'current',
            'flags': {'mode': 'edit'},
        }

    # -------------------------
    # Constraints
    # -------------------------
    @api.constrains('state', 'team_id')
    def _check_single_active_sprint(self):
        """
        Only one active sprint per team is allowed.
        Raises ValidationError otherwise.
        """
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
    """
    Extension of project.task to link tasks to sprints and automatically
    update deadlines when assigned to a sprint.
    """
    _inherit = 'project.task'

    sprint_id = fields.Many2one('project.sprint', string='Sprint')

    def write(self, vals):
        """
        If a task is assigned to a sprint with auto deadlines,
        set task date_deadline to sprint end date.
        """
        if 'sprint_id' in vals:
            new_sprint_id = vals['sprint_id']
            new_sprint = self.env['project.sprint'].browse(new_sprint_id) if new_sprint_id else False

            if new_sprint and new_sprint.automatically_set_deadlines:
                deadline = datetime.combine(new_sprint.end_date, datetime.max.time())
                vals['date_deadline'] = deadline

        return super().write(vals)
