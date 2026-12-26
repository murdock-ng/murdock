[![CI][ci-badge]][ci-link]
[![Coverage][coverage-badge]][coverage-link]

# Murdock

A simple continuous integration server written in Python.

## Features

- Highly configurable
- REST API compatible with OpenAPI
- Per-repo fine tuning via .murdock.yml
- Live status of CI jobs via websockets
- Can comment results on pull-request

And many more not listed here.

# Requirements

Murdock is fully written in Python (requires >= 3.11) and is based on the
[FastAPI](https://fastapi.tiangolo.com/) framework for the REST API.
In order to keep the history of completed jobs, they are stored in a
[MongoDB](https://www.mongodb.com/) database.

We recommend that you use
[Docker Compose](https://docs.docker.com/compose/) to
deploy Murdock on a server.

Murdock uses Webhook to interact with GitHub, so we recommend that you read
the [Github WebHook documentation](https://docs.github.com/en/developers/webhooks-and-events/webhooks/creating-webhooks).

# Deployment

A default Docker based deployment can be performed using `make`:

Build the React application:

```
$ make
```

This command will copy the provided [.env.example](.env.example) file to a
default .env so that it contains good defaults, then clone the
[murdock-html](https://github.com/murdock-ng/murdock-html) repository, build
the frontend web application and finally launch the Docker services (mongo
database, web frontend and Murdock API server).
Once deployed, by default, the UI is available at http://localhost:8000.

# Development

For local development, we recommend that you use a Python
[virtualenv](https://virtualenv.pypa.io/en/latest/).

Install Murdock and its dependencies:

```
$ python3 -m pip install -e .
```

Create a default `.env` file, then edit it to set the GitHub parameters:

```
$ make init-env
```

Create the directory where the results of the jobs are stored (see
`MURDOCK_WORK_DIR` in the `.env` file):

```
$ mkdir -p /tmp/murdock-data
```

Launch the MongoDB service:

```
$ docker compose up mongo-dev
```

Launch the Murdock application with:

```
$ ./murdock.py
```

Or via `uvicorn` server with the `--reload` option:

```
$ uvicorn murdock.main:app --reload --reload-dir murdock
```

The murdock application can be configured by setting environment variables:
- to the command line
- in a .env file (see [.env.example](.env.example) for a settings overview)
- in a `.env.local` and add `ENV_FILE=.env.local` to the command line. Again,
see the [.env.example](.env.example) as example.

The `.env` files can also be used as-is when deploying with Docker Compose using
the `--env-file <.env filename>` option.

To get a complete list of the configuration options, check the
[Murdock config code](murdock/config.py).

## Local setup with a GitHub repository

A fork or any other test repository can start jobs on a local Murdock:

1. In the `.env` file, set `GITHUB_REPO` to the name of the test repository
   (`<owner>/<name>`), `GITHUB_API_TOKEN` to a token that can set commit statuses
   and comment pull requests on this repository, and `GITHUB_WEBHOOK_SECRET` to
   any random string.
2. Start Murdock as described above. It listens on the port 8000.
3. Give GitHub an access to this port, for example with
   [ngrok](https://ngrok.com):

   ```
   $ ngrok http 8000
   ```

4. In the settings of the test repository, add a webhook with the
   `https://<ngrok host>/github/webhook` URL, the `application/json` content type,
   the secret of the first step and the "Pull requests" and "Pushes" events. The
   ngrok host can change each time ngrok is started, the webhook must then be
   updated.
5. Open a pull request on the test repository and set the "CI: ready for build"
   label (see `CI_READY_LABEL`) to start a job.

The jobs run the `run.sh` script of `MURDOCK_SCRIPTS_DIR`, a default one is
available in the [scripts](scripts) directory.

The web interface is in the
[murdock-html](https://github.com/murdock-ng/murdock-html) repository. Its
development server uses the API of `http://localhost:8000` by default. The "Login
with GitHub" button needs an
[OAuth app](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app)
whose callback URL is the address of the web interface. Set its ID and its secret
in `MURDOCK_GITHUB_APP_CLIENT_ID` and `MURDOCK_GITHUB_APP_CLIENT_SECRET`, and its
ID in the `REACT_APP_MURDOCK_GITHUP_APP_CLIENT_ID` variable of murdock-html.

# Testing

Unittests are available and performed using [pytest](https://pytest.org). They
use Docker to start the databases. The full test suite can be launched using
[Tox](https://tox.wiki):

Install Tox:

```
$ python3 -m pip install tox
```

Run the tests:

```
$ tox
```


[ci-badge]: https://github.com/murdock-ng/murdock/workflows/CI/badge.svg
[ci-link]: https://github.com/murdock-ng/murdock/actions?query=workflow%3ACI+branch%3Amain
[coverage-badge]: https://codecov.io/gh/murdock-ng/murdock/branch/main/graph/badge.svg?token=86RDZ29XKQ
[coverage-link]: https://codecov.io/gh/murdock-ng/murdock
