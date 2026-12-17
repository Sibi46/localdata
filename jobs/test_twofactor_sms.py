from unittest.mock import Mock, patch
import requests
from django.test import SimpleTestCase, override_settings
from .otp_security import deliver_code


@override_settings(OTP_DELIVERY_ENABLED=True, TWO_FACTOR_API_MODE='sms',
                   TWO_FACTOR_API_KEY='synthetic-key', TWO_FACTOR_OTP_TEMPLATE='OTP1')
class TwoFactorSMSTests(SimpleTestCase):
    def test_custom_otp_template_and_no_redirects(self):
        with patch('jobs.otp_security.requests.post', return_value=Mock(ok=True, json=lambda: {'Status':'Success','Details':'session'})) as send:
            self.assertTrue(deliver_code('9876502001','654321'))
            send.assert_called_once_with('https://2factor.in/API/V1/synthetic-key/SMS/9876502001/654321/OTP1', timeout=(3.05,10), allow_redirects=False)

    def test_provider_errors_fail_closed(self):
        for response in [Mock(ok=False,json=lambda:{'Status':'Success'}), Mock(ok=True,json=lambda:{'Status':'Error'}), Mock(ok=True,json=lambda:[]), Mock(ok=True,json=Mock(side_effect=ValueError))]:
            with self.subTest(response=response), patch('jobs.otp_security.requests.post',return_value=response):
                self.assertFalse(deliver_code('9876502001','654321'))
        with patch('jobs.otp_security.requests.post',side_effect=requests.Timeout('synthetic sensitive URL')):
            self.assertFalse(deliver_code('9876502001','654321'))

    def test_invalid_inputs_and_missing_credentials_never_send(self):
        with patch('jobs.otp_security.requests.post') as send:
            self.assertFalse(deliver_code('invalid','654321'))
            self.assertFalse(deliver_code('9876502001','12345'))
            with override_settings(TWO_FACTOR_API_KEY=''):
                self.assertFalse(deliver_code('9876502001','654321'))
            with override_settings(TWO_FACTOR_API_MODE='invalid'):
                self.assertFalse(deliver_code('9876502001','654321'))
            send.assert_not_called()
