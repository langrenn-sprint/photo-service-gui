"""Resource module for login view."""

import logging
from http import HTTPStatus

import aiohttp_jinja2
from aiohttp import web
from aiohttp_session import new_session

from photo_service_gui.adapters import UserAdapter
from photo_service_gui.adapters.user_adapter import NOT_ACTIVATED

from .utils import (
    NO_ACCESS,
    check_login_open,
    error_text,
    has_photo_role,
)


class Login(web.View):

    """Class representing the main view."""

    async def get(self) -> web.Response:
        """Get route function that return the index page."""
        try:
            informasjon = self.request.rel_url.query["informasjon"]
        except Exception:
            informasjon = ""
        try:
            event_id = self.request.rel_url.query["event_id"]
        except Exception:
            event_id = ""
        try:
            action = self.request.rel_url.query["action"]
        except Exception:
            action = ""

        user = await check_login_open(self)

        event = {"name": "Administrasjon", "organiser": "Ikke valgt"}

        return await aiohttp_jinja2.render_template_async(
            "login.html",
            self.request,
            {
                "action": action,
                "lopsinfo": "Login",
                "event": event,
                "event_id": event_id,
                "informasjon": informasjon,
                "username": user["name"],
            },
        )

    async def post(self) -> web.Response:
        """Get route function that return the index page."""
        informasjon = ""
        result = 0
        logging.debug(f"Login: {self}")

        try:
            form = await self.request.post()
            try:
                event_id = self.request.rel_url.query["event_id"]
                logging.debug(f"Event: {event_id}")
            except Exception:
                event_id = ""
            try:
                action = self.request.rel_url.query["action"]
            except Exception:
                action = ""
            # Perform login
            if action == "login":
                session = await new_session(self.request)
                result = await UserAdapter().login(
                    str(form["username"]),
                    str(form["password"]),
                    session,
                )
                if result == HTTPStatus.OK and not has_photo_role(session):
                    session.invalidate()
                    informasjon = NO_ACCESS
                    result = HTTPStatus.FORBIDDEN
                elif result == HTTPStatus.OK:
                    informasjon = "Innlogget!"
                elif result == HTTPStatus.FORBIDDEN:
                    informasjon = NOT_ACTIVATED
                else:
                    informasjon = f"Innlogging feilet - {result}"

            event = {"name": "Langrenn", "organiser": "Ikke valgt"}
            if result != HTTPStatus.OK:
                return await aiohttp_jinja2.render_template_async(
                    "login.html",
                    self.request,
                    {
                        "lopsinfo": "Login resultat",
                        "event": event,
                        "event_id": event_id,
                        "informasjon": informasjon,
                    },
                )
        except Exception as e:
            logging.exception("Error")
            informasjon = f"Innlogging feilet. {error_text(e)}"
            result = HTTPStatus.INTERNAL_SERVER_ERROR
        raise web.HTTPSeeOther(location=f"/?informasjon={informasjon}")
