from __future__ import annotations

from http import HTTPStatus

import pytest
from django.contrib import messages
from django.contrib.messages import get_messages
from django.contrib.messages.middleware import MessageMiddleware
from django.contrib.sessions.middleware import SessionMiddleware
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.test import RequestFactory
from django_htmx.middleware import HtmxMiddleware

from idat.core.middleware import HtmxMessagesMiddleware

OOB = b'hx-swap-oob="beforeend"'


def run(response: HttpResponse, *, htmx: bool = True):
    """Runs a view that adds a message and returns ``response`` through the
    middleware stack; returns the response and the request."""
    headers = {"HX-Request": "true"} if htmx else {}
    request = RequestFactory().post("/", headers=headers)

    def view(request):
        messages.success(request, "Saved.")
        return response

    stack = SessionMiddleware(
        MessageMiddleware(HtmxMiddleware(HtmxMessagesMiddleware(view)))
    )
    return stack(request), request


@pytest.mark.django_db
class TestHtmxMessagesMiddleware:
    def test_htmx_html_response_gets_the_messages_as_toasts(self) -> None:
        response, request = run(HttpResponse("<p>card</p>"))

        assert response.content.startswith(b"<p>card</p>")
        assert OOB in response.content
        assert get_messages(request).used

    def test_empty_htmx_response_gets_them_too(self) -> None:
        response, _ = run(HttpResponse())

        assert OOB in response.content

    @pytest.mark.parametrize(
        "response",
        [
            HttpResponseRedirect("/next"),
            JsonResponse({}),
            HttpResponse(headers={"HX-Redirect": "/next"}),
        ],
        ids=["redirect", "json", "hx-redirect"],
    )
    def test_messages_wait_for_the_next_page(self, response) -> None:
        response, request = run(response)

        assert OOB not in response.content
        assert not get_messages(request).used

    def test_normal_request_is_left_alone(self) -> None:
        response, request = run(HttpResponse("<p>page</p>"), htmx=False)

        assert response.content == b"<p>page</p>"
        assert response.status_code == HTTPStatus.OK
        assert not get_messages(request).used
