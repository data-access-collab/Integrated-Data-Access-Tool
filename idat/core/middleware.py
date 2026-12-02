from __future__ import annotations

from typing import TYPE_CHECKING

from django.contrib.messages import get_messages
from django.template.loader import render_to_string

if TYPE_CHECKING:
    from collections.abc import Callable

    from django.http import HttpRequest, HttpResponse

REDIRECT_HEADERS = ("HX-Redirect", "HX-Location", "HX-Refresh")


class HtmxMessagesMiddleware:
    """Shows the Django messages of an htmx request as toasts.

    An htmx response only swaps its target, so messages added during the request
    would wait for the next full page. Instead they are appended to the HTML response
    as an out-of-band swap into the toast region (partials/_toasts.html with oob,
    #toasts in the app layout). Redirects and non-HTML responses keep their messages
    for the next page. Place it after HtmxMiddleware and MessageMiddleware.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        if (
            not getattr(request, "htmx", False)
            or response.streaming
            or 300 <= response.status_code < 400  # noqa: PLR2004
            or any(header in response.headers for header in REDIRECT_HEADERS)
            or not response.get("Content-Type", "").startswith("text/html")
        ):
            return response
        messages = get_messages(request)
        if messages:
            response.content += render_to_string(
                "partials/_toasts.html", {"messages": messages, "oob": True}, request
            ).encode(response.charset)
        return response
