from django.test import TestCase, override_settings
from django.urls import reverse
from .models import CompanyProfile, Conversation, Message, Product, User


@override_settings(STORAGES={'default': {'BACKEND': 'django.core.files.storage.InMemoryStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}})
class ProductChatTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user('inquiry-owner', user_type='shop', phone='9876543210')
        cls.member = User.objects.create_user('inquiry-member')
        cls.outsider = User.objects.create_user('inquiry-outside', user_type='shop')
        cls.shop = CompanyProfile.objects.create(user=cls.owner, company_name='Inquiry Shop')
        cls.other_shop = CompanyProfile.objects.create(user=cls.outsider, company_name='Other Shop')
        cls.product = Product.objects.create(shop=cls.shop, name='Handmade bowl', image='products/bowl.jpg')
        cls.foreign = Product.objects.create(shop=cls.other_shop, name='Private reference', image='products/other.jpg')
        cls.conv = Conversation.objects.create(user_a=cls.owner, user_b=cls.member)

    def test_ask_shop_opens_composer_with_product_and_does_not_send_message(self):
        self.client.force_login(self.member)
        response = self.client.get(reverse('start_conversation', args=[self.owner.pk]), {'product': self.product.pk})
        self.assertEqual(response.status_code, 302)
        self.assertIn(f'?product={self.product.pk}', response.url)
        page = self.client.get(response.url)
        self.assertContains(page, 'Handmade bowl')
        self.assertEqual(page.context['inquiry_product'], self.product)
        self.assertFalse(Message.objects.exists())
        detail = self.client.get(self.product.get_absolute_url())
        self.assertContains(detail, '?product='+str(self.product.pk))
        self.assertContains(detail, 'tel:9876543210')

    def test_product_message_is_persistent_and_owner_can_reply_with_reference(self):
        self.client.force_login(self.member)
        result = self.client.post(reverse('send_message'), {'conv_id': self.conv.pk,
            'content': 'Is this available?', 'product_id': self.product.pk})
        self.assertTrue(result.json()['ok'])
        msg = Message.objects.get()
        self.assertEqual(msg.product, self.product)
        self.assertEqual(msg.product_name, 'Handmade bowl')
        self.assertIn('Handmade bowl', result.json()['html'])
        self.client.force_login(self.owner)
        page = self.client.get(reverse('chat_room', args=[self.conv.pk]))
        self.assertContains(page, 'Reply about this product')
        result = self.client.post(reverse('send_message'), {'conv_id': self.conv.pk,
            'content': 'Yes, available', 'product_id': self.product.pk})
        self.assertTrue(result.json()['ok'])
        self.assertEqual(Message.objects.filter(product=self.product).count(), 2)

    def test_other_shop_and_malformed_references_are_rejected(self):
        self.client.force_login(self.member)
        for value in [self.foreign.pk, 'bad', '-1', '9'*30]:
            self.assertEqual(self.client.post(reverse('send_message'), {'conv_id': self.conv.pk,
                'content': 'Hello', 'product_id': value}).status_code, 404)
        self.assertFalse(Message.objects.exists())
        self.assertEqual(self.client.get(reverse('start_conversation', args=[self.owner.pk]),
            {'product': self.foreign.pk}).status_code, 404)

    def test_deleted_product_preserves_message_text_and_snapshot(self):
        msg = Message.objects.create(conversation=self.conv, sender=self.member, receiver=self.owner,
            product=self.product, product_name=self.product.name, content='Question about bowl')
        self.product.delete()
        msg.refresh_from_db()
        self.assertIsNone(msg.product_id)
        self.assertEqual(msg.product_name, 'Handmade bowl')
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse('chat_room', args=[self.conv.pk])), 'Product no longer available')

    def test_unauthorized_person_cannot_send_or_read_referenced_messages(self):
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.post(reverse('send_message'), {'conv_id': self.conv.pk,
            'content': 'Hello', 'product_id': self.product.pk}).status_code, 403)
        self.assertEqual(self.client.get(reverse('chat_room', args=[self.conv.pk])).status_code, 302)
