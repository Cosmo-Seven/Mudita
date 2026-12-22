from django.db import models
from models.base_models import BaseModel
from models.language_models import LanguageModel
from models.role_models import RoleModel
from models.site_models import SiteModel
from models.text_key_models import TextKeyModel
from models.translation_models import TranslationModel
from models.user_models import UserModel

# -- Attachment Models --
from models.attachment_models import DocumentTypeModel, AddressModel, DocumentModel

# -- Employer Models --
from models.employer_models import BusinessTypeModel, EmployerModel
from models.employee_models import (
    NationalityModel,
    EmployeeModel,
    EmployeeProfileModel,
    Employee90DayReportModel,
    EmployeePakanModel,
    EmployeeRedPassportModel,
)
from models.group_models import GroupModel, TeamModel

from models.workflow_models import (
    EmployeeWorkflowModel,
    EmployeeWorkflowStageLogModel,
    WorkflowJobModel,
    WorkflowStageModel,
    WorkflowTypeModel,
    EmployeeRequestModel,
)

# -- Push Notification Models --
from models.push_models import PushSubscriptionModel
from models.privacy_models import AccountDeletionRequestModel

# -- System (Activity Log / Trash) --
from models.activity_models import ActivityLogModel
from models.trash_models import TrashModel