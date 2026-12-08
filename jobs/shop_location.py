"""Owner-confirmed public shop coordinates; route navigation stays in Google Maps."""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from .models import CompanyProfile
from .shop import owner_shop


class ShopLocationForm(forms.ModelForm):
    class Meta:
        model = CompanyProfile
        fields = ['latitude', 'longitude']
        widgets = {name: forms.NumberInput(attrs={'step': '0.000001', 'inputmode': 'decimal'})
                   for name in fields}

    def clean(self):
        values = super().clean()
        if not self.errors and ((values.get('latitude') is None) != (values.get('longitude') is None)):
            raise forms.ValidationError('Choose both latitude and longitude, or clear both to remove the location.')
        return values


@never_cache
@login_required
@require_http_methods(['GET', 'POST'])
def edit(request):
    shop = owner_shop(request)
    form = ShopLocationForm(request.POST if request.method == 'POST' else None, instance=shop)
    if request.method == 'POST' and form.is_valid():
        # Update only coordinates; do not overwrite other shop details from a stale tab.
        CompanyProfile.objects.filter(pk=shop.pk, user=request.user).update(**form.cleaned_data)
        messages.success(request, 'Shop location saved.' if form.cleaned_data['latitude'] is not None
                         else 'Shop location removed.')
        return redirect('/employer/dashboard/#my-profile')
    return render(request, 'shop/location.html', {'company': shop, 'location_pin_form': form})
