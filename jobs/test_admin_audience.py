import uuid
from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from django.urls import reverse
from .models import User,AnalyticsVisitor,AnalyticsVisit,AnalyticsEvent
from .admin_audience import audience

class AdminAudienceTests(TestCase):
 def setUp(self):
  self.admin=User.objects.create_user('audience-admin',admin_role='super_admin')
  self.member=User.objects.create_user('audience-member',first_name='Priya',phone='9876504321')
  self.other=User.objects.create_user('audience-offline',is_active=False)
  self.start=timezone.now()-timedelta(days=7)
 def visit(self,user=None,minutes=0,ended=False):
  now=timezone.now();browser=AnalyticsVisitor.objects.create(last_seen=now)
  return AnalyticsVisit.objects.create(visitor=browser,user=user,last_seen=now-timedelta(minutes=minutes),engagement_updated_at=now,ended_at=now if ended else None)
 def signup(self,visit,minutes):
  e=AnalyticsEvent.objects.create(id=uuid.uuid4(),visit=visit,event_type='pageview',path='/register/')
  AnalyticsEvent.objects.filter(pk=e.pk).update(created_at=timezone.now()-timedelta(minutes=minutes))
 def test_counts_distinguish_browsers_accounts_and_online(self):
  self.visit(self.member);self.visit(self.member);self.visit();self.visit(self.other)
  stats=audience(self.start)
  self.assertEqual(stats['all_visitors'],4)
  self.assertEqual(stats['all_registrations'],2)
  self.assertEqual(stats['online_members'],1)
  self.assertEqual(stats['guest_only_browsers'],1)
  self.assertEqual(stats['disabled_accounts'],1)
  self.client.force_login(self.admin)
  page=self.client.get(reverse('analytics_dashboard'));self.assertEqual(page.status_code,200)
  self.assertEqual(page.context['audience']['all_registrations'],2)
 def test_signup_funnel_excludes_recent_starts_and_existing_members(self):
  completed=self.visit(self.member);self.signup(completed,120)
  abandoned=self.visit(minutes=90);self.signup(abandoned,90)
  in_progress=self.visit();self.signup(in_progress,5)
  old_user=User.objects.create_user('audience-existing')
  User.objects.filter(pk=old_user.pk).update(date_joined=timezone.now()-timedelta(days=30))
  old=self.visit(old_user);self.signup(old,60)
  stats=audience(self.start)
  self.assertEqual(stats['signup_started'],3)
  self.assertEqual(stats['signup_without_account'],1)
 def test_period_only_counts_new_registrations_and_visiting_browsers(self):
  User.objects.filter(pk=self.member.pk).update(date_joined=timezone.now()-timedelta(days=30))
  self.visit(self.member,minutes=60*24*10);self.visit()
  stats=audience(self.start)
  self.assertEqual(stats['new_registrations'],1)
  self.assertEqual(stats['all_visitors'],2)
  self.assertEqual(stats['guest_only_browsers'],1)
 def test_user_activity_filters_and_status_are_separate(self):
  self.visit(self.member);self.visit(self.other,minutes=180)
  self.client.force_login(self.admin)
  response=self.client.get(reverse('super_admin_users'),{'activity':'online'})
  self.assertEqual([u.pk for u in response.context['page']],[self.member.pk])
  self.assertContains(response,self.member.phone);self.assertContains(response,'Online now')
  response=self.client.get(reverse('super_admin_users'),{'account_status':'disabled'})
  self.assertEqual([u.pk for u in response.context['page']],[self.other.pk])
  response=self.client.get(reverse('super_admin_users'),{'activity':'never'})
  self.assertIn(self.admin.pk,[u.pk for u in response.context['page']])
 def test_live_identifies_registered_member_only_for_superadmin(self):
  self.visit(self.member)
  self.client.force_login(self.member)
  self.assertEqual(self.client.get(reverse('analytics_live')).status_code,403)
  self.client.force_login(self.admin)
  data=self.client.get(reverse('analytics_live')).json()
  self.assertEqual(data['visitors'][0]['phone'],self.member.phone)
  self.assertEqual(data['visitors'][0]['url'],reverse('pilot_admin_user',args=[self.member.pk]))
 def test_expired_and_ended_visits_are_not_online(self):
  self.visit(self.member,minutes=2);self.visit(self.other,ended=True)
  self.assertEqual(audience(self.start)['online_members'],0)
