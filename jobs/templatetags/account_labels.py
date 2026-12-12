from django import template
from jobs.display_labels import member_name, chat_name, role_name

register = template.Library()
register.filter('member_name', member_name)
register.filter('chat_name', chat_name)
register.filter('role_name', role_name)
