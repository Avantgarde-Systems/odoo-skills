# Signed webhooks in and out: a tested module

Run green on Odoo 17, 19 and 20 (9 tests). Mutation testing (`odoo-test-writer`) caught 19 of 22 mutants; the 3
survivors change `sort_keys`, the timeout value and the length of the stored error text.

Odoo 20: `security/ir.access.csv` instead of `ir.model.access.csv`:

```csv
id,name,model_id,group_id/id,operation,domain
access_demo_hook_event,demo.hook.event admin,demo.hook.event,base.group_system,crud,
access_demo_hook_outbox,demo.hook.outbox admin,demo.hook.outbox,base.group_system,crud,
```

## `models/hook.py`

```python
import hashlib
import hmac
import json
import logging
from datetime import timedelta

import requests

from odoo import fields, models
from odoo.modules import module

_logger = logging.getLogger(__name__)

SECRET_PARAM = "demo_hook.secret"
MAX_ATTEMPTS = 5


def get_param(env, key):
    """System parameter as text: Odoo 20 replaced get_param with typed getters."""
    params = env["ir.config_parameter"].sudo()
    getter = getattr(params, "get_str", None) or params.get_param
    return getter(key) or ""


def signature(secret, body):
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class DemoHookEvent(models.Model):
    _name = "demo.hook.event"
    _description = "Received webhook event"
    _order = "id desc"

    name = fields.Char(required=True)
    payload = fields.Text()


class DemoHookOutbox(models.Model):
    _name = "demo.hook.outbox"
    _description = "Webhook to send"
    _order = "id"

    url = fields.Char(required=True)
    body = fields.Text(required=True)
    state = fields.Selection([("pending", "Pending"), ("done", "Sent"), ("failed", "Failed")],
                             default="pending", required=True, index=True)
    attempts = fields.Integer()
    next_try = fields.Datetime(default=fields.Datetime.now, index=True)
    last_error = fields.Char()

    def _enqueue(self, url, payload):
        """Queue a call; it goes out after the transaction commits, from the cron."""
        record = self.sudo().create({"url": url, "body": json.dumps(payload, sort_keys=True, default=str)})
        self.env.ref("demo_hook.cron_send_outbox")._trigger()
        return record

    def _cron_send(self, limit=50):
        due = self.search([("state", "=", "pending"), ("next_try", "<=", fields.Datetime.now())], limit=limit)
        secret = get_param(self.env, SECRET_PARAM)
        for item in due:
            item._send(secret)
            if not module.current_test:
                self.env.cr.commit()  # keep what was sent even if a later item breaks the cron

    def _send(self, secret):
        body = self.body.encode()
        headers = {"Content-Type": "application/json", "X-Signature": signature(secret, body)}
        try:
            response = requests.post(self.url, data=body, headers=headers, timeout=20)  # one number: the test request blocker compares it with < 10
            response.raise_for_status()
        except requests.exceptions.RequestException as exc:
            attempts = self.attempts + 1
            _logger.warning("Webhook %s to %s failed (attempt %s): %s", self.id, self.url, attempts, exc)
            self.write({
                "attempts": attempts,
                "last_error": str(exc)[:200],
                "state": "failed" if attempts >= MAX_ATTEMPTS else "pending",
                "next_try": fields.Datetime.now() + timedelta(minutes=2 ** attempts),
            })
            return False
        self.write({"state": "done", "attempts": self.attempts + 1, "last_error": False})
        return True
```

## `controllers/main.py`

```python
import hmac
import json

from odoo import http
from odoo.http import request

from ..models.hook import SECRET_PARAM, get_param, signature


class DemoHookController(http.Controller):
    # auth="none": no session, no user; readonly=False: on 18+ auth="none" routes default to a read-only
    # cursor, and a write there is retried on a new cursor after a warning (the handler runs twice).
    @http.route("/demo_hook/in", type="http", auth="none", methods=["POST"], csrf=False,
                save_session=False, readonly=False)
    def receive(self):
        body = request.httprequest.get_data()
        secret = get_param(request.env, SECRET_PARAM)
        given = request.httprequest.headers.get("X-Signature", "")
        # Compare bytes: compare_digest raises TypeError on str with non-ASCII characters.
        if not secret or not hmac.compare_digest(given.encode(), signature(secret, body).encode()):
            return request.make_json_response({"error": "bad signature"}, status=403)
        try:
            data = json.loads(body)
        except ValueError:
            return request.make_json_response({"error": "body is not JSON"}, status=400)
        event = request.env["demo.hook.event"].sudo().create({
            "name": str(data.get("event") or "unknown"), "payload": body.decode()})
        return request.make_json_response({"id": event.id})
```

