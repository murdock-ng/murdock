import json
import logging
from unittest import mock

import pytest

import aiosmtplib
from httpx import Response, ReadTimeout
from prometheus_client import REGISTRY

from ..config import MatrixNotifierSettings
from ..job import MurdockJob
from ..models import CommitModel, PullRequestInfo
from ..notify import Notifier, MailNotifier, MatrixNotifier

commit = CommitModel(
    sha="test_commit", tree="test_tree", message="test message", author="test_user"
)
prinfo = PullRequestInfo(
    title="test",
    number=123,
    merge_commit="test_merge_commit",
    user="test_user",
    url="test_url",
    base_repo="test_base_repo",
    base_branch="test_base_branch",
    base_commit="test_base_commit",
    base_full_name="test_base_full_name",
    mergeable=True,
    labels=["test"],
)


# Flush the prometheus collector registry between tests
@pytest.fixture(autouse=True)
def clear_prometheus_registry():
    collectors = list(REGISTRY._collector_to_names.keys())
    for collector in collectors:
        REGISTRY.unregister(collector)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "job,previous_state,new_state,matrix,mail",
    [
        pytest.param(
            MurdockJob(commit, pr=prinfo), "passed", "passed", True, False, id="pr_pp"
        ),
        pytest.param(
            MurdockJob(commit, pr=prinfo), "passed", "errored", True, False, id="pr_pe"
        ),
        pytest.param(
            MurdockJob(commit, pr=prinfo), "errored", "errored", True, False, id="pr_ee"
        ),
        pytest.param(
            MurdockJob(commit, pr=prinfo), "errored", "passed", True, False, id="pr_ep"
        ),
        pytest.param(
            MurdockJob(commit, ref="Commit 123"),
            "passed",
            "passed",
            True,
            False,
            id="commit_pp",
        ),
        pytest.param(
            MurdockJob(commit, ref="Commit 123"),
            "passed",
            "errored",
            True,
            False,
            id="commit_pe",
        ),
        pytest.param(
            MurdockJob(commit, ref="Commit 123"),
            "errored",
            "errored",
            True,
            False,
            id="commit_ee",
        ),
        pytest.param(
            MurdockJob(commit, ref="Commit 123"),
            "errored",
            "passed",
            True,
            False,
            id="commit_ep",
        ),
        pytest.param(
            MurdockJob(commit, ref="refs/heads/test"),
            "passed",
            "passed",
            False,
            False,
            id="branch_pp",
        ),
        pytest.param(
            MurdockJob(commit, ref="refs/heads/test"),
            "passed",
            "errored",
            True,
            True,
            id="branch_pe",
        ),
        pytest.param(
            MurdockJob(commit, ref="refs/heads/test"),
            "errored",
            "errored",
            True,
            True,
            id="branch_ee",
        ),
        pytest.param(
            MurdockJob(commit, ref="refs/heads/test"),
            "errored",
            "passed",
            True,
            True,
            id="branch_ep",
        ),
        pytest.param(
            MurdockJob(commit, ref="refs/tags/test"),
            "passed",
            "passed",
            False,
            False,
            id="tag_pp",
        ),
        pytest.param(
            MurdockJob(commit, ref="refs/tags/test"),
            "passed",
            "errored",
            True,
            True,
            id="tag_pe",
        ),
        pytest.param(
            MurdockJob(commit, ref="refs/tags/test"),
            "errored",
            "errored",
            True,
            True,
            id="tag_ee",
        ),
        pytest.param(
            MurdockJob(commit, ref="refs/tags/test"),
            "errored",
            "passed",
            True,
            True,
            id="tag_ep",
        ),
        pytest.param(
            MurdockJob(commit, ref="refs/test"),
            "errored",
            "errored",
            False,
            False,
            id="none_ee",
        ),
        pytest.param(
            MurdockJob(commit, ref="refs/heads/test"),
            None,
            "passed",
            True,
            True,
            id="branch_np",
        ),
        pytest.param(
            MurdockJob(commit, ref="refs/heads/test"),
            None,
            "errored",
            True,
            True,
            id="branch_ne",
        ),
        pytest.param(
            MurdockJob(commit, ref="refs/tags/test"),
            None,
            "passed",
            True,
            True,
            id="tag_np",
        ),
        pytest.param(
            MurdockJob(commit, ref="refs/tags/test"),
            None,
            "errored",
            True,
            True,
            id="tag_ne",
        ),
    ],
)
@mock.patch(
    "murdock.notify.MatrixNotifier._get_member_id", mock.AsyncMock(return_value=None)
)
@mock.patch("httpx.AsyncClient.post")
@mock.patch("aiosmtplib.send")
async def test_notify(
    mail_send,
    matrix_post,
    job,
    previous_state,
    new_state,
    matrix,
    mail,
    caplog,
    murdock,
):
    caplog.set_level(logging.DEBUG, logger="murdock")
    matrix_post.return_value = Response(200, text=json.dumps({"details": "ok"}))
    await murdock.init()
    notifier = Notifier()
    if previous_state is not None:
        job.state = previous_state
        await murdock.db.insert_job(job)
    job.state = new_state
    await notifier.notify(job, murdock.db)
    if matrix is True:
        matrix_post.assert_called_once()
        assert "Notification posted on Matrix room " in caplog.text
    else:
        matrix_post.assert_not_called()
        assert "Notification posted on Matrix room " not in caplog.text
    if mail is True:
        mail_send.assert_called_once()
    else:
        mail_send.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "token,headers",
    [
        pytest.param("my token", {"Authorization": "Bearer my token"}, id="token"),
        pytest.param("", {}, id="no_token"),
    ],
)
@pytest.mark.parametrize(
    "code,author,member_id",
    [
        pytest.param(200, "test_user", "@test:matrix.org", id="found"),
        pytest.param(200, "other_user", None, id="not_found"),
        pytest.param(401, "test_user", None, id="error"),
    ],
)
@mock.patch("httpx.AsyncClient.get")
@mock.patch("httpx.AsyncClient.post")
async def test_notify_matrix_requests(
    matrix_post, matrix_get, code, author, member_id, token, headers
):
    members = {"joined": {"@test:matrix.org": {"display_name": "test_user"}}}
    matrix_get.return_value = Response(code, text=json.dumps(members))
    matrix_post.return_value = Response(200, text=json.dumps({"details": "ok"}))
    matrix_notifier = MatrixNotifier()
    matrix_notifier.config = MatrixNotifierSettings(
        MURDOCK_NOTIFIER_MATRIX_ROOM="!room:matrix.org",
        MURDOCK_NOTIFIER_MATRIX_TOKEN=token,
    )
    job = MurdockJob(commit, pr=prinfo.model_copy(update={"user": author}))
    job.state = "passed"
    await matrix_notifier.notify(job)
    # The token must not be in the URLs, which are logged by httpx
    base_url = "https://matrix.org/_matrix/client/v3/rooms/%21room:matrix.org"
    matrix_get.assert_called_once_with(f"{base_url}/joined_members", headers=headers)
    assert matrix_post.call_args.args == (f"{base_url}/send/m.room.message",)
    assert matrix_post.call_args.kwargs["headers"] == headers
    content = json.loads(matrix_post.call_args.kwargs["content"])["formatted_body"]
    assert f"@{author}" in content
    assert (f"https://matrix.to/#/{member_id}" in content) is (member_id is not None)


