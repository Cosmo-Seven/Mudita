from django import forms
from django.contrib import messages
from django.shortcuts import redirect, render

from core.models import AccountDeletionRequestModel


class AccountDeletionRequestForm(forms.Form):
    email = forms.EmailField(max_length=254)
    confirmation = forms.BooleanField()


def landing_page(request):
    return render(request, "landing.html")


def privacy_policy(request):
    return render(request, "legal/privacy_policy.html")


def account_deletion(request):
    form = AccountDeletionRequestForm(
        request.POST if request.method == "POST" else None
    )
    if request.method == "POST" and form.is_valid():
        AccountDeletionRequestModel.objects.create(
            email=form.cleaned_data["email"].strip()
        )
        messages.success(
            request,
            "Your request has been received. Our team will verify it before taking action.",
        )
        return redirect("account_deletion")

    return render(request, "legal/account_deletion.html", {"form": form})
