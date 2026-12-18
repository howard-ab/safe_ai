# DeepSeek-V4.1-Flash-1017: запуск через Fleet

Эта инструкция описывает эксперимент по развёртыванию одной реплики модели для генерации и перегенерации LLM-трейсов. Команды восстановлены из журнала работы на MLspace. Имена локальных каталогов, выделенных ресурсов и учётные данные задаются пользователем.

## 1. Где запускать

Запуск выполняется на MLspace в рабочем окружении с установленными Fleet, `uv` и MLSC SDK, доступом к весам модели и правами на выделенную GPU-аллокацию. Ноутбук используется для SSH-подключения и просмотра результатов.

Параметры подготовленного эксперимента:

| Параметр | Значение |
| --- | --- |
| Модель | DeepSeek-V4.1-Flash-1017 |
| Реплики | 1 |
| GPU | 8 × NVIDIA H100 80 GB |
| Назначение | Model-only (инференс) |
| Клиент | OpenAI-compatible API |
| Исторический размер локального кеша | 476 GB |

Fleet отвечает за создание и мониторинг задачи; MLSC SDK позволяет работать с выделенными вычислительными ресурсами. Генерация трейсов запускается клиентом после готовности endpoint.

## 2. Проверка локального окружения и весов

На MLspace:

```bash
command -v uv
command -v mlsc
nvidia-smi -L
uv --version

export MODEL_CACHE="/path/to/huggingface/hub/models--deepseek-ai--DeepSeek-V4.1-Flash-1017"
du -sh "$MODEL_CACHE"
find "$MODEL_CACHE/snapshots" -maxdepth 2 -name config.json
find "$MODEL_CACHE" -name '*.incomplete'
```

Проверьте, что snapshot содержит конфигурацию и все файлы весов, требуемые индексом модели. Наличие восьми GPU в выводе `nvidia-smi` означает видимость устройств в текущем окружении. Для отдельной Fleet-джобы ресурс определяется выбранной аллокацией.

## 3. Подготовка Fleet-конфига

В установленном Fleet-репозитории нужен согласованный serve-only рецепт для 1017:

```bash
cd /path/to/fleet
find examples/harbor_new/configs -iname '*1017*'
test -f examples/harbor_new/configs/exp_deepseek_1017_serve.yaml
```

В исходной работе имя файла сначала отличалось: `exp_deepseek_v41_flash_1017_serve.yaml`. Фактически использовавшийся experiment-конфиг назывался `exp_deepseek_1017_serve.yaml`.

Фрагмент структуры конфигурации, описывающий эксперимент:

```yaml
defaults:
  - mlsc/common@mlsc
  - mlsc/model: deepseek_v41_flash_1017
  - _self_
mlsc:
  served_model_name: DeepSeek-V4.1-Flash-1017
experiment:
  run_id: dsv41-flash-1017
  model_name: ${mlsc.served_model_name}
  jobs: 1
  agents_per_replica: 1
  inference: litellm
```

Это выдержка, показывающая поля model-only эксперимента. Полный рецепт зависит от версии Fleet: он должен содержать serve-only режим, корректный образ инференса, путь к весам и конфигурацию восьми GPU. Используйте согласованный в вашем кластере рецепт. Настройка режима запуска агентов и датасета для model-only эксперимента не нужна.

## 4. Preflight и запуск

В репозитории проекта есть [скрипт запуска](../scripts/fleet_1017.sh). В режиме `preflight` он проверяет наличие файла и вызывает Fleet с `--print-config`. В режиме `launch` он повторяет проверку и запускает согласованный рецепт, записывая лог.

```bash
export FLEET_DIR="/path/to/fleet"
export FLEET_CONFIG="examples/harbor_new/configs/exp_deepseek_1017_serve.yaml"
export FLEET_ALLOCATION="your-authorized-h100-allocation"
export FLEET_RUNTIME_DIR="$PWD/data/deepseek-1017-runtime"

bash scripts/fleet_1017.sh preflight
```

При успешном preflight проверьте значения model name, accelerator resources, реплики и выбранную аллокацию в локальном файле `resolved.yaml`.

Для реального запуска задайте действительный `MLSC_TOKEN` в окружении средствами вашей инфраструктуры, затем:

```bash
bash scripts/fleet_1017.sh launch
```

Эквивалентная основная команда Fleet:

```bash
uv run fleet "$FLEET_CONFIG" \
  -o +system.output_dir="$FLEET_RUNTIME_DIR" \
  -o +mlsc.create_job.job.allocation_name="$FLEET_ALLOCATION" \
  -o ++mlsc.create_job.job.job_priority_class=medium \
  2>&1 | tee "$FLEET_RUNTIME_DIR/fleet.log"
```

Она выполняется из `FLEET_DIR`. При наличии отдельного MLSC SDK bin-каталога или специального `uv` используйте переменные `FLEET_SDK_BIN` и `FLEET_UV` скрипта.

## 5. Проверка API и генерация тестового трейса

После подтверждения статуса работающей реплики в Fleet/MLSC возьмите её API endpoint и имя модели из результата запуска.

```bash
export MODEL_BASE_URL="https://your-authorized-endpoint/v1"
curl --fail --silent --show-error --max-time 30 "$MODEL_BASE_URL/models"
```

Если API требует авторизацию, настройте `MODEL_API_KEY` в окружении согласно правилам сервера. Для конкретной проверки с авторизацией можно добавить заголовок `-H "Authorization: Bearer $MODEL_API_KEY"`. Не сохраняйте этот ключ в файлах проекта.

С корня учебного репозитория выполните безопасный запрос на анализ вымышленной политики и сохраните один трейс:

```bash
python3 generate_demo.py \
  --base-url "$MODEL_BASE_URL" \
  --model DeepSeek-V4.1-Flash-1017 \
  --output data/deepseek1017-demo.jsonl

python3 trace_pipeline.py data/deepseek1017-demo.jsonl
```

Ответ модели содержит сообщения и при наличии reasoning. Reward остаётся неизвестным до независимой проверки, поэтому генерация трейса сама по себе не означает успешно решённую задачу.

## 6. Диагностика по фактическим попыткам

| Ошибка | Причина / выполненные действия |
| --- | --- |
| Config file not found | Сверили фактическое имя experiment-конфига |
| Missing `system.output_dir` | Добавили Hydra override `-o +system.output_dir=...` |
| TUI требует `harbor_job` | Повторили model-only запуск в текстовом режиме через `tee` |
| Timeout при обращении к координатору | Записали лог и проверили сетевую доступность сервисов |

Историческая повторная попытка запуска столкнулась с сетевым таймаутом. Успешное развёртывание этой конкретной реплики не подтверждено. Ранее сгенерированные траектории 1017 были доступны для анализа.

Файлы preflight и логи хранятся локально в `data/`. Для остановки активного задания используйте MLSC/Fleet с идентификатором **конкретного созданного задания** и согласованным режимом остановки. В историческом рецепте был предусмотрен `-o mode=stop_llm -o experiment.run_id=<полный_id>`.
