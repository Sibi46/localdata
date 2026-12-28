from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from .models import User, CompanyProfile, PromotionPayment
from .admin_memberships import payment_status


class AdminMembershipTests(TestCase):
    def setUp(self):
        self.owner=User.objects.create_user('payment-badge-owner')
        self.shop=CompanyProfile.objects.create(user=self.owner,company_name='Badge shop')
        self.admin=User.objects.create_user('payment-badge-root',admin_role='super_admin')
        self.client.force_login(self.admin)

    def payment(self,**kwargs):
        values=dict(user=self.owner,company=self.shop,plan='membership',amount=34900,
            receipt='badge-'+str(PromotionPayment.objects.count()),status='created',is_test=False)
        values.update(kwargs)
        return PromotionPayment.objects.create(**values)

    def test_created_and_test_payments_are_not_paid(self):
        self.payment()
        self.payment(is_test=True,status='active',paid_at=timezone.now(),starts_at=timezone.now(),ends_at=timezone.now()+timedelta(days=90))
        self.assertEqual(payment_status(self.shop)['label'],'Payment pending')
        self.assertContains(self.client.get('/super-admin/'),'Payment pending')

    def test_live_capture_active_then_expired_and_refunded(self):
        payment=self.payment(status='active',paid_at=timezone.now(),starts_at=timezone.now()-timedelta(days=1),ends_at=timezone.now()+timedelta(days=89))
        self.assertEqual(payment_status(self.shop)['label'],'Paid - Active')
        self.assertContains(self.client.get('/super-admin/'),'Paid - Active')
        payment.ends_at=timezone.now()-timedelta(seconds=1);payment.save()
        self.assertEqual(payment_status(self.shop)['label'],'Paid - Expired')
        payment.status='refunded';payment.save()
        self.assertEqual(payment_status(self.shop)['label'],'Refunded')

    def test_free_access_is_distinct_from_paid(self):
        self.shop.membership_required=False;self.shop.save()
        self.assertEqual(payment_status(self.shop)['label'],'Free access')

    def test_shop_payment_link_filters_records(self):
        own=self.payment(order_id='order_badge_own')
        other_owner=User.objects.create_user('other-badge-owner')
        other=CompanyProfile.objects.create(user=other_owner,company_name='Other badge shop')
        self.payment(company=other,order_id='order_badge_other')
        page=self.client.get('/super-admin/payments/',{'shop':self.shop.pk})
        self.assertContains(page,own.order_id)
        self.assertNotContains(page,'order_badge_other')
        detail=self.client.get('/super-admin/shops/'+str(self.shop.pk)+'/')
        self.assertContains(detail,'No confirmed live registration payment recorded.')