@pytest.mark.asyncio
@mock.patch("httpx.AsyncClient.post")
async def test_notify_matrix_error(matrix_post, caplog):
    caplog.set_level(logging.DEBUG, logger="murdock")
    matrix_post.return_value = Response(401, text=json.dumps({"details": "error"}))
    job = MurdockJob(commit, ref="Commit 123")
    matrix_notifier = MatrixNotifier()
    await matrix_notifier.notify(job)
    matrix_post.assert_called_once()
    assert "Cannot send message to matrix room" in caplog.text


@pytest.mark.asyncio
@mock.patch("httpx.AsyncClient.post")
async def test_notify_matrix_timeout_error(matrix_post, caplog):
    caplog.set_level(logging.DEBUG, logger="murdock")
    matrix_post.side_effect = ReadTimeout("error")
    job = MurdockJob(commit, ref="Commit 123")
    matrix_notifier = MatrixNotifier()
    await matrix_notifier.notify(job)
    matrix_post.assert_called_once()
    assert "Failed to post on Matrix room" in caplog.text


@pytest.mark.asyncio
@mock.patch("aiosmtplib.send")
@pytest.mark.parametrize(
    "side_effect",
    [
        aiosmtplib.errors.SMTPAuthenticationError(530, "error"),
        aiosmtplib.errors.SMTPConnectError("error"),
        aiosmtplib.errors.SMTPTimeoutError("error"),
        aiosmtplib.errors.SMTPServerDisconnected("error"),
    ],
)
async def test_notify_email_error(mail_send, side_effect, caplog):
    caplog.set_level(logging.DEBUG, logger="murdock")
    mail_send.side_effect = side_effect
    job = MurdockJob(commit, ref="Commit 123")
    mail_notifier = MailNotifier()
    await mail_notifier.notify(job)
    mail_send.assert_called_once()
    assert "Cannot send email" in caplog.text
