# Showtime для сервера

Соберите демо приложения в рамке iPhone по описанию, скриншотам или записи экрана. Работает на CPU без графической сессии, Mac, GPU, Xcode и After Effects. Во время рендера сеть не нужна.

Это форк [mishanaer/showtime](https://github.com/mishanaer/showtime). Сохранены 19 вариантов iPhone 17 и 18, пять градиентов, 41 исходный кадр кольца касания, три варианта кадрирования, проверка результата и опциональный нативный путь. Формат вывода — квадратный MP4 1920×1920, 60 fps, H.264 без звука.

| Что есть у агента | Что получится |
| --- | --- |
| Запись экрана с iPhone | Реальные элементы и переходы приложения с исходным темпом. Кадры, пропущенные при записи, не восстановятся. |
| Скриншоты, макеты, PNG-слои | Исходные пиксели в статичных состояниях. Между ними агент строит движение. |
| Только промпт или исходный код | Редактируемый прототип с программной отрисовкой. Сходство с конкретной версией iOS нужно проверять по референсу. |

[![Три кадра демонстрации Trails с сервера](examples/trails/preview.jpg)](examples/trails/showtime.mp4)

[Ролик Trails](examples/trails/showtime.mp4) · [Ролик с клавиатурой](examples/reminders/showtime.mp4) · [Результаты проверки и разбор двух исходных проектов](docs/server-test.md)

## Установка на Linux

Нужны Git, Python 3.10–3.12 с venv, FFmpeg с libx264 и libx264rgb, ffprobe. Если на системе только Python 3.14, используйте `uv venv --python 3.12 .venv` и `uv pip install --python .venv/bin/python -r requirements.txt` вместо двух шагов с venv и pip.

```sh
git clone https://github.com/vanulkins/showtime.git
cd showtime
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/showtime_doctor.py
```

Без записи на симуляторе пункты `axe` и `xcrun` необязательны. Проверьте общее поле `ok`. Для Codex можно клонировать сразу в свободный каталог `~/.codex/skills/showtime`. Для других агентов укажите абсолютный путь к [SKILL.md](SKILL.md). На Windows используйте Python из `.venv\Scripts` или контейнер Linux.

## Первый ролик без исходных материалов

```sh
.venv/bin/python examples/trails/build.py outputs/trails
.venv/bin/python scripts/offline.py check outputs/trails/scene.json
.venv/bin/python scripts/offline.py render outputs/trails/scene.json outputs/take-01
```

Откройте `outputs/take-01/showtime.mp4`. Первый скрипт создаёт слои и сценарий. Меняйте их без пересборки проекта. Для новой версии укажите свободную папку вывода. Пример Trails целиком нарисован кодом, включая пейзажи.

Для примера с клавиатурой, набором текста и нижним кадрированием замените `examples/trails/build.py` на [examples/reminders/build.py](examples/reminders/build.py) и используйте новые каталоги сцены и экспорта.

### Вариант с Docker

```sh
docker build -t showtime .
mkdir -p outputs
docker run --rm --cpus=1 --memory=2g --memory-swap=2g --network=none \
  -u "$(id -u):$(id -g)" -v "$PWD/outputs:/out" showtime sh -ec '
    python examples/trails/build.py /out/scene
    python scripts/offline.py render /out/scene/scene.json /out/demo'
```

## Задание агенту

> Используй $showtime. Покажи, как я открываю заметку, меняю название и нахожу её в списке. iPhone целиком. Возьми интерфейс из приложенных экранов. В конце вернись к списку. Рендер на Linux.

Сохранился исходный порядок работы. Агент уточняет недостающие детали, согласовывает сценарий и тайминг, затем собирает и проверяет результат. Подробнее в [руководстве по рендеру](docs/offline.md). [Запись через Xcode](docs/install.md) доступна по отдельному запросу.

[Исходный пример Showtime](assets/examples/attach-menu-duck.mp4) показывает стиль оригинала. [Telegram-Style-Motion](https://github.com/idrewha/Telegram-Style-Motion) использован как ориентир по синхронизации жестов, работе со слоями и ритму. [Inter](https://github.com/rsms/inter) поставляется с [лицензией OFL](assets/inter/OFL.txt). Происхождение исходных ресурсов указано в [каталоге Showtime](assets/showtime/provenance.json).
