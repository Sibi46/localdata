from unittest.mock import patch
from django.test import AsyncClient, TestCase, override_settings
from .models import User, SiteIncident


@override_settings(DEBUG=False, ALLOWED_HOSTS=['testserver'], SECURE_SSL_REDIRECT=False)
class AdminPermissionResponseTests(TestCase):
    def setUp(self):
        self.user=User.objects.create_user('ordinary-payment-viewer')
        self.client.force_login(self.user)

    def test_denied_payments_remains_403_when_page_context_is_unavailable(self):
        with patch('jobs.context_processors.site_ads', side_effect=RuntimeError('Unavailable')):
            response=self.client.get('/super-admin/payments/')
        self.assertContains(response,'Access Denied',status_code=403)
        self.assertFalse(SiteIncident.objects.exists())

    async def test_denied_payments_under_asgi(self):
        client=AsyncClient()
        await client.aforce_login(self.user)
        response=await client.get('/super-admin/payments/')
        self.assertEqual(response.status_code,403)
