# OpenAI API specification

The application reads `config.json` next to `main.py` at startup. Omitted fields use the defaults below. Unknown fields and invalid values prevent shortcut registration.

## Settings

| Key | Default | Meaning |
| --- | --- | --- |
| `hotkey` | `ctrl+alt+s` | User action that requests one capture. |
| `provider` | `openai` | The only supported service is the OpenAI Responses API. |
| `model` | `gpt-6-luna` | OpenAI model ID for image analysis. |
| `reasoning_effort` | `medium` | Requested reasoning effort for the selected model. The supplied configuration sets it to `high`. |
| `output_path` | `answer.txt` | Absolute file path or a path relative to the configuration file. |
| `append_answers` | `false` | Boolean. Start each result on a new line and keep earlier results. The supplied configuration leaves this disabled. |
| `timeout` | `120` | Positive integer limit in seconds for the model request. |
| `save_screenshots` | `false` | Must remain false in this version. |
| `language` | `ru` | Requested response language. |

Use one or more distinct modifiers (`ctrl`, `alt`, `shift`, `cmd`) followed by A–Z, 0–9 or F1–F20 using US physical key positions. Use alt for Option and cmd for Command. Separate keys with `+`. Some combinations are reserved or already in use. The reasoning effort must be one of `none`, `low`, `medium`, `high`, `xhigh` or `max`. The chosen model must support it. The timeout must fit the platform's threading timeout limit.

The output path must name a file distinct from `config.json` and the local `.env`. The application does not create missing directories. Changes take effect after restart.

## Expected behavior

- Use a nonblank `OPENAI_API_KEY` from the process environment first. Otherwise, read one `OPENAI_API_KEY=value` line from the UTF-8 `.env` beside `config.json`. Matching single or double quotes are optional. Ignore unrelated entries. A missing, empty, malformed or duplicate key in the fallback file prevents startup of the shortcut. Keep credentials out of JSON and error messages.
- Identify OpenAI as the destination before enabling capture. Only an explicit user request sends an image. Combine all available displays into one horizontal image ordered by desktop coordinates. If screen recording access is missing, request permission and fail the current capture before contacting OpenAI.
- Request only the final answer in the format required by the problem. Preserve leading zeros and the exact length of codes and digit sequences. Omit units unless required. If the task is unreadable, ask for a clearer view instead of guessing.
- Write `...` before capture, then replace it with the completed UTF-8 answer or `Ошибка` on request failure. Ignore repeated presses while busy.
- With `append_answers` enabled, preserve the existing contents and add a line break before `...` only if the file is nonempty and lacks a final line break. Replace only the new marker with the result. With the option disabled or omitted, replace the whole file.
- Show status and error details through the menu bar icon and tooltip without pop-up notifications. Startup errors leave the output untouched. If the initial file update fails, skip capture. A later write failure may leave `...` in the file.
- Do not save screenshots, send request history, automatically retry a failed request or change models. Treat refused, incomplete and empty responses as failures.

## Acceptance checks

| Scenario | Expected result |
| --- | --- |
| Readable practice problem with a known answer | Only the correct result in the requested format. |
| The required binary codeword is `01` | The answer file contains both digits, including the leading zero. |
| Two monitors with different scaling | All screen edges are present in one capture. |
| Shortcut held or pressed twice during inference | One request, one pending marker and one final update. |
| Append mode with a success, a failure and another success | Three new lines in order, with `Ошибка` on the second line and no leftover markers. |
| Blurred or incomplete problem | Response identifies the missing information. |
| Missing API key, invalid timeout or unsupported provider | Visible configuration error before capture. |
| Valid request | One image, the configured model and effort, and no prior conversation. |
| Invalid credentials, rate limit, timeout or service error | `Ошибка` in the file, error details in the menu bar and no automatic retry. |
| Refused, incomplete or empty response | `Ошибка` in the file and error details in the menu bar. |
| Output inaccessible before capture | Tray error, unchanged file and no API request. |
| Exit during processing | Shortcut released, pending marker rolled back and no late write. |
