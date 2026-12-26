import subprocess
import pytest
import pytest_asyncio
from xprocess import ProcessStarter
from murdock.murdock import Murdock
from murdock.database import Database
from unittest import mock

from prometheus_client import REGISTRY


@pytest.fixture
def mongodb(xprocess):
    class Starter(ProcessStarter):
        pattern = "Waiting for connections"
        args = ["docker", "run", "--rm", "-p", "27017:27017", "mongo:4.4"]
        terminate_on_interrupt = True
        timeout = 10

    xprocess.ensure("mongo", Starter)
    yield
    xprocess.getinfo("mongo").terminate()


@pytest.fixture
def postgresql(xprocess):
    class Starter(ProcessStarter):
        pattern = ".*PostgreSQL init process complete; ready for start up.*"
        args = [
            "docker",
            "run",
            "--rm",
            "--name",
            "murdock-test-postgresql",
            "-e",
            "POSTGRES_PASSWORD=hunter2",
            "-e",
            "POSTGRES_USER=murdock",
            "-p",
            "5432:5432",
            "postgres:13",
        ]
        terminate_on_interrupt = True
        timeout = 10

        def startup_check(self):
            # The server restarts when the init process is complete
            command = ["docker", "exec", "murdock-test-postgresql", "pg_isready"]
            return subprocess.run(command, capture_output=True).returncode == 0

    xprocess.ensure("postgres", Starter)
    yield
    xprocess.getinfo("postgres").terminate()


# Flush the prometheus collector registry after tests
@pytest.fixture
def clear_prometheus_registry():
    collectors = list(REGISTRY._collector_to_names.keys())
    for collector in collectors:
        REGISTRY.unregister(collector)


@pytest_asyncio.fixture(params=["postgresql", "mongodb"])
async def murdock(request, clear_prometheus_registry):
    args = {}
    marker = request.node.get_closest_marker("murdock_args")
    if marker is not None:
        args = marker.args[0]
    # request the relevant database to be started
    request.getfixturevalue(request.param)
    murdock = Murdock(database_type=request.param, **args)
    yield murdock
    await murdock.shutdown()


@pytest.fixture
def murdock_mockdb(request, clear_prometheus_registry):
    args = {}
    marker = request.node.get_closest_marker("murdock_args")
    if marker is not None:
        args = marker.args[0]
    murdock = Murdock(**args)
    mock_db = mock.Mock(spec=Database)
    murdock.db = mock_db
    return murdock
