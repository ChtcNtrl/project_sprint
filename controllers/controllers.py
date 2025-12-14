# -*- coding: utf-8 -*-
# from odoo import http


# class ProjectSprint(http.Controller):
#     @http.route('/project_sprint/project_sprint', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/project_sprint/project_sprint/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('project_sprint.listing', {
#             'root': '/project_sprint/project_sprint',
#             'objects': http.request.env['project_sprint.project_sprint'].search([]),
#         })

#     @http.route('/project_sprint/project_sprint/objects/<model("project_sprint.project_sprint"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('project_sprint.object', {
#             'object': obj
#         })

