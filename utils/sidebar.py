from utils.notifications import get_admin_notification_summary


def sidebar(request):
    menu = [
            {
                "title": "main",
                "permissions": ["is_staff"],
                "items": [
                    {
                        "label": "dashboard",
                        "url_name": "dashboard",
                        "icon": "ti ti-layout-grid",
                    },
                ],
            },
            {
                "title": "employer_management",
                "permissions": [
                    "view_employermodel",
                    "view_employeemodel",
                    "view_employeeworkflowmodel",
                    "view_groupmodel",
                ],
                "items": [
                    {
                        "label": "employers",
                        "url_name": "employer_list",
                        "icon": "ti ti-building-store",
                        "permission": "view_employermodel",
                    },
                    {
                        "label": "employees",
                        "url_name": "employee_list",
                        "icon": "ti ti-users",
                        "permission": "view_employeemodel",
                    },
                    {
                        "label": "pakan_list",
                        "url_name": "pakan_list",
                        "icon": "ti ti-shield-check",
                        "permission": "view_employeemodel",
                    },
                    {
                        "label": "red_passport_list",
                        "url_name": "red_passport_list",
                        "icon": "ti ti-id-badge-2",
                        "permission": "view_employeemodel",
                    },
                    {
                        "label": "mou_list",
                        "url_name": "mou_list",
                        "icon": "ti ti-file-import",
                        "permission": "view_employeemodel",
                    },
                    {
                        "label": "worker_requests",
                        "url_name": "employee_request_list",
                        "icon": "ti ti-message-report",
                        "permission": "view_employeemodel",
                    },
                    {
                        "label": "resignations",
                        "url_name": "resignation_list",
                        "icon": "ti ti-user-minus",
                        "permission": "view_employeemodel",
                    },
                    {
                        "label": "termination_employees",
                        "url_name": "termination_list",
                        "icon": "ti ti-user-x",
                        "permission": "view_employeemodel",
                    },
                    {
                        "label": "manage_groups_and_teams",
                        "url_name": "group_team_management",
                        "icon": "ti ti-hierarchy-2",
                        "permission": "view_employermodel",
                    },
                    
                    
                    
                    # {
                    #     "label": "preparation",
                    #     "url_name": "workflow_preparation",
                    #     "icon": "ti ti-hierarchy-2",
                    #     "permission": "view_employeeworkflowmodel",
                    # },
                    # {
                    #     "label": "processing",
                    #     "url_name": "workflow_notification",
                    #     "icon": "ti ti-chart-bar",
                    #     "permission": "view_employeeworkflowmodel",
                    # },
                    # {
                    #     "label": "employer_transfer",
                    #     "url_name": "workflow_transfer",
                    #     "icon": "ti ti-arrows-right-left",
                    #     "permission": "view_employeeworkflowmodel",
                    # },
                ],
            },
            {
                "title": "workflow",
                "permissions": ["view_workflowtypemodel"],
                "items": [
                    {
                        "label": "workflow",
                        "url_name": "workflow_job_list",
                        "icon": "ti ti-hierarchy-2",
                        "permission": "view_workflowtypemodel",
                    },
                ],
            },
            {
                "title": "user_management",
                "permissions": [
                    "view_usermodel",
                    "view_rolemodel",
                ],
                "items": [
                    {
                        "label": "users",
                        "url_name": "user_list",
                        "icon": "ti ti-shield-up",
                        "permission": "view_usermodel",
                    },
                    {
                        "label": "roles_and_permissions",
                        "url_name": "role_list",
                        "icon": "ti ti-jump-rope",
                        "permission": "view_rolemodel",
                    },
                    {
                        "label": "account_deletion_requests",
                        "url_name": "account_deletion_request_list",
                        "icon": "ti ti-user-x",
                        "permission": "view_usermodel",
                    },
                ],
            },
            {
                "title": "settings",
                "permissions": [
                    "view_sitemodel",
                    "view_languagemodel",
                    "view_textkeymodel",
                    "view_nationalitymodel",
                ],
                "items": [
                    {
                        "label": "company_settings",
                        "url_name": "site_settings",
                        "icon": "ti ti-building",
                        "permission": "view_sitemodel",
                    },
                    {
                        "label": "language_settings",
                        "url_name": "language_list",
                        "icon": "ti ti-language",
                        "permission": "view_languagemodel",
                    },
                    {
                        "label": "nationalities",
                        "url_name": "nationality_list",
                        "icon": "ti ti-flag",
                        "permission": "view_nationalitymodel",
                    },
                    {
                        "label": "translate_key_settings",
                        "url_name": "text_key_list",
                        "icon": "ti ti-message-language",
                        "permission": "view_textkeymodel",
                    },
                ],
            },
            {
                "title": "system",
                "permissions": [
                    "view_activitylogmodel",
                    "view_trashmodel",
                ],
                "items": [
                    {
                        "label": "activity_log",
                        "url_name": "activity_log_list",
                        "icon": "ti ti-history",
                        "permission": "view_activitylogmodel",
                    },
                    {
                        "label": "trash",
                        "url_name": "trash_list",
                        "icon": "ti ti-trash",
                        "permission": "view_trashmodel",
                    },
                ],
            },
        ]

    counts = get_admin_notification_summary(request)["counts"]
    for section in menu:
        for item in section["items"]:
            item["badge"] = counts.get(item["url_name"])

    return {"SIDEBAR_MENU": menu}