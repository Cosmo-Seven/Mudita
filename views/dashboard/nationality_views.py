from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from utils.decorators import custom_login_required
from helpers.filters import filter_querysets
from decorators.role_decorator import role_permission_required
from core.models import NationalityModel
from constants.message import CREATE, UPDATE, DELETE


# ========================
# Nationality List
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("view_nationalitymodel")
def nationality_list(request):
    nationalities = NationalityModel.objects.all().order_by("name")

    filters = filter_querysets(
        request,
        nationalities,
        search_fields=["name", "country_code"],
        date_field="created_at",
        order="name",
    )

    context = {
        "nationalities": filters["page_obj"],
        **filters,
    }
    return render(request, "dashboard/nationality_list.html", context)


# ========================
# Nationality Create
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("add_nationalitymodel")
def nationality_create(request):
    if request.method == "POST":
        name = request.POST.get("name")
        country_code = request.POST.get("country_code")

        NationalityModel.objects.create(
            name=name,
            country_code=country_code,
        )
        messages.success(request, CREATE)
        return redirect("nationality_list")


# ========================
# Nationality Update
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("change_nationalitymodel")
def nationality_update(request, pk):
    nationality = get_object_or_404(NationalityModel, id=pk)

    if request.method == "POST":
        nationality.name = request.POST.get("name")
        nationality.country_code = request.POST.get("country_code")
        nationality.save()
        messages.success(request, UPDATE)
        return redirect("nationality_list")


# ========================
# Nationality Delete
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("delete_nationalitymodel")
def nationality_delete(request, pk):
    nationality = get_object_or_404(NationalityModel, id=pk)
    nationality.delete()
    messages.success(request, DELETE)
    return redirect("nationality_list")
