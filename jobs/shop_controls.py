"""Superadmin shop ordering and privacy-aware call-button click counts."""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, Count, F, IntegerField, Max, Sum, Value, When
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from .admin_activity import record_activity
from .models import CompanyProfile, ShopCallVisit
from .pilot_admin import private


def ordered_shops(shops, fallback):
    from .payment_workflow import sponsored
    from .shop_membership import public_shops
    shops=public_shops(shops)
    return sponsored(shops.annotate(priority_group=Case(When(display_priority__gt=0, then=Value(0)),
        default=Value(1), output_field=IntegerField())).order_by('priority_group', 'display_priority', *fallback))


class ShopOrderForm(forms.Form):
    display_priority = forms.IntegerField(min_value=0, max_value=9999, label='Display order',
        help_text='1 first, 2 next. 0 uses normal order. Equal numbers use the usual shop ordering.')


def call_totals(company):
    return company.call_visits.aggregate(members=Count('pk'), clicks=Sum('click_count'), latest=Max('last_clicked'))


@private
@require_POST
def update_order(request, pk):
    company = get_object_or_404(CompanyProfile, pk=pk)
    form = ShopOrderForm(request.POST)
    if form.is_valid():
        with transaction.atomic():
            company = get_object_or_404(CompanyProfile.objects.select_for_update(), pk=pk)
            old = company.display_priority
            company.display_priority = form.cleaned_data['display_priority']
            company.save(update_fields=['display_priority'])
            record_activity(request.user, 'shops', 'set_order', company.pk, company.company_name,
                            details={'previous': old, 'display_priority': company.display_priority})
        messages.success(request, 'Shop display order updated.')
        return redirect('pilot_admin_shop', pk=pk)
    from .pilot_admin import shop_detail_context
    return render(request, 'pilot_admin/shop_detail.html', shop_detail_context(company, priority_form=form), status=400)


@login_required
@require_POST
def call_click(request, pk):
    company = get_object_or_404(CompanyProfile.objects.select_related('user'), pk=pk, user__is_active=True)
    user = request.user
    if (user.pk == company.user_id or user.is_staff or user.is_superuser or user.admin_role
        or request.headers.get('DNT') == '1' or request.headers.get('Sec-GPC') == '1'):
        return HttpResponse(status=204)
    if not (company.user.business_phone or company.user.phone):
        return JsonResponse({'ok': False}, status=400)
    # Ignore rapid double taps without recording IPs or dialled phone numbers.
    if not cache.add(f'shop-call-tap:{company.pk}:{user.pk}', True, 5):
        return HttpResponse(status=204)
    try:
        visit, created = ShopCallVisit.objects.get_or_create(shop=company, viewer=user)
        if not created:
            ShopCallVisit.objects.filter(pk=visit.pk).update(click_count=F('click_count')+1, last_clicked=timezone.now())
    except Exception:
        cache.delete(f'shop-call-tap:{company.pk}:{user.pk}')
        raise
    return HttpResponse(status=204)


@private
@require_GET
def call_report(request):
    query = request.GET.get('q', '').strip()[:150]
    shops = CompanyProfile.objects.select_related('user').annotate(
        call_members=Count('call_visits'), call_clicks=Sum('call_visits__click_count'),
        last_call=Max('call_visits__last_clicked')).order_by('-call_clicks', 'company_name', 'pk')
    if query:
        shops = shops.filter(company_name__icontains=query)
    return render(request, 'pilot_admin/shop_calls.html', {'tab': 'calls', 'query': query,
        'page': Paginator(shops, 30).get_page(request.GET.get('page'))})
