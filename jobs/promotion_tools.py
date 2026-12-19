"""Promotion enquiries and superadmin product-photo adjustment."""
from urllib.parse import quote
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods
from .admin_activity import record_activity
from .models import CompanyProfile, Product
from .pilot_admin import private
from .shop_forms import check_image

RATES = [
    ('User account', 'Free', 'Always'),
    ('Shop registration / renewal (20 products + free offer posts)', '349', '3 months'),
    ('Shop promotion', '299', '30 days'),
    ('One product promotion', '99', '30 days'),
    ('Home page banner', '499', '30 days'),
    ('Products page banner', '399', '30 days'),
    ('One offer promotion', '79', '30 days'),
    ('Combo: shop + 3 products + 1 offer', '499', '30 days'),
]


def promotion_whatsapp(company, product=None):
    origin = settings.SITE_URL.rstrip('/')
    if product:
        text = (f'Hello Local From, I want to promote my product and get more customers.\n'
                f'Shop: {company.company_name}\nProduct: {product.name}\n'
                f'Product link: {origin}{product.get_absolute_url()}\n'
                f'Shop link: {origin}{company.get_absolute_url()}\n'
                'Please help me choose a promotion plan.')
    else:
        text = (f'Hello Local From, I want to promote my shop and get more customers.\n'
                f'Shop: {company.company_name}\nShop link: {origin}{company.get_absolute_url()}\n'
                'Please help me with featured shop placement, banner ads or more product slots.')
    return 'https://wa.me/919361240355?text=' + quote(text, safe='')


@never_cache
@login_required
@require_GET
def plans(request):
    from .payments import PLANS
    company = get_object_or_404(CompanyProfile, user=request.user, user__is_active=True)
    return render(request, 'shop/promotion_plans.html', {'company': company,
        'rates': RATES, 'paid_plans': PLANS.items(), 'whatsapp_url': promotion_whatsapp(company)})


@private
@require_GET
def all_products(request):
    query = request.GET.get('q', '').strip()[:150]
    records = Product.objects.select_related('shop', 'shop__user').order_by('-pk')
    if query:
        records = records.filter(Q(name__icontains=query) | Q(shop__company_name__icontains=query) |
                                 Q(category__icontains=query) | Q(shop__company_id__icontains=query))
    from .cities import admin_city_options, city_query
    city=request.GET.get('city','').strip()[:100]
    if city:
        records=records.filter(city_query(city,'shop__user__city','shop__user__pincode'))
    return render(request, 'pilot_admin/all_products.html', {'tab': 'products', 'query': query, 'selected_city_filter':city, 'admin_city_options':admin_city_options(),
        'page': Paginator(records, 24).get_page(request.GET.get('page'))})


def photo_slots(product):
    slots = []
    if product.image:
        slots.append({'value': 'cover', 'label': 'Cover image', 'url': product.image.url, 'name': product.image.name})
    slots += [{'value': str(item.pk), 'label': f'Image {index+2}', 'url': item.image.url, 'name': item.image.name}
              for index, item in enumerate(product.images.all())]
    return slots


class PhotoAdjustmentForm(forms.Form):
    slot = forms.ChoiceField(label='Photo to adjust')
    expected_file = forms.CharField(widget=forms.HiddenInput)
    image = forms.ImageField(label='Adjusted photo', widget=forms.FileInput(attrs={
        'accept': 'image/jpeg,image/png,image/webp', 'data-image-crop': 'product',
        'data-image-preview': 'admin-product-photo'}))

    def __init__(self, *args, slots, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['slot'].choices = [(slot['value'], slot['label']) for slot in slots]

    def clean_image(self):
        return check_image(self.cleaned_data['image'])


@private
@require_http_methods(['GET', 'POST'])
def adjust_photo(request, pk):
    product = get_object_or_404(Product.objects.select_related('shop').prefetch_related('images'), pk=pk)
    slots = photo_slots(product)
    form = PhotoAdjustmentForm(request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None, slots=slots,
        initial={'slot': slots[0]['value'], 'expected_file': slots[0]['name']} if slots else {})
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            locked = get_object_or_404(Product.objects.select_for_update(), pk=pk)
            target = locked if form.cleaned_data['slot'] == 'cover' else get_object_or_404(
                locked.images.select_for_update(), pk=form.cleaned_data['slot'])
            if target.image.name != form.cleaned_data['expected_file']:
                form.add_error(None, 'This photo changed. Reload this page before saving your adjustment.')
            else:
                target.image = form.cleaned_data['image']
                target.save(update_fields=['image'])
                record_activity(request.user, 'products', 'adjust_photo', locked.pk, locked.name,
                                details={'shop_id': locked.shop_id, 'slot': form.cleaned_data['slot']})
                messages.success(request, 'Product photo updated.')
                return redirect('admin_adjust_product_photo', pk=pk)
    return render(request, 'pilot_admin/adjust_product_photo.html', {
        'tab': 'products', 'product': product, 'slots': slots, 'form': form})
