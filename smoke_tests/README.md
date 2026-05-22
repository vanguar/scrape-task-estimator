# Smoke tests

Этот набор тестов бьёт ровно в те три smoke-кейса, которые сейчас важны для ядра пайплайна:

- `books.toscrape.com` — HTML listing + detail enrichment + long-text quality gate
- `quotes.toscrape.com/js/` — JS-heavy кейс, где пайплайн должен дожимать до usable output
- `dummyjson.com/products` — API-first / API-capable кейс

## Что запускать

```bash
pytest smoke_tests/test_pipeline_smoke_external.py -m external -q -s
pytest smoke_tests/test_export_layer_smoke.py -q
```

## Что проверяют тесты

- пайплайн реально проходит evaluate -> explore -> build -> strategy -> run -> clean
- на каждом smoke-кейсе появляется ненулевой output
- books даёт description после detail enrichment
- dummyjson поднимает API-plan
- export layer v2 реально раскладывает `price` в `price_raw / price_currency / price_amount`

## Замечание

`test_pipeline_smoke_external.py` — это live smoke tests. Они стучатся во внешние demo endpoints, поэтому в офлайн CI их лучше запускать отдельной job.
