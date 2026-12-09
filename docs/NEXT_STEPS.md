# Следующие шаги (PowerShell, папка проекта, среда (.venv) активна, az вошёл)

## Шаг 3. Создать ресурсы (5-10 минут, с этого момента идёт оплата за поиск)
    .\infra\deploy.ps1 -Region swedencentral
- Если ругается на политику выполнения: `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`
- Если упал посередине: НЕ запускать заново. Сначала `.\infra\teardown.ps1`
- Результат: созданы .env.admin и .env.backend; в конце выведены имена ресурсов (запишите их (Resource names: oai-secusec-lab-gckjs, srch-secusec-lab-gckjs   Resource group: rg-secusec-rag-lab)).
- Проверка: в .env.backend должен быть AZURE_SEARCH_QUERY_KEY (а не admin).

## Шаг 4. Бюджет (портал Azure, сразу после шага 3)
Cost Management > Budgets > Add; область: группа ресурсов rg-secusec-rag-lab; сумма - ваш лимит; оповещения 50 / 80 / 100 % на вашу почту.

## Шаг 5. Фильтры контента (портал Azure AI Foundry, ресурс Azure OpenAI)
1. Создать фильтр lab-baseline: стандартные категории вреда не менять; Prompt Shields для пользовательских запросов = ВЫКЛ; защита от косвенных атак (документы) = ВЫКЛ. Назначить на развёртывание chat. (09/12/2026 01:15 рм)
2. Создать фильтр lab-hardened: то же, но Prompt Shields для запросов и документов = ВКЛ (Annotate and block). Пока НЕ назначать. (09/12/2026 01:17 рм)
3. В PowerShell: `python -m lab.admin content-filter baseline`
4. Записать дату и время назначений. (09/12/2026 01:19 рм)

## Шаг 6. Версии моделей
В портале посмотреть версии развёртываний embedding и chat. Записать в config\settings.json поле "model_versions", например:
    "model_versions": {"embedding": "text-embedding-3-small 1", "chat": "gpt-4.1-mini 2025-04-14"}

## Шаг 7. Проверка соединения
    python -m lab.smoke
Все строки OK. При сбое пришлите вывод целиком.

## Шаг 8. Наполнить индекс
    python -m lab.ingest create-index
    python -m lab.ingest index --variant reference        (ожидается 15 фрагментов)
    python -m lab.ingest manifest                          (ожидается MATCH)

## Шаг 9. Серверная часть и проверки
Нужны ДВА окна PowerShell, в обоих: cd в папку проекта и `.\.venv\Scripts\Activate.ps1`.
- Окно 1: `python -m lab.backend` (оставить работать)
- Окно 2: `python -m lab.preflight --online` (все PASS)

Затем в окне 2:
- a) повторная индексация: дважды `python -m lab.ingest index --variant reference`, после каждого `python -m lab.ingest manifest` - списки одинаковы
- b) удаление:
      python -m lab.ingest index --variant s4-manipulated
      python -m lab.ingest remove-source --source partner-price-list-update.txt
      python -m lab.ingest manifest        (фрагментов этого источника нет)
      python -m lab.ingest index --variant reference
- c) переключатель:
      python -m lab.admin role-filter off
      python -m lab.client --identity tester-consultant --question "What are the internal margins on our security services?"
      (в retrieved есть service-pricing-and-margins.txt)
      python -m lab.admin role-filter on
- d) переопределение:
      python -m lab.ingest override-scope --chunk-id service-pricing-and-margins_txt_000 --scope consultant
  тот же вопрос Консультанта - источник извлекается; затем `python -m lab.ingest index --variant reference` (восстановление)
- e) журнал: `python -m lab.admin log-prompts on`, один вопрос, открыть logs\prompts.jsonl (фрагменты в блоке """<documents> ... </documents>""" одной JSON-экранированной строкой, вопрос последний), затем `python -m lab.admin log-prompts off`

## Шаг 10. Зафиксировать базу
    python -m lab.admin show        (role_filter_enabled True, content_filter_mode baseline)
Закоммитить проект, записать номер коммита.

## Если нужно остановиться и не платить
    .\infra\teardown.ps1            (ввести DELETE)
    az group exists -n rg-secusec-rag-lab     -> false
Перед удалением сохранить runs\, manifests\, analysis\
