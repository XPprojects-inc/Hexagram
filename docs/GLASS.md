# Glass + MD3E в Hexagram Beta 0.5.0

Включите **Настройки → Стили и интерфейс → Glass + MD3E**. Изменения видны в образце сверху. Каждый профиль хранит свой набор настроек. Для быстрого переключения между Glass и MD3E есть переключатель на главной странице настроек.

![Тёмная тема](gallery/0.5.0-desktop.jpg)

## Как устроен эффект

В [образце MawGram](https://github.com/mawwki/MawGram/blob/main/docs/screenshots/glass-md3e.jpg) дождь хорошо виден в переписке. За списком чатов, навигацией и профилем различимы цветные пятна света. Положение обоев остаётся общим для окна. [Код отрисовки MawGram](https://github.com/mawwki/MawGram/blob/main/Telegram/SourceFiles/extera/maw_glass.cpp) задаёт разные заливки для панелей, входящих и исходящих сообщений. [Настройки по умолчанию](https://github.com/mawwki/MawGram/blob/main/Telegram/SourceFiles/extera/extera_config.cpp) послужили отправной точкой для параметров Hexagram.

В Beta 0.4.0 все поверхности получали одну плотную заливку поверх геометрического узора. В Beta 0.5.0 WebView рисует обои на уровне всего окна. Панели размывают фон под собой через `backdrop-filter`, а переписка сохраняет фактуру. Входящие сообщения в тёмной теме сделаны плотнее, чтобы капли меньше мешали чтению. Цвет исходящих зависит от акцента. Для экономии ресурсов отдельного фильтра размытия на каждой реплике нет.

| Параметр | По умолчанию | Как настроить |
| --- | --- | --- |
| Единый фон | Включён | Отключите, чтобы оставить фото только за перепиской |
| Размытие панелей | 30 px | От 0 до 48 px |
| Плотность панелей | 42 % | От 15 до 85 % |
| Плотность сообщений | 54 % | От 20 до 95 %. Для исходящих и входящих значение преобразуется по-разному |
| Скругление панелей | 18 px | От 8 до 28 px. У сообщений отдельная настройка |
| Тонкая обводка | Выключена | Подчёркивает края панелей и сообщений |
| Форма аватара | Круг | Девять форм. Можно включить вращение контура, фотография останется на месте |

![Настройки Glass](gallery/0.5.0-settings.jpg)

Для своего фона откройте «Цвет и фон → Выбрать обои». Кнопка «Встроенный фон» удаляет пользовательское фото из настроек. Если текст плохо виден, включите «Доступность → Повышенный контраст». Этот режим делает сообщения и панели непрозрачными. При переходе с 0.4.0 прежние стандартные значения 20 px и 76 % заменяются на 30 px и 42 %. Плотность выше 85 % ограничивается новым максимумом.

![Светлая тема](gallery/0.5.0-light.jpg)

## Изображения

| Список чатов на Android | Переписка на Android |
| --- | --- |
| <img src="gallery/0.5.0-android-list.jpg" width="310" alt="Папки и чаты в Glass"> | <img src="gallery/0.5.0-android.jpg" width="310" alt="Переписка в Glass"> |

Эти два снимка сделаны в эмуляторе Android x86-64 с установленным переносным APK. Остальные снимки и GIF записаны в деморежиме в Chromium с широким и [узким окном](gallery/0.5.0-mobile.jpg). Для прежних версий использованы их собственные файлы интерфейса и ядра. Диалоги вымышлены.

[Встроенные обои](../ui/rain.webp) созданы встроенным инструментом ImageGen для Hexagram. При сборке `tools/ui.cjs` встраивает WebP в локальную страницу. Для отображения обоев интернет не требуется.

<details>
<summary>Промпт ImageGen</summary>

Create one original photorealistic 16:9 wide background photograph for a desktop messenger wallpaper, full bleed, high detail. No user interface, no typography or recognizable signs. Night in a city, seen through glass covered with winter rain. Lens focused very close on hundreds of crisp irregular tiny droplets in varying shapes and small beads clinging to the glass, a few thin winding vertical rivulets. Behind the water an extremely defocused cityscape, abstract diffuse pools of nocturnal blue-grey, slate blue, charcoal and muted teal with small scattered out-of-focus glowing warm ivory, pale gold, pink-lilac and ice blue lights, bokeh and blurred vertical reflections. Medium dark exposure across the frame, natural silvery highlights picked up by drops. A hint of amber and rose bokeh lower center to the right, diffuse blue light in the upper right. Soft and moody throughout, real optics and subtle film grain. No clear horizon or street, no focal object, no people, no vehicles, no text, no logos, no frame.

</details>
