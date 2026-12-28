from django.test import TestCase, Client
from django.urls import reverse
from .models import User, CompanyProfile, Product, CityPreference, AdminProfile
from .assigned_admin import scoped_records, ScopeForm


class CityDiscoveryTests(TestCase):
    def setUp(self):
        self.shops=[]
        for n, city in enumerate(['Vandavasi','Tindivanam','Cheyyar']):
            owner=User.objects.create_user('city-owner-'+str(n), city=city, pincode='604408' if n==0 else '600001')
            shop=CompanyProfile.objects.create(user=owner,company_name=city+' shop',display_priority=1 if n==0 else 0)
            self.shops.append(shop)
            Product.objects.create(shop=shop,name=city+' product',category='Food',price=100,discount_percent=10,image='products/test.jpg')

    def select(self, city='Tindivanam', **extra):
        return self.client.post(reverse('city_select'),{'city':city,**extra})

    def test_first_visit_popup_and_guest_selection(self):
        response=self.client.get('/')
        self.assertTrue(response.context['city_selection_needed'])
        self.assertContains(response,'data-city-required="true"')
        self.select()
        self.assertFalse(self.client.get('/').context['city_selection_needed'])
        self.assertEqual(CityPreference.objects.count(),1)
        self.select('Cheyyar')
        self.assertEqual(CityPreference.objects.count(),1)
        self.assertEqual(CityPreference.objects.get().city,'Cheyyar')

    def test_cheyyar_matches_thiruvettipuram_and_old_selection(self):
        from .cities import browsing_city_options, city_query
        owner=self.shops[2].user
        owner.city='Thiruvettipuram';owner.save(update_fields=['city'])
        self.select('Cheyyar')
        response=self.client.get('/')
        self.assertEqual(response.context['business_logos'][0].pk,self.shops[2].pk)
        self.assertEqual(response.context['home_products'][0].shop_id,self.shops[2].pk)
        self.assertTrue(CompanyProfile.objects.filter(city_query('Tiruvettipuram'),pk=self.shops[2].pk).exists())
        self.assertNotIn('Thiruvettipuram',browsing_city_options())
        session=self.client.session;session['browsing_city']='Thiruvettipuram';session.save()
        self.assertEqual(self.client.get('/').context['browsing_city'],'Cheyyar')

    def test_other_city_validation_csrf_and_safe_redirect(self):
        self.select('other',other_city='')
        self.assertEqual(CityPreference.objects.count(),0)
        self.select('other',other_city='<script>bad</script>')
        self.assertEqual(CityPreference.objects.count(),0)
        response=self.select('other',other_city='  Chennai ',next='https://evil.example/')
        self.assertEqual(response.url,'/')
        self.assertEqual(CityPreference.objects.get().city,'Chennai')
        self.assertEqual(Client(enforce_csrf_checks=True).post(reverse('city_select'),{'city':'Cheyyar'}).status_code,403)

    def test_only_shop_cities_become_public_picker_choices(self):
        self.select('other', other_city='Chennai')
        self.assertNotIn('Chennai', self.client.get('/').context['city_options'])
        owner=User.objects.create_user('custom-city-shop',city='  chennai  ')
        shop=CompanyProfile.objects.create(user=owner,company_name='Chennai shop',membership_required=False)
        duplicate=User.objects.create_user('duplicate-city-shop',city='CHENNAI')
        CompanyProfile.objects.create(user=duplicate,company_name='Another shop',membership_required=False)
        options=self.client.get('/').context['city_options']
        self.assertEqual(options.count('Chennai'),1)
        self.select('Chennai')
        self.assertEqual(self.client.session['browsing_city'],'Chennai')
        owner.is_active=False;owner.save(update_fields=['is_active'])
        duplicate.is_active=False;duplicate.save(update_fields=['is_active'])
        self.assertNotIn('Chennai', self.client.get('/').context['city_options'])

    def test_unpaid_shop_city_does_not_appear_in_picker(self):
        from django.test import override_settings
        owner=User.objects.create_user('unpaid-city-shop',city='Arani')
        shop=CompanyProfile.objects.create(user=owner,company_name='Draft city shop',membership_required=True)
        with override_settings(SHOP_MEMBERSHIP_ENFORCED=True):
            self.assertNotIn('Arani',self.client.get('/').context['city_options'])
            shop.membership_required=False;shop.save(update_fields=['membership_required'])
            self.assertIn('Arani',self.client.get('/').context['city_options'])

    def test_local_then_vandavasi_then_others(self):
        self.select()
        response=self.client.get('/')
        self.assertEqual([s.user.city for s in response.context['business_logos']],['Tindivanam','Vandavasi','Cheyyar'])
        self.assertEqual([p.shop.user.city for p in response.context['home_products']],['Tindivanam','Vandavasi','Cheyyar'])
        self.client.force_login(self.shops[1].user)
        page=self.client.get(reverse('product_list'))
        self.assertEqual([p.shop.user.city for p in page.context['products']],['Tindivanam','Vandavasi','Cheyyar'])
        self.select('other',other_city='Chennai')
        self.assertEqual(self.client.get('/').context['business_logos'][0].user.city,'Vandavasi')

    def test_browsing_city_does_not_change_shop_address(self):
        owner=self.shops[0].user
        self.client.force_login(owner)
        self.select('Cheyyar')
        owner.refresh_from_db()
        self.assertEqual(owner.city,'Vandavasi')
        self.assertEqual(owner.pincode,'604408')
        self.assertEqual(CityPreference.objects.get(user=owner).city,'Cheyyar')

    def test_private_counts_and_city_admin_filters(self):
        owner=self.shops[0].user
        self.client.force_login(owner);self.select('Cheyyar')
        self.assertEqual(self.client.get(reverse('city_stats')).status_code,403)
        admin=User.objects.create_user('city-root',admin_role='super_admin')
        self.client.force_login(admin)
        page=self.client.get(reverse('super_admin_users'),{'city':'Cheyyar'})
        self.assertEqual([u.pk for u in page.context['page']], [owner.pk])
        page=self.client.get(reverse('super_admin_dashboard'),{'city':'Cheyyar'})
        self.assertEqual([s.pk for s in page.context['page']], [self.shops[2].pk])
        stats=self.client.get(reverse('city_stats'))
        row=next(r for r in stats.context['city_rows'] if r['city']=='Cheyyar')
        self.assertEqual(row['registered'],1)
        self.assertEqual(row['visitors'],1)
        self.assertEqual(row['shops'],1)

    def test_city_admin_cannot_access_other_city_products(self):
        admin=User.objects.create_user('city-assigned',admin_role='scoped_admin')
        AdminProfile.objects.create(user=admin,role='scoped_admin',city_scope='Tindivanam',sections=['products','shops'])
        self.assertEqual(list(scoped_records(admin,'shops').values_list('pk',flat=True)),[self.shops[1].pk])
        self.assertEqual(list(scoped_records(admin,'products').values_list('shop_id',flat=True)),[self.shops[1].pk])
        self.client.force_login(admin)
        other=Product.objects.get(shop=self.shops[0])
        response=self.client.post(reverse('assigned_action',args=['products',other.pk]),{'action':'suspend'})
        self.assertEqual(response.status_code,404)
        other.refresh_from_db();self.assertTrue(other.is_active)
        self.assertEqual(self.client.get(reverse('city_stats')).status_code,302)
        form=ScopeForm(data={'city_scope':'Thindivanam','sections':['shops','products']})
        self.assertTrue(form.is_valid(),form.errors)
        self.assertEqual(form.cleaned_data['city_scope'],'Tindivanam')

    def test_login_links_guest_choice_once_and_keeps_address(self):
        from django.contrib.auth.signals import user_logged_in
        from django.test import RequestFactory
        self.select('Cheyyar')
        owner=self.shops[0].user
        request=RequestFactory().get('/')
        request.session=self.client.session
        user_logged_in.send(sender=User,request=request,user=owner)
        row=CityPreference.objects.get(user=owner)
        self.assertEqual(row.city,'Cheyyar')
        self.assertEqual(CityPreference.objects.count(),1)
        user_logged_in.send(sender=User,request=request,user=owner)
        self.assertEqual(CityPreference.objects.count(),1)
        owner.refresh_from_db();self.assertEqual(owner.city,'Vandavasi')

    def test_many_local_shops_still_show_other_cities(self):
        for n in range(7):
            owner=User.objects.create_user('extra-tindi-'+str(n),city='Tindivanam')
            CompanyProfile.objects.create(user=owner,company_name='Extra shop '+str(n))
        self.select('Tindivanam')
        shops=self.client.get('/').context['business_logos']
        self.assertEqual([s.user.city for s in shops[:6]],['Tindivanam']*6)
        self.assertEqual(shops[6].user.city,'Vandavasi')

    def test_root_can_create_city_admin_with_limited_features(self):
        admin=User.objects.create_user('city-creator-root',admin_role='super_admin')
        self.client.force_login(admin)
        response=self.client.post(reverse('manage_assigned_admins'),{
            'first_name':'City manager','username':'new-city-manager','phone':'',
            'password1':'Strong-city-pass-831!','password2':'Strong-city-pass-831!',
            'city_scope':'Tindivanam','sections':['shops','products'],
        })
        self.assertRedirects(response,reverse('manage_assigned_admins'),fetch_redirect_response=False)
        member=User.objects.get(username='new-city-manager')
        self.assertFalse(member.is_staff);self.assertFalse(member.is_superuser)
        self.assertEqual(member.admin_profile.city_scope,'Tindivanam')
        self.client.force_login(member)
        self.assertContains(self.client.get(reverse('assigned_dashboard')),'Tindivanam dashboard')
        self.assertEqual(self.client.post(reverse('assigned_action',args=['products',Product.objects.get(shop=self.shops[0]).pk]),{'action':'suspend'}).status_code,404)
