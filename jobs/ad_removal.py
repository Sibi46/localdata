"""Stop ad publication while retaining application and renewal history."""
from django import forms
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta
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


class RepublishAdForm(forms.Form):
    placement = forms.ChoiceField(choices=AdPost.PLACEMENTS)
    starts_at = forms.DateField(label='Start date', widget=forms.DateInput(attrs={'type': 'date'}))
    ends_at = forms.DateField(label='End date', widget=forms.DateInput(attrs={'type': 'date'}))

    def clean(self):
        data = super().clean()
        start, end = data.get('starts_at'), data.get('ends_at')
        if start and start < timezone.localdate():
            self.add_error('starts_at', 'Choose today or a future start date.')
        if start and end and end < start:
            self.add_error('ends_at', 'End date must be on or after the start date.')
        return data


@private
@require_http_methods(['GET', 'POST'])
def republish(request, pk):
    ad = get_object_or_404(AdPost.objects.select_related('user'), pk=pk)
    if ad.payment_required:
        messages.info(request,'Review this paid banner through Payments & promotions.')
        return redirect('admin_payments')
    if ad.status != 'removed':
        messages.info(request, 'Only a removed ad can be republished here.')
        return redirect('pilot_admin_ad', pk=pk)
    today = timezone.localdate()
    form = RepublishAdForm(request.POST if request.method == 'POST' else None, initial={
        'placement': ad.placement, 'starts_at': today, 'ends_at': today+timedelta(days=ad.requested_days-1)})
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            ad = get_object_or_404(AdPost.objects.select_for_update().select_related('user'), pk=pk)
            if ad.status != 'removed':
                return redirect('pilot_admin_ad', pk=pk)
            if not ad.user.is_active:
                form.add_error(None, 'The owner account is inactive. This ad cannot be published.')
            elif form.cleaned_data['placement'] in ('products', 'both') and not ad.creative_image:
                form.add_error('placement', 'This ad has no designed banner. Choose Home page or submit a new banner application.')
            else:
                ad.status = 'approved'
                ad.placement = form.cleaned_data['placement']
                ad.starts_at = form.cleaned_data['starts_at']
                ad.expires_at = form.cleaned_data['ends_at']
                ad.approved_at = timezone.now()
                ad.reject_note = ''
                ad.save(update_fields=['status', 'placement', 'starts_at', 'expires_at', 'approved_at', 'reject_note'])
                record_activity(request.user, 'ads', 'republish', ad.pk, ad.title or ad.company_name,
                    details={'placement': ad.placement, 'starts_at': str(ad.starts_at), 'ends_at': str(ad.expires_at)})
                UserNotification.objects.create(user=ad.user, title='Your ad is published again',
                    message=f'{ad.title or ad.company_name}: scheduled from {ad.starts_at:%d %b %Y} to {ad.expires_at:%d %b %Y}.',
                    notif_type='success', link=reverse('ad_applications'))
                messages.success(request, 'Ad republished with the same design and history.')
                return redirect('pilot_admin_ad', pk=pk)
    return render(request, 'pilot_admin/republish_ad.html', {'ad': ad, 'form': form, 'tab': 'ads'})
