"""Stop ad publication while retaining application and renewal history."""
from django import forms
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods
from .admin_activity import record_activity
from .models import AdPost, UserNotification
from .pilot_admin import private


class RemoveAdForm(forms.Form):
    reason = forms.CharField(max_length=500, widget=forms.Textarea(attrs={'rows': 3}))
    confirmation = forms.CharField(label='Type REMOVE to confirm', max_length=6)

    def clean_confirmation(self):
        value = self.cleaned_data['confirmation']
        if value != 'REMOVE':
            raise forms.ValidationError('Type REMOVE to confirm.')
        return value


@private
@require_http_methods(['GET', 'POST'])
def remove(request, pk):
    ad = get_object_or_404(AdPost.objects.select_related('user'), pk=pk)
    form = RemoveAdForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            ad = get_object_or_404(AdPost.objects.select_for_update(), pk=pk)
            if ad.status != 'removed':
                previous = ad.status
                ad.status = 'removed'
                ad.reject_note = form.cleaned_data['reason']
                ad.save(update_fields=['status', 'reject_note'])
                record_activity(request.user, 'ads', 'remove', ad.pk, ad.title or ad.company_name,
                    details={'previous_status': previous, 'placement': ad.placement, 'reason': form.cleaned_data['reason']})
                UserNotification.objects.create(user=ad.user, title='Your ad was removed',
                    message=f'{ad.title or ad.company_name}: {form.cleaned_data["reason"]}',
                    notif_type='warning', link=reverse('ad_applications'))
        messages.success(request, 'Ad removed from public pages. Application history retained.')
        return redirect('pilot_admin_ad', pk=pk)
    return render(request, 'pilot_admin/remove_ad.html', {'ad': ad, 'form': form, 'tab': 'ads'})
