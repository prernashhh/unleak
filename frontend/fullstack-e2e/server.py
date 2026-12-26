"""Test-only entry point: the real application with mail recorded instead of sent.

Never part of the application package. It serves an outbox that exposes verification links,
so it runs only against the disposable database in compose.yaml.
"""

from app.main import app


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
