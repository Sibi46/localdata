from urllib.parse import unquote
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.urls import reverse
from .models import User, CompanyProfile
from .admin_shop_qr import card_context


@override_settings(SITE_URL='https://www.localfrom.com')
class AdminShopCardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin=User.objects.create_user('card-root',admin_role='super_admin')
        cls.owner=User.objects.create_user('card-owner',phone='9876543210',city='Vandavasi')
        cls.shop=CompanyProfile.objects.create(user=cls.owner,company_name='Fancy & Gifts <shop>')

    def test_card_is_private_and_get_only(self):
        url=reverse('admin_shop_qr_card',args=[self.shop.pk])
        self.assertEqual(self.client.get(url).status_code,302)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(url).status_code,403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(url).status_code,405)

    def test_card_encodes_shop_url_and_escapes_text(self):
        self.client.force_login(self.admin)
        import qrcode
        original=qrcode.QRCode.add_data
        payload=[]
        def capture(code,data,*args,**kwargs):
            payload.append(data)
            return original(code,data,*args,**kwargs)
        with patch('qrcode.QRCode.add_data',capture):
            response=self.client.get(reverse('admin_shop_qr_card',args=[self.shop.pk]),{'download':'1'})
        self.assertEqual(payload,['https://www.localfrom.com'+self.shop.get_absolute_url()])
        self.assertEqual(response['Content-Type'],'image/svg+xml')
        self.assertContains(response,'Fancy &amp; Gifts &lt;shop&gt;')
        self.assertIn('attachment',response['Content-Disposition'])
        self.assertIn('no-store',response['Cache-Control'])

    def test_owner_message_requests_delivery_address(self):
        context=card_context(self.shop)
        self.assertTrue(context['shop_owner_whatsapp'].startswith('https://wa.me/919876543210?text='))
        self.assertIn('full delivery address',unquote(context['shop_owner_whatsapp']))
        self.assertIn(self.shop.get_absolute_url(),unquote(context['shop_owner_whatsapp']))
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('pilot_admin_shop',args=[self.shop.pk])),'Download card (PNG)')
