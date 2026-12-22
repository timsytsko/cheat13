# Architecture

The macOS application uses the [OpenAI Responses API](https://developers.openai.com/api/docs/guides/images-vision/) directly through Python's HTTPS client. OpenAI is the only provider.

## Module boundaries

| Module | Responsibility |
| --- | --- |
| `main.py` | Coordinate startup, one active request, result writing and shutdown. |
| `config.py` | Validate settings, resolve the output path relative to the configuration file and load `OPENAI_API_KEY` from the adjacent `.env` into the process environment if needed. |
| `tray.py` | Identify the cloud service and show readiness, progress and errors through a visible macOS menu bar item. Provide an exit action. |
| `hotkeys.py` | Register the configured shortcut with Carbon and release it on exit. |
| `screenshot.py` | Capture each display with ScreenCaptureKit and combine frames horizontally with Pillow and return PNG bytes in memory. |
| `providers/base.py` | Define the analysis contract. Accept PNG bytes and request settings. Return completed text or report a failure. |
| `providers/openai_api.py` | Authenticate from the environment, submit the image and instructions, and validate the response. Own all OpenAI-specific request and error handling. |
| `tests/` | Check settings, macOS adapter behavior, PNG encoding, request and response handling, file replacement and shutdown using `unittest`. |

## Request lifecycle

1. The coordinator starts the tray, validates configuration and checks the API key before registering the shortcut. The tray tooltip and menu identify all displays and OpenAI. Status changes use the icon and tooltip without pop-ups.
2. The coordinator keeps the previous file contents in memory for cancellation and writes `...` before starting one worker. In append mode it builds both the pending and final file from that same snapshot, starting the new entry on its own line. If the initial write fails, no capture occurs. Additional presses are ignored while a request is pending.
3. The worker captures all monitors in one PNG and passes it to the provider with the model, reasoning effort, language and timeout.
4. The provider sends one independent HTTPS request to `POST https://api.openai.com/v1/responses`. It includes the instructions as `input_text`, an in-memory PNG data URL as `input_image`, and the configured `reasoning.effort`. It sets `store` to `false` and sends no conversation history.
5. A completed response with nonempty text replaces `...` with the UTF-8 answer. On failure the coordinator tries to write `Ошибка`. Each update uses a temporary file in the same directory and an atomic replacement. The provider never receives the output path.
6. On success or failure the worker releases image buffers and the tray reports the outcome, including any file errors. The application does not automatically retry billable requests or substitute another model.

The main thread creates the menu bar item, registers one Carbon hotkey and runs the AppKit event loop. Key release resets repeat suppression. Worker status changes are dispatched to the main thread through PyObjC. A background worker handles capture, inference and publication. The coordinator lock protects the pending request and serializes publication with shutdown. Capture and inference run outside this lock. Shutdown disarms the shortcut without waiting for an API response. If the pending marker is still present, shutdown restores the previous file or removes the marker file if no file existed. Results that arrive after shutdown are discarded.

## Data boundaries

Full desktop images may include unrelated windows and notifications. The application keeps image bytes in memory and sends them to OpenAI for processing. The only persistent application output is the answer file. Exclude API keys, image data, authorization headers and raw request and response bodies from logs and error messages. Server-side handling follows [OpenAI API data controls](https://developers.openai.com/api/docs/guides/your-data/).