## `data/cron.xml`

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo noupdate="1">
    <record id="cron_send_outbox" model="ir.cron">
        <field name="name">Demo Hook: send queued webhooks</field>
        <field name="model_id" ref="model_demo_hook_outbox"/>
        <field name="state">code</field>
        <field name="code">model._cron_send()</field>
        <field name="interval_number">5</field>
        <field name="interval_type">minutes</field>
    </record>
</odoo>
```

## `tests/test_hook.py`

```python
import json
from unittest.mock import patch

import requests

from odoo import fields
from odoo.tests import HttpCase, TransactionCase, tagged

from ..models.hook import SECRET_PARAM, signature

SECRET = "test-secret"


def set_param(env, key, value):
    params = env["ir.config_parameter"].sudo()
    (getattr(params, "set_str", None) or params.set_param)(key, value)


class FakeResponse:
    def __init__(self, status):
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(f"{self.status_code} Server Error")


class TestOutbox(TransactionCase):
    def setUp(self):
        super().setUp()
        set_param(self.env, SECRET_PARAM, SECRET)
        self.Outbox = self.env["demo.hook.outbox"]

    def test_sent_signed(self):
        item = self.Outbox._enqueue("https://hooks.example.com/in", {"event": "order.paid", "id": 7})
        with patch("odoo.addons.demo_hook.models.hook.requests.post", return_value=FakeResponse(200)) as post:
            self.Outbox._cron_send()
        self.assertEqual(item.state, "done")
        url = post.call_args.args[0]
        kwargs = post.call_args.kwargs
        self.assertEqual(url, "https://hooks.example.com/in")
        self.assertEqual(kwargs["headers"]["X-Signature"], signature(SECRET, kwargs["data"]))
        self.assertEqual(json.loads(kwargs["data"]), {"event": "order.paid", "id": 7})
        self.assertTrue(kwargs["timeout"])

    def test_retry_then_give_up(self):
        item = self.Outbox._enqueue("https://hooks.example.com/in", {"event": "x"})
        with patch("odoo.addons.demo_hook.models.hook.requests.post", return_value=FakeResponse(500)):
            item._send(SECRET)
            self.assertEqual((item.state, item.attempts), ("pending", 1))
            self.assertGreater(item.next_try, item.create_date)
            for _attempt in range(4):
                item._send(SECRET)
        self.assertEqual((item.state, item.attempts), ("failed", 5))
        self.assertIn("500", item.last_error)

    def test_failure_then_success(self):
        item = self.Outbox._enqueue("https://hooks.example.com/in", {"event": "x"})
        post = "odoo.addons.demo_hook.models.hook.requests.post"
        with patch(post, return_value=FakeResponse(503)):
            before = fields.Datetime.now()
            self.assertFalse(item._send(SECRET))
        # first retry after 2 minutes
        self.assertAlmostEqual((item.next_try - before).total_seconds(), 120, delta=5)
        with patch(post, return_value=FakeResponse(200)):
            self.assertTrue(item._send(SECRET))
        self.assertEqual((item.state, item.attempts, item.last_error), ("done", 2, False))

    def test_not_due_is_not_sent(self):
        item = self.Outbox._enqueue("https://hooks.example.com/in", {"event": "x"})
        item.next_try = "2999-01-01 00:00:00"
        with patch("odoo.addons.demo_hook.models.hook.requests.post") as post:
            self.Outbox._cron_send()
        post.assert_not_called()

    def test_unmocked_call_is_blocked_in_tests(self):
        # Odoo tests refuse real HTTP calls to other hosts; the module treats it as a failed attempt.
        item = self.Outbox._enqueue("https://hooks.example.com/in", {"event": "x"})
        self.assertFalse(item._send(SECRET))
        self.assertIn("verboten", item.last_error)


@tagged("post_install", "-at_install")
class TestInbound(HttpCase):
    def setUp(self):
        super().setUp()
        set_param(self.env, SECRET_PARAM, SECRET)

    def _post(self, body, sig):
        return self.url_open("/demo_hook/in", data=body, headers={"X-Signature": sig,
                                                                   "Content-Type": "application/json"})

    def test_signed_call_creates_event(self):
        body = json.dumps({"event": "invoice.paid"}).encode()
        response = self._post(body, signature(SECRET, body))
        self.assertEqual(response.status_code, 200, response.text)
        event = self.env["demo.hook.event"].browse(response.json()["id"])
        self.assertEqual(event.name, "invoice.paid")

    def test_bad_signature_refused(self):
        body = json.dumps({"event": "invoice.paid"}).encode()
        response = self._post(body, signature("wrong", body))
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.env["demo.hook.event"].search([]))

    def test_non_ascii_signature_refused(self):
        body = json.dumps({"event": "invoice.paid"}).encode()
        self.assertEqual(self._post(body, "\u00e9" * 64).status_code, 403)

    def test_not_json_refused(self):
        body = b"not json"
        self.assertEqual(self._post(body, signature(SECRET, body)).status_code, 400)
```
