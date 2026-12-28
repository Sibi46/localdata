"""Browsing city is independent of an account/shop's actual address."""
import re
import unicodedata
from uuid import UUID, uuid4
from django import forms
from django.contrib import messages
from django.db import transaction
from django.db.models import Case, When, Value, IntegerField, Q, Count
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST
from .models import CityPreference, CompanyProfile, Product, User

CITIES = ('Vandavasi', 'Cheyyar', 'Kanchipuram', 'Melmaruvathur', 'Tindivanam')
ALIASES = {'tindivanam': ('Tindivanam', 'Thindivanam'), 'kanchipuram': ('Kanchipuram', 'Kancheepuram'),
           'cheyyar': ('Cheyyar', 'Thiruvettipuram', 'Tiruvettipuram')}


def clean_city(value):
    value = re.sub(r'\s+', ' ', value.strip())
    if not value or len(value) > 100 or not all(unicodedata.category(c)[0] in ('L','M') or c.isspace() or c in "-.'" for c in value):
        raise forms.ValidationError('Enter a valid city name.')
    for city in CITIES:
        if value.casefold() in [s.casefold() for s in ALIASES.get(city.casefold(), (city,))]:
            return city
    return value.title()


def selected_city(request):
    if hasattr(request, '_selected_city'):
        return request._selected_city
    city = request.session.get('browsing_city', '')
    if not city and request.user.is_authenticated:
        city = CityPreference.objects.filter(user=request.user).values_list('city', flat=True).first() or ''
    if city:
        try:
            city = clean_city(city)
        except forms.ValidationError:
            city = ''
    request._selected_city = city
    return city


def city_query(city, city_field='user__city', pin_field='user__pincode'):
    if city:
        city = clean_city(city)
    query = Q(pk__in=[])
    for alias in ALIASES.get(city.casefold(), (city,)):
        query |= Q(**{city_field+'__iexact': alias})
    if city == 'Vandavasi':
        query |= Q(**{city_field:'', pin_field:'604408'})
    return query


def city_order(records, city, city_field='user__city', pin_field='user__pincode'):
    from .payment_workflow import sponsored
    from .shop_membership import public_records
    records = sponsored(public_records(records))
    if not city:
        return records
    return records.annotate(_city_rank=Case(When(city_query(city, city_field, pin_field), then=Value(0)),
        When(city_query('Vandavasi', city_field, pin_field), then=Value(1)), default=Value(2), output_field=IntegerField())).order_by('_city_rank', *(records.query.order_by or ('pk',)))


def browsing_city_options():
    """Offer shop locations, never cities entered only as browsing preferences."""
    from .shop_membership import public_shops
    options = {city.casefold(): city for city in CITIES}
    addresses = public_shops().filter(user__is_active=True).exclude(user__city='').values_list('user__city', flat=True).distinct()
    for address in addresses:
        try:
            city = clean_city(address)
        except forms.ValidationError:
            continue
        options.setdefault(city.casefold(), city)
    return list(CITIES) + sorted((city for city in options.values() if city not in CITIES), key=str.casefold)


class CityForm(forms.Form):
    city = forms.ChoiceField(choices=[(c,c) for c in CITIES]+[('other','Other city')])
    other_city = forms.CharField(max_length=100, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['city'].choices = [(city, city) for city in browsing_city_options()] + [('other', 'Other city')]

    def clean(self):
        data = super().clean()
        if data.get('city'):
            data['selected'] = clean_city(data.get('other_city','') if data['city']=='other' else data['city'])
        return data


@require_POST
def choose(request):
    from .account import safe_return
    from .views import _rate_limit, _get_client_ip
    if not _rate_limit('city-select:'+_get_client_ip(request), 120, 3600):
        messages.error(request, 'Too many city changes. Please try again later.')
        return redirect('/')
    form = CityForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Select a city. For Other city, enter your city name.')
        return redirect('/')
    city = form.cleaned_data['selected']
    with transaction.atomic():
        if request.user.is_authenticated:
            User.objects.select_for_update().get(pk=request.user.pk)
        row = CityPreference.objects.filter(user=request.user).first() if request.user.is_authenticated else None
        try:
            visitor = UUID(request.session.get('city_visitor', ''))
        except (ValueError, TypeError, AttributeError):
            visitor = uuid4()
        if row is None:
            row = CityPreference.objects.filter(visitor=visitor, user__isnull=True).first()
        if row is None:
            row = CityPreference(visitor=uuid4())
        row.city = city
        if request.user.is_authenticated:
            row.user = request.user
        row.save()
        request.session['city_visitor'] = str(row.visitor)
    request.session['browsing_city'] = city
    for key in ('active_pincode','offers_pincode','news_pincode'):
        request.session.pop(key, None)
    return redirect(safe_return(request, '/'))


def city_context(request):
    city = selected_city(request)
    return {'browsing_city':city, 'city_options':browsing_city_options(),
        'city_selection_needed':not city and not (request.user.is_authenticated and request.user.admin_role),
        'show_city_picker':not request.path.startswith(('/super-admin/','/admin/','/admin-workspace/','/assigned-admin/','/team/','/privacy/','/terms/','/about/','/login/','/register/','/forgot-password/','/reset-password/')) and not (request.user.is_authenticated and request.user.admin_role)}


def stats(request):
    from .pilot_admin import private
    return private(_stats)(request)


def _stats(request):
    cities = list(CityPreference.objects.values_list('city', flat=True).distinct())
    cities = list(CITIES) + sorted(set(cities)-set(CITIES))
    rows=[]
    for city in cities:
        choices = CityPreference.objects.filter(city=city)
        rows.append({'city':city,'visitors':choices.count(),'registered':choices.filter(user__isnull=False).count(),
            'shops':CompanyProfile.objects.filter(city_query(city)).count(),
            'products':Product.objects.filter(city_query(city,'shop__user__city','shop__user__pincode')).count()})
    return render(request,'pilot_admin/cities.html',{'tab':'cities','city_rows':rows})


from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

@receiver(user_logged_in, dispatch_uid='link_browsing_city')
def link_browsing_city(sender, request, user, **kwargs):
    if request is None or user.admin_role:
        return
    with transaction.atomic():
        User.objects.select_for_update().get(pk=user.pk)
        row=CityPreference.objects.filter(user=user).first()
        if row is None:
            try:
                visitor=UUID(request.session.get('city_visitor',''))
            except (ValueError,TypeError,AttributeError):
                return
            row=CityPreference.objects.filter(visitor=visitor,user__isnull=True).first()
            if row:
                row.user=user
                row.save(update_fields=['user'])
        if row:
            request.session['browsing_city']=row.city
            request.session['city_visitor']=str(row.visitor)


def admin_city_options():
    custom=set(CityPreference.objects.values_list('city',flat=True))
    custom.update(User.objects.exclude(city='').values_list('city',flat=True).distinct())
    return list(CITIES)+sorted(custom-set(CITIES))
