import csv
from io import StringIO
from django.test import TestCase
from django.urls import reverse
from .models import AdminActivity, CompanyProfile, User


class AdminContactsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user('contacts-admin', admin_role='super_admin')
        cls.owner = User.objects.create_user('contacts-owner', user_type='shop', first_name='Shop Owner',
                                             phone='9876543210', whatsapp='9876543211', city='Vandavasi')
        cls.shop = CompanyProfile.objects.create(user=cls.owner, company_name='Contact shop')
        cls.member = User.objects.create_user('contacts-member', first_name='=UNTRUSTED', phone='9876543212')
        cls.staff = User.objects.create_user('contacts-staff', is_staff=True)
        cls.inactive = User.objects.create_user('contacts-inactive', phone='9876543213', is_active=False)
        User.objects.bulk_create([User(username=f'contact-{i}', first_name=f'Member {i}',
            phone=str(9000000000+i)) for i in range(52)])

    def setUp(self):
        self.url = reverse('admin_contacts')

    def test_only_superadmin_can_list_and_export(self):
        for query in ['', '?export=csv', '?export=phones']:
            self.assertEqual(self.client.get(self.url+query).status_code, 302)
            for user in [self.owner, self.member, self.staff]:
                self.client.force_login(user)
                self.assertEqual(self.client.get(self.url+query).status_code, 403)
            self.client.logout()

    def test_pagination_and_full_csv_export_with_safe_fields(self):
        self.client.force_login(self.admin)
        page = self.client.get(self.url)
        self.assertEqual(len(page.context['contacts']), 50)
        self.assertEqual(page.context['page'].paginator.count, User.objects.count())
        response = self.client.get(self.url+'?export=csv')
        body = b''.join(response.streaming_content).decode('utf-8-sig')
        rows = list(csv.reader(StringIO(body)))
        self.assertEqual(len(rows)-1, User.objects.count())
        self.assertNotIn('password', body.lower())
        self.assertIn("'=UNTRUSTED", body)
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(AdminActivity.objects.filter(action='export_contacts').count(), 1)

    def test_search_type_status_and_deduplicated_numbers(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.url, {'kind':'shops','status':'active','q':'Contact shop'})
        self.assertEqual([r['member'].pk for r in response.context['contacts']], [self.owner.pk])
        self.assertContains(response, '+919876543211')
        self.assertEqual(self.client.get(self.url, {'kind':'shops','export':'phones'}).content.decode(), '+919876543211')
        User.objects.filter(pk=self.member.pk).update(phone=self.owner.whatsapp)
        numbers = self.client.get(self.url, {'export':'phones'}).content.decode().splitlines()
        self.assertEqual(numbers.count('+919876543211'), 1)
        inactive = self.client.get(self.url, {'status':'inactive','export':'phones'}).content.decode()
        self.assertEqual(inactive, '+919876543213')
        without = self.client.get(self.url, {'kind':'users','q':'Contact shop'})
        self.assertEqual(without.context['page'].paginator.count, 0)
