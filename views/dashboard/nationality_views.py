from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from datetime import datetime
from utils.decorators import custom_login_required
from helpers.filters import filter_querysets
from helpers.exports import export_to_excel, filter_queryset_for_export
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
# Nationality Export Excel
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("view_nationalitymodel")
def nationality_export_excel(request):
    search = request.GET.get("search", "")
    date = request.GET.get("date", "")
    date_range = request.GET.get("date_range", "")

    nationalities = filter_queryset_for_export(
        NationalityModel.objects.all().order_by("name"),
        search=search,
        date=date,
        date_range=date_range,
        search_fields=["name", "country_code"],
        date_field="created_at",
    )

    columns = ["No", "Name", "Country Code"]

    rows = [
        [
            idx,
            nationality.name or "",
            nationality.country_code or "",
        ]
        for idx, nationality in enumerate(nationalities, start=1)
    ]

    filename = f"nationality_{datetime.now().strftime('%b-%d-%Y')}.xlsx"
    return export_to_excel(filename, columns, rows)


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
