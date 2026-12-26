from django.contrib import admin
from django.urls import include, path, re_path
from django.conf.urls.static import static
from django.conf import settings
from views.dashboard import (
    auth_views,
    user_views,
    role_views,
    language_views,
    nationality_views,
    text_key_views,
    employer_views,
    employee_views,
    attachment_views,
    bulk_views,
    workflow_views,
    workflow_job_views,
    group_views,
    trash_views,
    activity_views,
    privacy_views,
)
from views.dashboard import page_views as dashboard_page_views
from views import worker_views
from views import public_views

handler500 = dashboard_page_views.internal_server_error
urlpatterns = (
    [
        path(settings.ADMIN_LOGIN_URL, admin.site.urls),
        # ================================================================================================
        # PUBLIC HOME AND DASHBOARD URL
        # ================================================================================================
        path("", public_views.landing_page, name="home"),
        path("privacy/", public_views.privacy_policy, name="privacy_policy"),
        path("account-deletion/", public_views.account_deletion, name="account_deletion"),
        path("i8yawv3t/", dashboard_page_views.dashboard, name="dashboard"),
        path(
            "dashboard/notifications/counts/",
            dashboard_page_views.admin_notification_counts,
            name="admin_notification_counts",
        ),
        path(
            "dashboard/account-deletion/requests/",
            privacy_views.account_deletion_request_list,
            name="account_deletion_request_list",
        ),
        path(
            "dashboard/account-deletion/requests/export/excel/",
            privacy_views.account_deletion_export_excel,
            name="account_deletion_export_excel",
        ),
        path("worker/", worker_views.worker_portal, name="worker_portal"),
        path("worker/profile/", worker_views.worker_profile, name="worker_profile"),
        path(
            "worker/requests/submit/",
            worker_views.submit_employee_request,
            name="submit_employee_request",
        ),
        path(
            "worker/push/subscribe/",
            worker_views.subscribe_push,
            name="subscribe_push",
        ),
        path(
            "dashboard/employee-requests/",
            worker_views.employee_request_list,
            name="employee_request_list",
        ),
        path(
            "dashboard/employee-requests/export/excel/",
            worker_views.employee_request_export_excel,
            name="employee_request_export_excel",
        ),
        path("dashboard/bulk/delete/<str:model_name>/", bulk_views.bulk_delete, name="bulk_delete"),
        path("dashboard/bulk/export/<str:model_name>/<str:file_format>/", bulk_views.bulk_export, name="bulk_export"),
        # ========================
        # Trash / Activity Log
        # ========================
        path("dashboard/trash/", trash_views.trash_list, name="trash_list"),
        path(
            "dashboard/trash/export/excel/",
            trash_views.trash_export_excel,
            name="trash_export_excel",
        ),
        path(
            "dashboard/trash/restore/<int:content_type_id>/<str:object_id>/",
            trash_views.trash_restore,
            name="trash_restore",
        ),
        path(
            "dashboard/trash/delete/<int:content_type_id>/<str:object_id>/",
            trash_views.trash_delete,
            name="trash_delete",
        ),
        path(
            "dashboard/activity-log/",
            activity_views.activity_log_list,
            name="activity_log_list",
        ),
        path(
            "dashboard/activity-log/export/excel/",
            activity_views.activity_log_export_excel,
            name="activity_log_export_excel",
        ),
        
        path(
            "under-maintenance/",
            dashboard_page_views.under_maintenance,
            name="under_maintenance",
        ),
        path(
            settings.DASHBOARD_LOGIN_URL,
            auth_views.dashboard_login,
            name="dashboard_login",
        ),
        path(
            settings.DASHBOARD_LOGOUT_URL,
            auth_views.dashboard_logout,
            name="dashboard_logout",
        ),
        path("dashboard/profile/", auth_views.profile, name="dashboard_profile"),
        path(
            "dashboard/site-settings/",
            dashboard_page_views.site_settings,
            name="site_settings",
        ),
        # ========================
        # UserModel
        # ========================
        path("dashboard/user/list/", user_views.user_list, name="user_list"),
        path("dashboard/user/create/", user_views.user_create, name="user_create"),
        path(
            "dashboard/user/update/<uuid:pk>/",
            user_views.user_update,
            name="user_update",
        ),
        path(
            "dashboard/user/delete/<uuid:pk>/",
            user_views.user_delete,
            name="user_delete",
        ),
        path(
            "dashboard/user/export/excel/",
            user_views.user_export_excel,
            name="user_export_excel",
        ),
        path(
            "dashboard/user/export/pdf/",
            user_views.user_export_pdf,
            name="user_export_pdf",
        ),
        # ========================
        # RoleModel
        # ========================
        path("dashboard/role/list/", role_views.role_list, name="role_list"),
        path("dashboard/role/create/", role_views.role_create, name="role_create"),
        path(
            "dashboard/role/update/<uuid:pk>/",
            role_views.role_update,
            name="role_update",
        ),
        path(
            "dashboard/role/delete/<uuid:pk>/",
            role_views.role_delete,
            name="role_delete",
        ),
        path(
            "dashboard/role/export/excel/",
            role_views.role_export_excel,
            name="role_export_excel",
        ),
        path(
            "dashboard/role/export/pdf/",
            role_views.role_export_pdf,
            name="role_export_pdf",
        ),
        # ========================
        # LanguageModel
        # ========================
        path(
            "dashboard/language/list/",
            language_views.language_list,
            name="language_list",
        ),
        path("set-language/", language_views.set_language, name="set_language"),
        path(
            "dashboard/language/create/",
            language_views.language_create,
            name="language_create",
        ),
        path(
            "dashboard/language/update/<uuid:pk>/",
            language_views.language_update,
            name="language_update",
        ),
        path(
            "dashboard/language/delete/<uuid:pk>/",
            language_views.language_delete,
            name="language_delete",
        ),
        path(
            "dashboard/language/export/excel/",
            language_views.language_export_excel,
            name="language_export_excel",
        ),
        # ========================
        # NationalityModel
        # ========================
        path(
            "dashboard/nationality/list/",
            nationality_views.nationality_list,
            name="nationality_list",
        ),
        path(
            "dashboard/nationality/create/",
            nationality_views.nationality_create,
            name="nationality_create",
        ),
        path(
            "dashboard/nationality/update/<uuid:pk>/",
            nationality_views.nationality_update,
            name="nationality_update",
        ),
        path(
            "dashboard/nationality/delete/<uuid:pk>/",
            nationality_views.nationality_delete,
            name="nationality_delete",
        ),
        path(
            "dashboard/nationality/export/excel/",
            nationality_views.nationality_export_excel,
            name="nationality_export_excel",
        ),
        # ========================
        # TextKeyModel
        # ========================
        path(
            "dashboard/text-key/list/",
            text_key_views.text_key_list,
            name="text_key_list",
        ),
        path(
            "dashboard/text-key/create/",
            text_key_views.text_key_create,
            name="text_key_create",
        ),
        path(
            "dashboard/text-key/update/<uuid:pk>/",
            text_key_views.text_key_update,
            name="text_key_update",
        ),
        path(
            "dashboard/text-key/delete/<uuid:pk>/",
            text_key_views.text_key_delete,
            name="text_key_delete",
        ),
        path(
            "dashboard/text-key/export/excel/",
            text_key_views.text_key_export_excel,
            name="text_key_export_excel",
        ),
        path(
            "dashboard/translations/save/",
            text_key_views.save_translation,
            name="save_translation",
        ),
        # ========================
        # EmployerModel
        # ========================
        path(
            "dashboard/employer/list/",
            employer_views.employer_list,
            name="employer_list",
        ),
        path(
            "dashboard/employer/select/",
            employer_views.employer_selection,
            name="employer_selection",
        ),
        path(
            "dashboard/group-team-management/",
            dashboard_page_views.group_team_management,
            name="group_team_management",
        ),
        path(
            "dashboard/independent-groups/",
            group_views.independent_group_list,
            name="independent_group_list",
        ),
        path(
            "dashboard/independent-groups/export/excel/",
            group_views.independent_group_export_excel,
            name="independent_group_export_excel",
        ),
        path(
            "dashboard/employer/<uuid:employer_id>/groups/",
            group_views.employer_group_list,
            name="employer_group_list",
        ),
        path(
            "dashboard/employer/<uuid:employer_id>/groups/export/excel/",
            group_views.employer_group_export_excel,
            name="employer_group_export_excel",
        ),
        path(
            "dashboard/employer/<uuid:employer_id>/groups/create/",
            group_views.employer_group_create,
            name="employer_group_create",
        ),
        path(
            "dashboard/independent-groups/create/",
            group_views.group_create,
            name="group_create",
        ),
        path(
            "dashboard/independent-groups/<uuid:pk>/update/",
            group_views.group_update,
            name="group_update",
        ),
        path(
            "dashboard/independent-groups/<uuid:pk>/delete/",
            group_views.group_delete,
            name="group_delete",
        ),
        path(
            "dashboard/independent-groups/<uuid:group_id>/teams/create/",
            group_views.team_create,
            name="team_create",
        ),
        path(
            "dashboard/independent-teams/<uuid:pk>/update/",
            group_views.team_update,
            name="team_update",
        ),
        path(
            "dashboard/independent-teams/<uuid:pk>/delete/",
            group_views.team_delete,
            name="team_delete",
        ),
        path(
            "dashboard/independent-teams/<uuid:pk>/employees/add/",
            group_views.team_add_employee,
            name="team_add_employee",
        ),
        path(
            "dashboard/independent-teams/<uuid:pk>/employees/<uuid:employee_id>/remove/",
            group_views.team_remove_employee,
            name="team_remove_employee",
        ),
        path(
            "dashboard/employer/create/",
            employer_views.employer_create,
            name="employer_create",
        ),
        path(
            "dashboard/employer/update/<uuid:pk>/",
            employer_views.employer_update,
            name="employer_update",
        ),
        path(
            "dashboard/employer/detail/<uuid:pk>/",
            employer_views.employer_detail,
            name="employer_detail",
        ),
        path(
            "dashboard/employer/delete/<uuid:pk>/",
            employer_views.employer_delete,
            name="employer_delete",
        ),
        path(
            "dashboard/employer/export/excel/",
            employer_views.employer_export_excel,
            name="employer_export_excel",
        ),
        path(
            "dashboard/employer/export/pdf/",
            employer_views.employer_export_pdf,
            name="employer_export_pdf",
        ),
        path(
            "dashboard/employer/search/",
            employer_views.employer_search,
            name="employer_search",
        ),
        path("dashboard/business-type/quick-add/", employer_views.business_type_quick_add, name="business_type_quick_add"),
        path("dashboard/employer/quick-add/", employer_views.employer_quick_add, name="employer_quick_add"),
        # ========================
        # EmployeeModel
        # ========================
        path(
            "dashboard/employee/list/",
            employee_views.employee_list,
            name="employee_list",
        ),
        path(
            "dashboard/employee/resignations/",
            employee_views.resignation_list,
            name="resignation_list",
        ),
        path(
            "dashboard/employee/resignations/export/excel/",
            employee_views.resignation_export_excel,
            name="resignation_export_excel",
        ),
        path(
            "dashboard/employee/terminations/",
            employee_views.termination_list,
            name="termination_list",
        ),
        path(
            "dashboard/employee/terminations/export/excel/",
            employee_views.termination_export_excel,
            name="termination_export_excel",
        ),
        path(
            "dashboard/pakan/list/",
            employee_views.pakan_list,
            name="pakan_list",
        ),
        path(
            "dashboard/pakan/export/excel/",
            employee_views.pakan_export_excel,
            name="pakan_export_excel",
        ),
        path(
            "dashboard/pakan/history/<uuid:pk>/",
            employee_views.pakan_history,
            name="pakan_history",
        ),
        path(
            "dashboard/red-passport/list/",
            employee_views.red_passport_list,
            name="red_passport_list",
        ),
        path(
            "dashboard/red-passport/export/excel/",
            employee_views.red_passport_export_excel,
            name="red_passport_export_excel",
        ),
        path(
            "dashboard/red-passport/history/<uuid:pk>/",
            employee_views.red_passport_history,
            name="red_passport_history",
        ),
        path(
            "dashboard/mou/list/",
            employee_views.mou_list,
            name="mou_list",
        ),
        path(
            "dashboard/mou/export/excel/",
            employee_views.mou_export_excel,
            name="mou_export_excel",
        ),
        path(
            "dashboard/mou/bulk-enroll/",
            employee_views.mou_bulk_enroll,
            name="mou_bulk_enroll",
        ),
        path(
            "dashboard/employee/create/",
            employee_views.employee_create,
            name="employee_create",
        ),
        path(
            "dashboard/employee/update/<uuid:pk>/",
            employee_views.employee_update,
            name="employee_update",
        ),
        path(
            "dashboard/employee/detail/<uuid:pk>/",
            employee_views.employee_detail,
            name="employee_detail",
        ),
        path(
            "dashboard/employee/delete/<uuid:pk>/",
            employee_views.employee_delete,
            name="employee_delete",
        ),
        path(
            "dashboard/employee/export/excel/",
            employee_views.employee_export_excel,
            name="employee_export_excel",
        ),
        path(
            "dashboard/employee/export/pdf/",
            employee_views.employee_export_pdf,
            name="employee_export_pdf",
        ),
        path(
            "dashboard/employee/import/",
            employee_views.employee_import,
            name="employee_import",
        ),
        path(
            "dashboard/employee/import/credentials/",
            employee_views.employee_import_credentials,
            name="employee_import_credentials",
        ),
        path(
            "dashboard/employee/history/<uuid:pk>/",
            employee_views.employee_employment_history,
            name="employee_employment_history",
        ),  # sidebar ရဲ့ "Employment history"
        path("dashboard/employee/preview/<uuid:pk>/", employee_views.employee_preview, name="employee_preview"),
        # ========================
        # Attachments (Address / Document)
        # ========================
        path(
            "dashboard/address/add/<str:model_name>/<uuid:object_id>/",
            attachment_views.address_add,
            name="address_add",
        ),
        path(
            "dashboard/address/update/<uuid:pk>/",
            attachment_views.address_update,
            name="address_update",
        ),
        path(
            "dashboard/address/delete/<uuid:pk>/",
            attachment_views.address_delete,
            name="address_delete",
        ),
        path(
            "dashboard/document/upload/<str:model_name>/<uuid:object_id>/",
            attachment_views.document_upload,
            name="document_upload",
        ),
        path(
            "dashboard/document/delete/<uuid:pk>/",
            attachment_views.document_delete,
            name="document_delete",
        ),
        path(
            "dashboard/document-type/list/",
            attachment_views.document_type_list,
            name="document_type_list",
        ),
        path(
            "dashboard/document-type/create/",
            attachment_views.document_type_create,
            name="document_type_create",
        ),


         path(
            "dashboard/document-type/create/",
            attachment_views.document_type_create,
            name="document_type_create",
        ),

        path("dashboard/workflow/jobs/", workflow_job_views.workflow_job_list, name="workflow_job_list"),
        path("dashboard/workflow/jobs/create/", workflow_job_views.workflow_job_create, name="workflow_job_create"),
        path("dashboard/workflow/jobs/<uuid:pk>/update/", workflow_job_views.workflow_job_update, name="workflow_job_update"),
        path("dashboard/workflow/jobs/<uuid:pk>/delete/", workflow_job_views.workflow_job_delete, name="workflow_job_delete"),
        path("dashboard/workflow/jobs/export/excel/", workflow_job_views.workflow_job_export_excel, name="workflow_job_export_excel"),
        path(
            "dashboard/workflow/appointments/create/",
            workflow_views.workflow_appointment_modal,
            name="workflow_appointment_create",
        ),
        path(
            "dashboard/workflow/appointments/create/submit/",
            workflow_views.workflow_appointment_save,
            name="workflow_appointment_save",
        ),
        path(
            "dashboard/workflow/appointments/day/",
            workflow_views.workflow_appointments_day,
            name="workflow_appointments_day",
        ),
        path(
            "dashboard/workflow/notification/",
            workflow_views.workflow_dashboard,
            {"workflow_type_code": "employer_entry_change"},
            name="workflow_notification",
        ),
        path(
            "dashboard/workflow/preparation/",
            workflow_views.workflow_dashboard,
            {"workflow_type_code": "pre_production_preparation"},
            name="workflow_preparation",
        ),
        path(
            "dashboard/workflow/transfer/",
            workflow_views.workflow_dashboard,
            {"workflow_type_code": "employer_transfer_package"},
            name="workflow_transfer",
        ),

        path(
            "dashboard/workflow/<str:workflow_type_code>/",
            workflow_views.workflow_dashboard,
            name="workflow_dashboard",
        ),

        path(
            "dashboard/workflow/<str:workflow_type_code>/employer/<str:employer_id>/employees/",
            workflow_views.workflow_employer_employees,
            name="workflow_employer_employees",
        ),
        path(
            "dashboard/workflow/<str:workflow_type_code>/records/delete/",
            workflow_views.workflow_records_delete,
            name="workflow_records_delete",
        ),

        # literal "employee/add/.../" paths must come before the
        # "employee/<uuid:employee_id>/..." patterns below (see note above).
        path(
            "dashboard/workflow/<str:workflow_type_code>/employee/add/",
            workflow_views.workflow_add_employee_modal,
            name="workflow_add_employee_modal",
        ),
        path(
            "dashboard/workflow/<str:workflow_type_code>/employee/add/submit/",
            workflow_views.workflow_add_employee,
            name="workflow_add_employee",
        ),
        path(
            "dashboard/workflow/<str:workflow_type_code>/employee/<uuid:employee_id>/quick-enroll/",
            workflow_views.employee_workflow_quick_enroll,
            name="employee_workflow_quick_enroll",
        ),

        path(
            "dashboard/workflow/<str:workflow_type_code>/employee/<uuid:employee_id>/stage/<uuid:stage_id>/toggle/",
            workflow_views.employee_workflow_stage_toggle,
            name="employee_workflow_stage_toggle",
        ),
        path(
            "dashboard/workflow/<str:workflow_type_code>/employee/<uuid:employee_id>/status/<str:status>/",
            workflow_views.employee_workflow_set_status,
            name="employee_workflow_set_status",
        ),

        path(
            "dashboard/workflow/<str:workflow_type_code>/employee/<uuid:employee_id>/remove/",
            workflow_views.employee_workflow_remove,
            name="employee_workflow_remove",
        ),

        path("dashboard/workflow/<str:workflow_type_code>/steps/", workflow_views.workflow_steps_modal, name="workflow_steps_modal"),
        path("dashboard/workflow/<str:workflow_type_code>/steps/create/", workflow_views.workflow_stage_create, name="workflow_stage_create"),
        path("dashboard/workflow/step/<uuid:pk>/update/", workflow_views.workflow_stage_update, name="workflow_stage_update"),
        path("dashboard/workflow/step/<uuid:pk>/delete/", workflow_views.workflow_stage_delete, name="workflow_stage_delete"),
        path("dashboard/workflow/step/<uuid:pk>/reorder/<str:direction>/", workflow_views.workflow_stage_reorder, name="workflow_stage_reorder"),
        path("dashboard/workflow/step/<uuid:pk>/move/<int:position>/", workflow_views.workflow_stage_move, name="workflow_stage_move"),


        # ========================
        # Lock Screen
        # ========================
        path("lock-screen/", dashboard_page_views.lock_screen, name="lock_screen"),
        path("unlock/", dashboard_page_views.unlock, name="unlock"),
        path("locked/", dashboard_page_views.locked, name="locked"),
        # ========================
        # PWA
        # ========================
        path("", include("pwa.urls")),
        # ========================
        # Page Not Found
        # ========================
        re_path(r"^.*/$", dashboard_page_views.page_not_found),
    ]
    + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
)