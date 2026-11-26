import uuid
from concurrent.futures import ThreadPoolExecutor
from ipaddress import IPv6Address
from typing import Any
from unittest import skipUnless
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.test import RequestFactory, override_settings
from django.urls import reverse
from redis.exceptions import TimeoutError as RedisTimeoutError
from rest_framework import status

from coreapp.error import ScratchCreationLimitExceeded
from coreapp.kv import (
    _counter_key,
    consume_scratch_creation,
    get_redis_client,
    trusted_client_ip,
)
from coreapp.models.github import GitHubUser
from coreapp.models.profile import Profile
from coreapp.models.scratch import Scratch
from coreapp.tests.common import BaseTestCase


class ScratchCreationLimitTests(BaseTestCase):
    def test_redis_timeout_fails_open(self) -> None:
        self.client.credentials(HTTP_USER_AGENT="browser", HTTP_X_REAL_IP="192.0.2.1")
        with patch("coreapp.kv.get_redis_client") as get_client:
            get_client.return_value.eval.side_effect = RedisTimeoutError("timed out")
            self.create_nop_scratch()
            get_client.return_value.eval.assert_called_once()

    def test_missing_and_invalid_ip_skip_redis(self) -> None:
        with patch("coreapp.kv.get_redis_client") as get_client:
            self.create_nop_scratch()
            self.client.credentials(
                HTTP_USER_AGENT="browser",
                HTTP_X_REAL_IP="invalid",
                HTTP_X_FORWARDED_FOR="192.0.2.1",
            )
            self.create_nop_scratch()
            get_client.assert_not_called()

    def test_trusted_real_ip_is_normalised(self) -> None:
        request = RequestFactory().post(
            "/",
            HTTP_X_REAL_IP="2001:0db8:0:0:0:0:0:10",
            HTTP_X_FORWARDED_FOR="192.0.2.1",
        )
        self.assertEqual(trusted_client_ip(request), "2001:db8::10")


@skipUnless(settings.REDIS_URL, "Requires REDIS_URL")
@override_settings(
    SCRATCH_CREATE_ANONYMOUS_LIMIT=1,
    SCRATCH_CREATE_AUTHENTICATED_LIMIT=3,
    SCRATCH_CREATE_WINDOW_SECONDS=3600,
)
class RedisScratchCreationTests(BaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        client = get_redis_client()
        assert client is not None
        self.redis = client
        self.ip = str(IPv6Address(uuid.uuid4().int))
        self.key = _counter_key(self.ip)
        self.addCleanup(self.redis.delete, self.key)
        self.client.credentials(HTTP_USER_AGENT="browser", HTTP_X_REAL_IP=self.ip)

    def post_fork(self, parent: Scratch) -> Any:
        return self.client.post(
            reverse("scratch-fork", kwargs={"pk": parent.slug}), {}, format="json"
        )

    def test_create_and_fork_share_quota_across_login_and_logout(self) -> None:
        parent = self.create_nop_scratch()
        user = User.objects.create_user(username="fork-limit-user")
        Profile.objects.create(user=user)
        self.client.force_login(user)
        with patch("coreapp.views.scratch.ScratchViewSet.get_object") as get_object:
            response = self.post_fork(parent)
            get_object.assert_not_called()
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(response.json()["code"], "scratch_creation_limit_exceeded")
        self.assertGreater(int(response.headers["Retry-After"]), 0)
        self.assertEqual(response.headers["Cache-Control"], "no-store")

        GitHubUser.objects.create(user=user, github_id=12345678)
        self.assertEqual(self.post_fork(parent).status_code, status.HTTP_201_CREATED)
        self.client.post(reverse("current-user"), {}, format="json")
        self.assertEqual(
            self.post_fork(parent).status_code, status.HTTP_429_TOO_MANY_REQUESTS
        )
        self.client.force_login(user)
        self.assertEqual(self.post_fork(parent).status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            self.post_fork(parent).status_code, status.HTTP_429_TOO_MANY_REQUESTS
        )
        self.assertEqual(Scratch.objects.count(), 3)

    def test_anonymous_ips_have_independent_quotas(self) -> None:
        self.create_nop_scratch()
        other_ip = str(IPv6Address(uuid.uuid4().int))
        self.addCleanup(self.redis.delete, _counter_key(other_ip))
        self.client.credentials(HTTP_USER_AGENT="browser", HTTP_X_REAL_IP=other_ip)
        self.create_nop_scratch()
        self.assertEqual(self.redis.get(self.key), "1")
        self.assertEqual(self.redis.get(_counter_key(other_ip)), "1")

    def test_malformed_request_consumes_quota_before_parsing(self) -> None:
        url = reverse("scratch-list")
        response = self.client.generic(
            "POST", url, data="{", content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        response = self.client.generic(
            "POST", url, data="{", content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_concurrent_requests_keep_one_fixed_window(self) -> None:
        consume_scratch_creation(self.ip, 10)
        self.assertGreater(self.redis.ttl(self.key), 0)
        self.redis.expire(self.key, 60)
        deadline = self.redis.pexpiretime(self.key)

        def try_consume(_: int) -> bool:
            try:
                consume_scratch_creation(self.ip, 10)
                return True
            except ScratchCreationLimitExceeded:
                return False

        with ThreadPoolExecutor(max_workers=8) as executor:
            self.assertEqual(sum(executor.map(try_consume, range(24))), 9)
        self.assertEqual(self.redis.get(self.key), "10")
        self.assertEqual(self.redis.pexpiretime(self.key), deadline)

        self.redis.pexpire(self.key, 0)
        consume_scratch_creation(self.ip, 10)
        self.assertEqual(self.redis.get(self.key), "1")
