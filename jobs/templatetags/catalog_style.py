from django import template
from jobs.catalog_highlights import is_jewellery

register = template.Library()
register.filter('is_jewellery', is_jewellery)
