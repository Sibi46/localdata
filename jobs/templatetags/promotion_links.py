from django import template
from jobs.promotion_tools import promotion_whatsapp

register = template.Library()


@register.simple_tag
def promote_shop_link(company):
    return promotion_whatsapp(company)


@register.simple_tag
def promote_product_link(product):
    return promotion_whatsapp(product.shop, product)
