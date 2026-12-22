# cheat13 for macOS

This branch runs from Terminal on macOS 14 or later with Python 3.14.
For Windows, use the main branch.

## Setup

Run these commands in the repository directory on the macos branch.

```sh
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover
```

Set OPENAI_API_KEY in the environment or copy .env.example to .env and
edit the copy. Keep the key private. The configured model requires API access
and billing. Each successful submission may incur charges.

## Run

```sh
.venv/bin/python main.py
```

Keep Terminal open. The menu bar indicator shows readiness (blue), processing
(orange), success (green) or an error (red). Click it for details or choose
**Выход** to quit.

**Control + Option + S sends every display to OpenAI.** Close private windows
and hide sensitive notifications first. When macOS requests screen recording
access, grant it to the indicated launcher in System Settings → Privacy &
Security → Screen & System Audio Recording. Restart the launcher and the
program before trying again. A permission failure sends no image.

The program combines displays horizontally in memory. It writes `...` to
answer.txt, then replaces it with the result or `Ошибка`. Set append_answers
to true in config.json to keep previous answers. Restart after editing.
See [settings and acceptance checks](SPECIFICATION.md) for hotkey syntax
and manual tests. The automated tests do not send images or call OpenAI.
