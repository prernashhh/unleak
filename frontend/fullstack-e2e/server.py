"""Test-only entry point: the real application with mail recorded instead of sent.

Never part of the application package. It serves an outbox that exposes verification links,
so it runs only against the disposable database in compose.yaml.
"""

from time import time
from urllib.parse import parse_qs

import httpx2
from joserfc import jwt
from joserfc.jwk import RSAKey

from app.api import google
from app.main import app


settings = app.state.settings
if (settings.google_client_id != "synthetic-client"
        or not settings.database_url.endswith("/sieve_auth_test")
        or settings.external_forwarding_enabled):
    raise RuntimeError("Disposable authentication stack required")

signing_key = RSAKey.generate_key(2048, parameters={"kid": "browser"})
real_client = google.oauth_client


def exchange(request):
    if str(request.url) == google.KEYS:
        return httpx2.Response(200, json={"keys": [signing_key.as_dict(private=False)]})
    if str(request.url) != google.TOKEN or request.method != "POST":
        raise RuntimeError("Unexpected OAuth request")
    # The offline browser passes the authorization nonce as its synthetic code.
    nonce = parse_qs(request.content.decode())["code"][0]
    now = int(time())
    token = jwt.encode({"alg": "RS256", "kid": "browser"}, {
        "iss": "https://accounts.google.com", "aud": "synthetic-client",
        "iat": now, "exp": now + 300, "nonce": nonce, "sub": "browser-member",
        "email": "google@example.test", "email_verified": True,
    }, signing_key)
    return httpx2.Response(200, json={
        "access_token": "synthetic", "token_type": "Bearer", "id_token": token,
    })


google.oauth_client = lambda config: real_client(config, transport=httpx2.MockTransport(exchange))


class Outbox:
    def __init__(self):
        self.messages = []

    def send(self, to, subject, text):
        self.messages.append({"to": to, "subject": subject, "text": text})


outbox = Outbox()
app.state.mailer = outbox


@app.get("/__test__/outbox")
def read_outbox():
    return outbox.messages
