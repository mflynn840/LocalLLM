"""Tests for registration throttling and LiteLLM account provisioning."""

from __future__ import annotations

import io
import json
import unittest
import urllib.error
from collections import deque
from types import SimpleNamespace
from unittest.mock import patch

from tests.support import load_repo_module


portal = load_repo_module("model_portal_tests", "services", "model-portal", "app.py")


class ModelPortalTests(unittest.TestCase):
    def test_limited_expires_old_attempts_and_caps_recent_requests(self):
        ip = "test-limit-expiry"
        portal.attempts.pop(ip, None)
        clock = [1000.0]
        with patch.object(portal.time, "monotonic", side_effect=lambda: clock[0]):
            for _ in range(8):
                self.assertFalse(portal.limited(ip))
            self.assertTrue(portal.limited(ip))
            clock[0] += 601
            self.assertFalse(portal.limited(ip))
        self.assertEqual(len(portal.attempts[ip]), 1)
        portal.attempts.pop(ip, None)

    def test_litellm_post_sends_authorized_json_and_maps_errors(self):
        response = io.BytesIO(b'{"user_id":"created"}')
        with patch.dict(portal.os.environ, {"LITELLM_INTERNAL_URL": "http://gateway/", "LITELLM_MASTER_KEY": "private"}), \
             patch.object(portal.urllib.request, "urlopen", return_value=response) as urlopen:
            result = portal.litellm_post("/user/new", {"role": "internal"})
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "http://gateway/user/new")
        self.assertEqual(request.get_header("Authorization"), "Bearer private")
        self.assertEqual(json.loads(request.data), {"role": "internal"})
        self.assertEqual(result, {"user_id": "created"})

        for code, expected in ((409, 409), (500, 503)):
            error = urllib.error.HTTPError("url", code, "failed", {}, None)
            with patch.dict(portal.os.environ, {"LITELLM_INTERNAL_URL": "http://gateway", "LITELLM_MASTER_KEY": "secret"}), \
                 patch.object(portal.urllib.request, "urlopen", side_effect=error), \
                 self.subTest(code=code), self.assertRaises(portal.HTTPException) as raised:
                portal.litellm_post("/user/new", {})
            self.assertEqual(raised.exception.status_code, expected)
        for error in (urllib.error.URLError("offline"), TimeoutError("timed out")):
            with patch.dict(portal.os.environ, {"LITELLM_INTERNAL_URL": "http://gateway", "LITELLM_MASTER_KEY": "secret"}), \
                 patch.object(portal.urllib.request, "urlopen", side_effect=error), self.assertRaises(portal.HTTPException) as raised:
                portal.litellm_post("/user/new", {})
            self.assertEqual(raised.exception.status_code, 503)

    def test_ensure_invitation_principal_accepts_existing_and_creates_missing(self):
        with patch.dict(portal.os.environ, {"LITELLM_INTERNAL_URL": "http://gateway/", "LITELLM_MASTER_KEY": "secret"}), \
             patch.object(portal.urllib.request, "urlopen", return_value=io.BytesIO(b"{}")):
            portal.ensure_invitation_principal()

        missing = urllib.error.HTTPError("url", 404, "missing", {}, None)
        with patch.dict(portal.os.environ, {"LITELLM_INTERNAL_URL": "http://gateway", "LITELLM_MASTER_KEY": "secret"}), \
             patch.object(portal.urllib.request, "urlopen", side_effect=missing), \
             patch.object(portal, "litellm_post", return_value={"user_id": "default_user_id"}) as post:
            portal.ensure_invitation_principal()
        post.assert_called_once_with("/user/new", {
            "user_id": "default_user_id", "user_role": "proxy_admin", "auto_create_key": False,
        })

        with patch.dict(portal.os.environ, {"LITELLM_INTERNAL_URL": "http://gateway", "LITELLM_MASTER_KEY": "secret"}), \
             patch.object(portal.urllib.request, "urlopen", side_effect=[
                 urllib.error.HTTPError("url", 401, "unauthorized", {}, None), io.BytesIO(b"{}")
             ]), patch.object(portal.time, "sleep") as sleep:
            portal.ensure_invitation_principal()
        sleep.assert_called_once_with(2)

    def test_ensure_invitation_principal_retries_conflicts_and_fails_after_readiness_budget(self):
        missing = urllib.error.HTTPError("url", 404, "missing", {}, None)
        ready = io.BytesIO(b"{}")
        with patch.dict(portal.os.environ, {"LITELLM_INTERNAL_URL": "http://gateway", "LITELLM_MASTER_KEY": "secret"}), \
             patch.object(portal.urllib.request, "urlopen", side_effect=[missing, ready]), \
             patch.object(portal, "litellm_post", side_effect=[portal.HTTPException(409)]), \
             patch.object(portal.time, "sleep") as sleep:
            portal.ensure_invitation_principal()
        sleep.assert_not_called()

        transient = urllib.error.URLError("offline")
        with patch.dict(portal.os.environ, {"LITELLM_INTERNAL_URL": "http://gateway", "LITELLM_MASTER_KEY": "secret"}), \
             patch.object(portal.urllib.request, "urlopen", side_effect=transient), \
             patch.object(portal.time, "sleep") as sleep, self.assertRaisesRegex(RuntimeError, "did not become ready"):
            portal.ensure_invitation_principal()
        self.assertEqual(sleep.call_count, 29)

        unexpected = urllib.error.HTTPError("url", 418, "unexpected", {}, None)
        with patch.dict(portal.os.environ, {"LITELLM_INTERNAL_URL": "http://gateway", "LITELLM_MASTER_KEY": "secret"}), \
             patch.object(portal.urllib.request, "urlopen", side_effect=unexpected), \
             self.assertRaisesRegex(RuntimeError, "Could not initialize"):
            portal.ensure_invitation_principal()

        with patch.dict(portal.os.environ, {"LITELLM_INTERNAL_URL": "http://gateway", "LITELLM_MASTER_KEY": "secret"}), \
             patch.object(portal.urllib.request, "urlopen", side_effect=missing), \
             patch.object(portal, "litellm_post", side_effect=portal.HTTPException(503)), \
             self.assertRaises(portal.HTTPException):
            portal.ensure_invitation_principal()

    def test_registration_page_health_and_signup_error_paths(self):
        self.assertIn("Registration code", portal.register_page())
        self.assertEqual(portal.health(), {"status": "ok"})
        with patch.object(portal, "ensure_invitation_principal") as initialize:
            portal.initialize_litellm()
        initialize.assert_called_once_with()
        request = SimpleNamespace(client=None)
        with self.assertRaises(portal.HTTPException) as invalid_email:
            portal.register(request, "not-an-email", "code")
        self.assertEqual(invalid_email.exception.status_code, 400)

        request = SimpleNamespace(client=SimpleNamespace(host="portal-wrong-code"))
        with patch.dict(portal.os.environ, {"MODEL_SIGNUP_CODE": "correct"}), self.assertRaises(portal.HTTPException) as wrong_code:
            portal.register(request, "user@example.com", "wrong")
        self.assertEqual(wrong_code.exception.status_code, 403)

        ip = "portal-rate-limited"
        portal.attempts[ip] = deque([portal.time.monotonic()] * 8)
        with self.assertRaises(portal.HTTPException) as limited:
            portal.register(SimpleNamespace(client=SimpleNamespace(host=ip)), "user@example.com", "correct")
        self.assertEqual(limited.exception.status_code, 429)
        portal.attempts.pop(ip, None)

    def test_forwarded_address_is_trusted_only_from_the_ingress_peer(self):
        proxied = SimpleNamespace(
            client=SimpleNamespace(host="10.0.0.5"),
            headers={"x-real-ip": "192.0.2.25"},
        )
        direct = SimpleNamespace(
            client=SimpleNamespace(host="10.0.0.9"),
            headers={"x-real-ip": "192.0.2.99"},
        )
        with patch.object(portal, "trusted_proxy_addresses", return_value={"10.0.0.5"}):
            self.assertEqual(portal.registration_client_ip(proxied), "192.0.2.25")
            self.assertEqual(portal.registration_client_ip(direct), "10.0.0.9")

    def test_proxy_clients_have_separate_rate_limits_and_expired_buckets_are_pruned(self):
        portal.attempts.pop("192.0.2.30", None)
        portal.attempts.pop("192.0.2.31", None)
        portal.attempts["expired-rate-limit-bucket"] = deque([1.0])
        now = [1000.0]
        with patch.object(portal, "trusted_proxy_addresses", return_value={"10.0.0.5"}), \
             patch.object(portal, "last_bucket_prune", 0.0), \
             patch.object(portal.time, "monotonic", side_effect=lambda: now[0]), \
             patch.dict(portal.os.environ, {"MODEL_SIGNUP_CODE": "correct"}):
            for address in ("192.0.2.30", "192.0.2.31"):
                request = SimpleNamespace(
                    client=SimpleNamespace(host="10.0.0.5"),
                    headers={"x-real-ip": address},
                )
                for _ in range(8):
                    with self.assertRaises(portal.HTTPException) as wrong_code:
                        portal.register(request, "user@example.com", "wrong")
                    self.assertEqual(wrong_code.exception.status_code, 403)
                if address.endswith("30"):
                    with self.assertRaises(portal.HTTPException) as limited:
                        portal.register(request, "user@example.com", "wrong")
                    self.assertEqual(limited.exception.status_code, 429)
            self.assertNotIn("expired-rate-limit-bucket", portal.attempts)
        portal.attempts.pop("192.0.2.30", None)
        portal.attempts.pop("192.0.2.31", None)

    def test_registration_creates_user_invitation_and_redirects_to_public_base(self):
        request = SimpleNamespace(client=SimpleNamespace(host="portal-success"))
        responses = [{"user_id": "user-1"}, {"id": "invite-2"}]
        with patch.dict(portal.os.environ, {
            "MODEL_SIGNUP_CODE": "access", "BACKEND_PUBLIC_URL": "https://backend.example/",
        }), patch.object(portal, "litellm_post", side_effect=responses) as post:
            response = portal.register(request, " User@Example.COM ", "access")
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "https://backend.example/ui/onboarding?id=invite-2")
        self.assertEqual(post.call_args_list[0].args[1]["user_email"], "user@example.com")
        self.assertEqual(post.call_args_list[1].args[1], {"user_id": "user-1"})


if __name__ == "__main__":
    unittest.main()
