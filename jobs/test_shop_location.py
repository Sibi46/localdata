from decimal import Decimal
from urllib.parse import parse_qs, urlsplit
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from .models import CompanyProfile, User
from .shop_location import ShopLocationForm


class ShopLocationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user('map-owner', user_type='shop')
        cls.viewer = User.objects.create_user('map-viewer')
        cls.other = User.objects.create_user('map-other', user_type='shop')
        cls.shop = CompanyProfile.objects.create(user=cls.owner, company_name='Map shop')
        cls.other_shop = CompanyProfile.objects.create(user=cls.other, company_name='Other map shop')

    def test_owner_saves_public_directions_and_removes_them(self):
        url = reverse('shop_location')
        self.client.force_login(self.viewer)
        self.assertNotContains(self.client.get(self.shop.get_absolute_url()), 'Get Directions')
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(url), 'Use my current location')
        response = self.client.post(url, {'latitude': '12.500000', 'longitude': '79.600000',
                                          'shop': self.other_shop.pk})
        self.assertEqual(response.status_code, 302)
        self.shop.refresh_from_db(); self.other_shop.refresh_from_db()
        self.assertEqual(self.shop.latitude, Decimal('12.5'))
        self.assertIsNone(self.other_shop.latitude)
        params = parse_qs(urlsplit(self.shop.directions_url).query)
        self.assertEqual(params, {'api': ['1'], 'destination': ['12.500000,79.600000']})
        self.client.force_login(self.viewer)
        self.assertContains(self.client.get(self.shop.get_absolute_url()), 'Get Directions')
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url, {'latitude':'', 'longitude':''}).status_code, 302)
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.directions_url, '')
        self.assertNotContains(self.client.get(self.shop.get_absolute_url()), 'Get Directions')

    def test_pair_ranges_finite_numbers_and_zero_coordinates(self):
        for lat, lng in [('91','1'), ('1','181'), ('-91','1'), ('1','-181'),
                         ('1',''), ('','1'), ('NaN','1'), ('Infinity','1')]:
            with self.subTest(lat=lat, lng=lng):
                form = ShopLocationForm({'latitude':lat,'longitude':lng}, instance=self.shop)
                self.assertFalse(form.is_valid())
        form = ShopLocationForm({'latitude':'0','longitude':'0'}, instance=self.shop)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.assertTrue(self.shop.directions_url)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CompanyProfile.objects.filter(pk=self.shop.pk).update(latitude=None)

    def test_only_authenticated_owner_can_edit_and_csrf_is_required(self):
        url = reverse('shop_location')
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.post(url, {'latitude':'1','longitude':'2'}).status_code, 404)
        secure = Client(enforce_csrf_checks=True); secure.force_login(self.owner)
        self.assertEqual(secure.post(url, {'latitude':'1','longitude':'2'}).status_code, 403)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url, {'latitude':'99','longitude':'2'}).status_code, 200)
        self.shop.refresh_from_db(); self.assertIsNone(self.shop.latitude)
