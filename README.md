# Лабораторный фонд

[Открыть сайт](https://2.26.103.58/) · [Установка и эксплуатация](fond/README.md) · [Ранний HTML-прототип](prototype/README.md)

Сервис учёта и выдачи оборудования учебных лабораторий. Регистрация открывает доступ студента сразу. Используйте адрес `@sfedu.ru` и придумайте отдельный пароль для сайта. Подтверждение почты отключено.

## Бронирование комплектов

В [каталоге](https://2.26.103.58/catalog/) добавьте приборы одной лаборатории кнопкой «+» или выберите [готовый комплект](https://2.26.103.58/kits/). Можно продолжить с другого устройства под тем же аккаунтом. Выберите общее время, укажите цель и отправьте одну заявку. Повторить заявку можно из истории.

На странице комплектов можно искать по названию набора, прибору, модели, инвентарному номеру или аудитории. Условия можно сочетать в одной строке, например «мультиметр Б-214». Откройте «Дата и время», укажите начало и конец занятия и включите «Только свободные». В списке останутся наборы, в которых каждый прибор свободен на всё выбранное время.

Если комплект занят, раскройте состав. Приборы, мешающие бронированию, показаны первыми. В больших наборах можно искать внутри состава. При оформлении нажмите «Заменить» рядом с прибором. Список покажет свободные варианты из той же лаборатории, сначала ту же модель. Время и цель заявки сохранятся.

В редакторе сотрудник может искать приборы по названию, номеру и месту хранения, выбирать по одному или сразу всю страницу. При переходе между страницами и изменении поиска состав сохраняется. На телефоне кнопка «В комплекте» внизу экрана ведёт к выбранным приборам.

Лаборант видит одну строку в очереди и находит её по номеру любого прибора. При выдаче он сверяет получателя, маркировку и принадлежности. При возврате отмечает повреждения или недостачу отдельно для каждого прибора. Создавать и изменять готовые наборы могут сотрудники своей лаборатории в разделе «Каталог → Комплекты».

## Расписание и доступ

В [календаре](https://2.26.103.58/calendar/) выберите дату и лабораторию. Прибор можно найти по названию, модели или инвентарному номеру. Чтобы подобрать оборудование на занятие, откройте «Время» и укажите нужные часы. В списке останутся приборы, свободные на весь интервал. Нажмите на него и укажите цель в заявке.

На компьютере календарь показывает неделю или день, на телефоне — один день. Галочка в недельном расписании означает, что весь день свободен. Нажмите на частично занятый день, чтобы раскрыть все интервалы. Время московское.

Кнопки с солнцем и луной в шапке переключают оформление. Обращения открываются из профиля. В разделе «Лаборатории» сотрудникам доступно обслуживание, а заведующим также доступно управление командой.

## Как выглядит сайт

[Запись анимации ASC](previews/asc-motion.gif) · В браузере с включённым сокращением движения карточки сразу занимают свои места.

Снимки сделаны на опубликованном сайте в браузере Edge. Разрешение мобильного экрана в эмуляции — 390 × 844, компьютера — 1440 × 900. В очереди и в истории показана заявка З-0017 на комплект «Измерение сигнала». Календарь и отдельный возврат прибора сняты в v1.0.

| Экран | Телефон, светлая | Телефон, тёмная | ПК, светлая | ПК, тёмная |
| --- | --- | --- | --- | --- |
| Вход | [Светлая](previews/login-phone-light.png) | [Тёмная](previews/login-phone-dark.png) | [Светлая](previews/login-desktop-light.png) | [Тёмная](previews/login-desktop-dark.png) |
| Регистрация | [Светлая](previews/register-phone-light.png) | [Тёмная](previews/register-phone-dark.png) | [Светлая](previews/register-desktop-light.png) | [Тёмная](previews/register-desktop-dark.png) |
| Каталог | [Светлая](previews/catalog-phone-light.png) | [Тёмная](previews/catalog-phone-dark.png) | [Светлая](previews/catalog-desktop-light.png) | [Тёмная](previews/catalog-desktop-dark.png) |
| Готовые комплекты | [Светлая](previews/kits-phone-light.png) | [Тёмная](previews/kits-phone-dark.png) | [Светлая](previews/kits-desktop-light.png) | [Тёмная](previews/kits-desktop-dark.png) |
| Редактор комплектов | [Светлая](previews/kit-edit-phone-light.png) | [Тёмная](previews/kit-edit-phone-dark.png) | [Светлая](previews/kit-edit-desktop-light.png) | [Тёмная](previews/kit-edit-desktop-dark.png) |
| Общее время | [Светлая](previews/checkout-phone-light.png) | [Тёмная](previews/checkout-phone-dark.png) | [Светлая](previews/checkout-desktop-light.png) | [Тёмная](previews/checkout-desktop-dark.png) |
| Возвращённый комплект | [Светлая](previews/finished-phone-light.png) | [Тёмная](previews/finished-phone-dark.png) | [Светлая](previews/finished-desktop-light.png) | [Тёмная](previews/finished-desktop-dark.png) |
| Календарь с бронью | [Светлая](previews/calendar-phone-light.png) | [Тёмная](previews/calendar-phone-dark.png) | [Светлая](previews/calendar-desktop-light.png) | [Тёмная](previews/calendar-desktop-dark.png) |
| Интервалы дня | [Светлая](previews/intervals-phone-light.png) | [Тёмная](previews/intervals-phone-dark.png) | [Светлая](previews/intervals-desktop-light.png) | [Тёмная](previews/intervals-desktop-dark.png) |
| Карточка прибора | [Светлая](previews/asset-phone-light.png) | [Тёмная](previews/asset-phone-dark.png) | [Светлая](previews/asset-desktop-light.png) | [Тёмная](previews/asset-desktop-dark.png) |
| Очередь лаборанта | [Светлая](previews/queue-phone-light.png) | [Тёмная](previews/queue-phone-dark.png) | [Светлая](previews/queue-desktop-light.png) | [Тёмная](previews/queue-desktop-dark.png) |
| Приём возврата | [Светлая](previews/return-phone-light.png) | [Тёмная](previews/return-phone-dark.png) | [Светлая](previews/return-desktop-light.png) | [Тёмная](previews/return-desktop-dark.png) |
| Лаборатории | [Светлая](previews/labs-phone-light.png) | [Тёмная](previews/labs-phone-dark.png) | [Светлая](previews/labs-desktop-light.png) | [Тёмная](previews/labs-desktop-dark.png) |

[Вход на ширине 328 px](previews/entry-328.png) · [Фильтр по времени на 328 px](previews/time-328.png) · [Меню профиля](previews/profile-phone.png)
