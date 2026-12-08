"""Superadmin-only registered member contacts and explicit contact exports."""
import csv
from itertools import chain
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse, StreamingHttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET
from .admin_activity import record_activity
from .models import User
from .offer_links import whatsapp_number
from .pilot_admin import private


def contact(member):
    shop = getattr(member, 'company', None)
    legacy = getattr(member, 'shop', None)
    number = whatsapp_number(member.whatsapp) or whatsapp_number(member.phone)
    return {'member':member, 'name':member.get_full_name() or member.username,
            'shop_name':shop.company_name if shop else legacy.shop_name if legacy else '',
            'number':'+' + number if number else ''}


def safe_cell(value):
    value = str(value or '')
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t','\r','\n')) else value


class CSVBuffer:
    def write(self, value):
        return value


@private
@require_GET
def index(request):
    query = request.GET.get('q', '').strip()[:150]
    kind = request.GET.get('kind', '')
    status = request.GET.get('status', '')
    members = User.objects.select_related('company', 'shop').order_by('-date_joined', '-pk')
    owners = Q(company__isnull=False) | Q(shop__isnull=False) | Q(user_type__in=['shop','company'])
    if kind == 'shops':
        members = members.filter(owners)
    elif kind == 'users':
        members = members.exclude(owners)
    else:
        kind = ''
    if status in ('active','inactive'):
        members = members.filter(is_active=status == 'active')
    else:
        status = ''
    if query:
        members = members.filter(Q(first_name__icontains=query) | Q(last_name__icontains=query) |
            Q(phone__icontains=query) | Q(whatsapp__icontains=query) | Q(company__company_name__icontains=query) |
            Q(shop__shop_name__icontains=query) | Q(city__icontains=query) | Q(pincode__icontains=query))
    export = request.GET.get('export')
    if export in ('csv','phones'):
        record_activity(request.user, 'users', 'export_contacts', details={
            'count':members.count(), 'format':export, 'kind':kind, 'status':status})
        if export == 'phones':
            numbers = dict.fromkeys(row['number'] for row in (contact(m) for m in members.iterator()) if row['number'])
            response = HttpResponse('\n'.join(numbers), content_type='text/plain; charset=utf-8')
        else:
            writer = csv.writer(CSVBuffer())
            def rows():
                for member in members.iterator():
                    row = contact(member)
                    yield writer.writerow([member.pk, safe_cell(row['name']), safe_cell(member.phone),
                        safe_cell(row['number']), safe_cell(row['shop_name']), safe_cell(member.city),
                        safe_cell(member.pincode), 'Active' if member.is_active else 'Inactive'])
            response = StreamingHttpResponse(chain(['\ufeff', writer.writerow([
                'User ID','Name','Registered mobile','WhatsApp number','Shop','Town','Pincode','Status'])], rows()),
                content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = 'attachment; filename="localfrom-registered-contacts.csv"'
        response['X-Content-Type-Options'] = 'nosniff'
        return response
    page = Paginator(members, 50).get_page(request.GET.get('page'))
    return render(request, 'pilot_admin/contacts.html', {'tab':'contacts','q':query,'kind':kind,'status':status,
        'page':page,'contacts':[contact(member) for member in page]})
