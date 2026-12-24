"""Missing pages must not depend on account, ad or notification queries."""
from django.http import HttpResponseNotFound, HttpResponseForbidden
from django.template.loader import render_to_string


def not_found(request, exception):
    # No request means no database-backed context processors. Do not echo the
    # requested URL or exception, which can contain attacker-controlled values.
    response = HttpResponseNotFound(render_to_string('errors/not_found.html'))
    response['X-Robots-Tag'] = 'noindex, follow'
    return response


def forbidden(request, exception):
    # Error rendering must not run normal account/ad/city context processors.
    # Do not expose the permission exception or details of the requested page.
    response = HttpResponseForbidden(render_to_string('403.html'))
    response['X-Robots-Tag'] = 'noindex, follow'
    response['Cache-Control'] = 'no-store'
    return response
