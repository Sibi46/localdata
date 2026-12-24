"""Private printable shop cards and owner-address message drafts."""
import base64
from html import escape
from io import BytesIO
from urllib.parse import quote

import qrcode
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views.decorators.http import require_GET

from .models import CompanyProfile
from .pilot_admin import private
from .shop_share import shop_url


def card_context(company):
    owner=company.user
    phone=''
    for value in (owner.whatsapp,owner.business_phone,owner.phone):
        digits=''.join(c for c in value if c.isascii() and c.isdigit())
        if len(digits)==10:
            phone='91'+digits
            break
        if len(digits)==12 and digits.startswith('91'):
            phone=digits
            break
    message=(f'Hello! This is LocalFrom. Your shop QR card for {company.company_name} is ready. '
             'We would like to send the printed card by post/courier. Please reply with your '
             'recipient name, full delivery address, landmark, city, PIN code and contact number. '
             f'Your shop link: {shop_url(company)}')
    return {'shop_card_url':reverse('admin_shop_qr_card',args=[company.pk]),
            'shop_owner_whatsapp':'https://wa.me/'+phone+'?text='+quote(message,safe='') if phone else '',
            'shop_address_message':message}


@private
@require_GET
def card(request,pk):
    company=get_object_or_404(CompanyProfile.objects.select_related('user'),pk=pk)
    code=qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,box_size=10,border=4)
    code.add_data(shop_url(company));code.make(fit=True)
    buffer=BytesIO();code.make_image(fill_color='black',back_color='white').save(buffer,format='PNG')
    png=base64.b64encode(buffer.getvalue()).decode('ascii')
    # Text remains Unicode in the printable SVG; all owner content is escaped.
    name=escape(company.company_name)
    city=escape(' · '.join(filter(None,[company.user.city,company.user.pincode])))
    name_size=30 if len(company.company_name)<35 else 22
    fit=' textLength="620" lengthAdjust="spacingAndGlyphs"' if len(company.company_name)>44 else ''
    svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="720" height="980" viewBox="0 0 720 980">
    <rect width="720" height="980" rx="32" fill="#f0f8f3"/>
    <rect x="24" y="24" width="672" height="932" rx="24" fill="white" stroke="#d2e5da"/>
    <g font-family="sans-serif" text-anchor="middle">
    <text x="360" y="98" font-size="42" font-weight="700" fill="#084b43">Local<tspan fill="#f77708">From</tspan></text>
    <text x="360" y="150" font-size="18" fill="#63786f">YOUR LOCAL SHOP, ONE SCAN AWAY</text>
    <text x="360" y="224" font-size="{name_size}" font-weight="700" fill="#153c32"{fit}>{name}</text>
    <text x="360" y="270" font-size="20" fill="#61766b">{city}</text>
    <image x="110" y="300" width="500" height="500" href="data:image/png;base64,{png}"/>
    <text x="360" y="846" font-size="28" font-weight="700" fill="#075e4b">Scan to view our shop</text>
    <text x="360" y="890" font-size="20" fill="#61766b">Products · Offers · Contact</text>
    <text x="360" y="930" font-size="16" fill="#61766b">www.localfrom.com</text></g></svg>'''
    response=HttpResponse(svg,content_type='image/svg+xml')
    disposition='attachment' if request.GET.get('download')=='1' else 'inline'
    response['Content-Disposition']=f'{disposition}; filename="localfrom-shop-{company.pk}-card.svg"'
    response['X-Content-Type-Options']='nosniff'
    return response
