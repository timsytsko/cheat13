# cheat13 — установка и использование

## Требования

- Windows и Python 3.14.
- Подключение к интернету. (VPN)
- Ключ OpenAI API для проекта с подключённой оплатой и доступом к модели, указанной в [config.json](config.json).

## 1. Установите зависимости

Откройте PowerShell в папке проекта и выполните команды по порядку.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

## 2. Настройте ключ OpenAI API

Если в Windows уже задана переменная среды `OPENAI_API_KEY` с вашим ключом, пропустите этот шаг.

1. Если файла `.env` нет, скопируйте [`.env.example`](.env.example) в `.env` рядом с `config.json`.
2. В файле `.env` вставьте ключ после знака `=` в строке `OPENAI_API_KEY=`.
3. Сохраните файл в кодировке UTF-8.

Файл `.env` содержит ключ в открытом виде. Не передавайте его другим людям.

## 3. Запустите программу

Откройте PowerShell в папке проекта.

***
```powershell
Start-Process .\.venv\Scripts\pythonw.exe -ArgumentList "main.py"
```

В обоих случаях в трее появится значок монитора. Если его не видно, раскройте список скрытых значков. Синий цвет означает, что программа готова к работе.

Сочетание клавиш и путь к файлу с ответом можно изменить в [config.json](config.json) в полях `hotkey` и `output_path`. После изменения настроек перезапустите программу.

> **Answer history is enabled** in [config.json](config.json) with `"append_answers": true`. Each request adds a new line to `answer.txt`. The app replaces `...` on that line with the answer or `Ошибка`. Exiting during a request restores the previous file contents.
>
> To keep only the latest result, set `"append_answers": false` or remove the setting and restart the app. The next request will overwrite the file.

Чтобы закрыть программу, щёлкните правой кнопкой мыши по значку в области уведомлений и выберите **Выход**.
