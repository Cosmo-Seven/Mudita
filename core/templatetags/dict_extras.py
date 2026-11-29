# core/templatetags/dict_extras.py
from django import template
register = template.Library()

@register.filter
def get_item(dictionary, key):
    return dictionary.get(key)

@register.filter
def has_workflow(workflows, code):
    """Check whether an employee's workflow list contains a given workflow code."""
    return any(wf.get("code") == code for wf in (workflows or []))

@register.filter
def stage_done(stage_logs, stage_id):
    return any(log.stage_id == stage_id for log in stage_logs)

@register.filter
def progress_label(workflow):
    """EmployeeWorkflowModel -> 'pending' | 'in_progress' | 'completed' | 'cancelled',
    used as both the badge CSS class suffix and the translation key."""
    return workflow.progress_label