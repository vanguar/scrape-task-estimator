# Scrape Task Estimator

Первый агент для оценки scraping-задач с фриланс-бирж.

## Что делает

Принимает:
- текст задачи
- ссылки на цели
- список полей
- формат выгрузки

Возвращает:
- уровень сложности
- score
- стек
- механики решения
- оценку времени
- оценку цены
- риски
- brief для второго агента

## Локальный запуск

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux / macOS

pip install -r requirements.txt

# Playwright требует отдельной установки браузера
python -m playwright install chromium
```

> **Windows:** если `pip install -r requirements.txt` падает с `OSError [WinError 2]`
> (`dotenv.exe → dotenv.exe.deleteme`), причина — системный Python без прав на запись
> в `C:\PythonXXX\Scripts\`. Решение: всегда работайте внутри venv (`.venv\Scripts\activate`
> перед `pip install`). Внутри venv pip пишет в локальную папку проекта — ошибки нет.

## Переменные окружения

Скопируйте `.env.example` → `.env` и заполните нужные значения.
Минимально необходим `OPENAI_API_KEY` (или совместимый ключ).

Прокси-ротация по умолчанию отключена. Чтобы включить:

```env
PROXY_ROTATION_ENABLED=true
PROXY_LIST=http://user:pass@proxy1:port||http://user:pass@proxy2:port
```

## Запуск тестов

```bash
# Быстрые тесты (без сети, ~10 с)
python -m pytest tests/ smoke_tests/test_proxy_rotation_smoke.py smoke_tests/test_amazon_routing_and_windows_browser.py -q

# Полная матрица сайтов (внешняя сеть, ~3 мин)
python -m pytest smoke_tests/test_site_tier_matrix.py -q
```

