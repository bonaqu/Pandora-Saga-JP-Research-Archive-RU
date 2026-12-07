# R51 — поздняя версия официального портала и русская графика

**Сборка содержит 431 русскую HTML-страницу, включая 341 страницу официального Pandora Saga.** В неё включены 22 новых официальных адреса и восемь более поздних редакций уже известных страниц. Остальные 401 прежняя редакция сохраняют проверенный текст и текстовые атрибуты. Девяносто ранее сохранённых сторонних страниц остаются в архиве; новой реставрации сторонних сайтов в этом выпуске нет. Состав подтверждают [каталог](../data/archive-catalog.json), `editorialDelta` и `sourcePreservation` в [метаданных сборки](../data/assembly-progress.json).

Полное восстановление официального сайта продолжается. Число переведённых страниц относится к уже полученным исходникам, а не ко всем страницам, когда-либо существовавшим на портале.

## Основа — поздние рабочие снимки игрового сайта

Главная `index.action` взята из снимка 20 февраля 2020 года, карта сайта — 21 февраля 2020 года, входная страница — 28 января 2020 года. У новых материалов 22 снимка относятся к 2020 году, шесть — к 2019 году. Для двух страниц профессий использованы доступные снимки 2016 года. Точные адреса и даты перечислены ниже; более поздние парковочные страницы не приняты за игровой портал.

Переведены страницы шести рас, трёх базовых профессий, вводные разделы о войнах, расах, профессиях и снаряжении, руководства новичка, страницы специальных систем, объявления и разделы сообщества. В новой редакторской партии обработаны 1 994 японских текстовых узла, 53 дополнительные английские строки и 82 текстовых атрибута интерфейса. Восемь исторических имён игроков и кланов в таблицах сохранены как идентификаторы; они не считаются непереведёнными названиями интерфейса. Термин `dwarf / ドワーフ` передаётся как «дворф».

Восемь заменённых редакций не помечены как неизменившиеся: их прежние 444 исходных узла и новые 647 учитываются отдельно. Двадцать два новых адреса добавляют 1 347 узлов. Все прежние пакеты исходников и редакторские пакеты сохранены; для прежних входных пакетов проверены байты и относительный порядок. Сейчас выбираются 398 редакций из CMS-пакетов и 33 прежние локальные редакции. Шесть более ранних CMS-версий страниц остаются в сохранённых пакетах и не выдаются за дополнительные текущие страницы. Проверки доступны в `editorialRetention`, `editorialDelta` и `sourcePreservation` [метаданных](../data/assembly-progress.json).

### Тридцать включённых поздних редакций

Ссылка на русскую страницу открывает соответствующую запись в личном просмотрщике с подключённым архивом. Ссылка на дату ведёт к точному архивному снимку оригинала.

| Русская страница | Точный маршрут | Снимок оригинала |
|---|---|---|
| [Официальный сайт популярной онлайн-игры Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=51abdb9f5610ccebd40d3198) | `/` | [28.01.2020](https://web.archive.org/web/20200128013855/http://pandorasaga.com/) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=e6a4cbbdffa35cd4be622dbb) | `/index.action` | [20.02.2020](https://web.archive.org/web/20200220004206/http://pandorasaga.com/index.action) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=0e3b5ea5ee5bc43afe3be560) | `/support/support_6_01_01.html` | [21.02.2020](https://web.archive.org/web/20200221043432/http://pandorasaga.com/support/support_6_01_01.html) |
| [Официальный сайт популярной онлайн-игры Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=598253c4485a81106c171643) | `/lp_2013_08/war.html` | [28.12.2019](https://web.archive.org/web/20191228072758/http://pandorasaga.com/lp_2013_08/war.html) |
| [Официальный сайт популярной онлайн-игры Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=91264e6bc3bfbbdbb3cca312) | `/lp_2013_08/race.html` | [28.12.2019](https://web.archive.org/web/20191228072747/http://pandorasaga.com/lp_2013_08/race.html) |
| [Официальный сайт популярной онлайн-игры Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=52d2b5d250b1d40e0e79a528) | `/lp_2013_08/job.html` | [29.10.2019](https://web.archive.org/web/20191029043040/http://pandorasaga.com/lp_2013_08/job.html) |
| [Официальный сайт популярной онлайн-игры Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=7c7082cc170d4fcc046ad73d) | `/lp_2013_08/equip.html` | [28.12.2019](https://web.archive.org/web/20191228072629/http://pandorasaga.com/lp_2013_08/equip.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=219c247187387a9f00aa8539) | `/game_data/game_data_2_01.html` | [20.02.2020](https://web.archive.org/web/20200220002134/http://pandorasaga.com/game_data/game_data_2_01.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=272d0e2c3eea59852bd8d8e0) | `/game_data/game_data_2_02.html` | [25.02.2020](https://web.archive.org/web/20200225144923/http://pandorasaga.com/game_data/game_data_2_02.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=244a04c8a3acdd6c40b49907) | `/game_data/game_data_2_03.html` | [23.02.2020](https://web.archive.org/web/20200223123358/http://pandorasaga.com/game_data/game_data_2_03.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=2c1d5b18a9a763c6a6e777b8) | `/game_data/game_data_2_04.html` | [23.02.2020](https://web.archive.org/web/20200223082743/http://pandorasaga.com/game_data/game_data_2_04.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=4c14576e8df269db22d13abb) | `/game_data/game_data_2_05.html` | [23.02.2020](https://web.archive.org/web/20200223082509/http://pandorasaga.com/game_data/game_data_2_05.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=d36352b9c0e3dd64969d5324) | `/game_data/game_data_2_06.html` | [23.02.2020](https://web.archive.org/web/20200223083339/http://pandorasaga.com/game_data/game_data_2_06.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=af0f05fced78a075ddc1b099) | `/game_data/game_data_3_01.html` | [24.07.2019](https://web.archive.org/web/20190724072128/http://pandorasaga.com/game_data/game_data_3_01.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=7dd6b2207da4cdda52ab5882) | `/game_data/game_data_3_02.html` | [06.05.2016](https://web.archive.org/web/20160506233726/http://pandorasaga.com/game_data/game_data_3_02.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=11a68ec5be8590bf5f17141f) | `/game_data/game_data_3_03.html` | [06.05.2016](https://web.archive.org/web/20160506233130/http://pandorasaga.com/game_data/game_data_3_03.html) |
| [Pandora Saga \| Оружие с эффектами](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=6af7d94fca0728ee4408e841) | `/sp/effect/index.html` | [29.01.2020](https://web.archive.org/web/20200129073839/http://pandorasaga.com/sp/effect/index.html) |
| [Pandora Saga \| Комплекты экипировки](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=04c69abb27e49bd013746587) | `/sp/equipment/index.html` | [29.01.2020](https://web.archive.org/web/20200129073845/http://pandorasaga.com/sp/equipment/index.html) |
| [Pandora Saga \| Характеристики предметов](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=b9fc47c8c9409bdce6c27068) | `/sp/equipment_wiki/index.html` | [23.02.2020](https://web.archive.org/web/20200223154332/http://pandorasaga.com/sp/equipment_wiki/index.html) |
| [Список масштабных войн](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=65bfbc1db739d3135dc20f18) | `/sp/event/index.html` | [24.07.2019](https://web.archive.org/web/20190724092852/http://pandorasaga.com/sp/event/index.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=879f9fe14a45564fa36265fb) | `/top/information_detail.action?id=11145` | [23.02.2020](https://web.archive.org/web/20200223123931/http://pandorasaga.com/top/information_detail.action?id=11145) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=2f77ebe9be555138099ed776) | `/top/information_detail.action?id=11046` | [23.02.2020](https://web.archive.org/web/20200223082340/http://pandorasaga.com/top/information_detail.action?id=11046) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=a8718ab827fdd2abc860cc37) | `/top/information_detail.action?id=10818` | [23.02.2020](https://web.archive.org/web/20200223082515/http://pandorasaga.com/top/information_detail.action?id=10818) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=7596caa71b3d38b588abe33e) | `/top/information_detail.action?id=10817` | [24.02.2020](https://web.archive.org/web/20200224172815/http://pandorasaga.com/top/information_detail.action?id=10817) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=96d97cf0b179997193b42a19) | `/beginner/beginner1_1.html` | [20.02.2020](https://web.archive.org/web/20200220213142/http://pandorasaga.com/beginner/beginner1_1.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=166d96e408510dec43d77f93) | `/beginner/beginner2_1.html` | [20.02.2020](https://web.archive.org/web/20200220001218/http://pandorasaga.com/beginner/beginner2_1.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=e9a77975dc9a83054e7e52c3) | `/beginner/beginner2_2.html` | [20.02.2020](https://web.archive.org/web/20200220003014/http://pandorasaga.com/beginner/beginner2_2.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=437ecd92988e8fa2052e21aa) | `/community/community3_2.html` | [19.02.2020](https://web.archive.org/web/20200219212053/http://pandorasaga.com/community/community3_2.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=0cb451192f81e2275cefc0aa) | `/community/community_2_02.html` | [23.02.2020](https://web.archive.org/web/20200223124327/http://pandorasaga.com/community/community_2_02.html) |
| [Pandora Saga](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/private-review.html#page=691710f080a410b1b5a48399) | `/community/community_2_03.html` | [23.02.2020](https://web.archive.org/web/20200223124001/http://pandorasaga.com/community/community_2_03.html) |

## Русские надписи внутри изображений

Для позднего оформления подготовлена отдельная русская шапка размером 900 × 300 пикселей. Она применяется на 21 странице, соответствующей проверенному шаблону. В изображении заменены название, подзаголовок и шесть групп меню. **Все 208 291 пиксель вне областей текста и вся исходная альфа-маска совпадают с оригиналом.** Оригинальный статический кадр и его Flash-источник сохранены отдельно. Меню работает через локальные HTML-ссылки; Flash-сценарии не исполняются. Источник, маски и обратная проверка привязаны к `derivedHeader2020` [метаданных](../data/assembly-progress.json) и [модулю восстановления](../scripts/official_2020_header.py).

Две русские шапки из R50 сохранены. После выбора более поздних редакций они применяются на 278 страницах, а поздняя шапка учитывается отдельно. Число страниц с ранними шапками изменилось из-за состава выбранных редакций.

Дополнительно переведены восемь графических элементов позднего интерфейса:

- регистрация: «ИГРАЙ / УЖЕ СЕЙЧАС! / РЕГИСТРАЦИЯ»;
- загрузка: «СКАЧАТЬ / КЛИЕНТ»;
- описание игры: «Что такое / Пандора Сага?»;
- начало игры: «Как начать игру»;
- обучение: «Для новобранцев / Обучающее видео»;
- поддержка: «МЕНЮ ПОДДЕРЖКИ»;
- кнопка «Войти»;
- заголовок «Вход в кабинет».

Русская типографика встроена в PNG. Композиция использует оригинальные изображения и только согласованные области новых букв. У восьми новых элементов 49 837 пикселей за пределами этих областей сохранены точно. Для маленького заголовка входа изменение прозрачности разрешено внутри области букв; для остальных семи элементов исходная прозрачность сохранена целиком. Сходство начертания оценено визуально; пиксельная проверка подтверждает неизменность окружения, а не тождество русского и японского шрифта.

Общий пакет обычной локализованной графики содержит 106 изображений; 102 используются в расширенной сборке. Все 98 прежних описаний и 301 вложенный файл предыдущего пакета совпадают побайтно. Три шапки учитываются отдельно. Все 106 обычных изображений повторно собраны с совпадением выходных байтов. Проверки и исходные хэши отражены в `derivedImageLocalization` [метаданных](../data/assembly-progress.json); воспроизведение выполняет [композитор](../scripts/reproduce_official_image_edits.cjs).

## Сохранение оформления разных поколений сайта

Более поздние CSS не подходят ко всей ранней разметке. Для 179 проверенных страниц сохранены совместимые стили прежнего официального шаблона: 15 производных CSS в базовом варианте и 19 в расширенном. Сохраняются исходные правила CSS; локальные ссылки на ресурсы связываются с проверенными файлами. Применение ограничено точными адресами, снимками, хэшами и подтверждённым шаблоном. Эта привязка ранних шаблонов не применяется к поздним страницам; правильность остальных цепочек ресурсов проверяется отдельно.

Эта совместимость не означает, что найден именно тот CSS, который отображался в момент каждого снимка HTML. Исходные версии остаются отдельно, а использование совместимого оформления обозначено явно. Обратная проверка возвращает все 431 HTML к контрольной сборке: сохраняются текст, атрибуты и остальные байты вне проверенных вставок графики и перепривязки ресурсов. См. `retainedOfficialStyles`, `originalAssetPreservation` [метаданных](../data/assembly-progress.json) и [модуль совместимости](../scripts/retained_official_styles.py).

## Навигация и проверки

Карточка официального сайта и кнопка возврата на его главную выбирают последнюю пригодную переведённую `index.action` — снимок 20 февраля 2020 года. Меньшее число заглушек у главной 2010 года больше не делает её входом по умолчанию. Проверен настоящий переход с карточки стартовой страницы, последующее открытие прежним ключом и возврат на позднюю главную из раннего раздела. Эта проверка привязана к фактическому `index.html` и каталогу в `encryptedReaderAudit.defaultOfficialEntry` [метаданных](../data/assembly-progress.json).

Работа общей истории браузера из R50 сохранена. На главных 2010 и 2020 годов проверены настоящие переходы по ссылкам меню, нативные «Назад/Вперёд» и кнопки просмотрщика. При возвратах и повторных переходах по истории совпали целевые страницы и индексы; длина истории оставалась неизменной. Проверены открытие реального зашифрованного выпуска прежним ключом и повторное подключение из зашифрованного кэша без загрузки частей архива.

| Проверка | Результат |
|---|---|
| Повторная сборка исходников и русских редакций | Побайтное совпадение обоих вариантов |
| Отрисовка напрямую в отдельном Chromium | 431 из 431 страниц в каждом варианте |
| Отрисовка через штатный просмотрщик | 431 из 431 страниц в каждом варианте |
| Официальные страницы в проверках просмотрщика | 341; горизонтальное переполнение не обнаружено |
| Внешние запросы, отсутствующие локальные файлы и ошибки загрузки сохранённых изображений/CSS | 0 в проверенных прогонах |
| Открытие зашифрованного выпуска | 289 частей; проверены AES-GCM и SHA-256 ZIP |
| Нативная история и кнопки просмотрщика | 12 состояний на двух официальных главных |
| Повторное подключение из кэша | 0 повторных запросов частей |

Все 431 страницы каждого варианта отрисованы через режим открытия ZIP. Шифрованный сценарий отдельно проверил аутентификацию полного архива, сохранение ключа и шифротекста, повторное открытие, две официальные главные и реальные связанные разделы.

Использован Chromium 158.0.8127.0. Это проверки точной локальной сборки. Фактическое размещение отдельно проверяется в [Archive Pages](https://github.com/bonaqu/Pandora-Saga-JP-Research-Archive-RU/actions/workflows/pages.yml), по [release.json](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/release.json) и [живому манифесту](https://bonaqu.github.io/Pandora-Saga-JP-Research-Archive-RU/reader-release/manifest.json). Подробные привязки проверок — `browserAudit`, `viewerAudit`, `encryptedReaderAudit` и `reproducibility` [метаданных](../data/assembly-progress.json).

## Незавершённые части

В расширенной сборке остаются **372 размещения заглушек на официальных страницах** и 2 087 размещений на всех сохранённых страницах вместе. Это вхождения в HTML, а не число уникальных отсутствующих изображений. Успешная загрузка локальной заглушки не означает восстановление оригинала. Показатели доступны в `localStaticPilot` [метаданных](../data/assembly-progress.json).

Остаются ещё не полученные страницы, недостающая графика и изображения с непереведёнными надписями. Двенадцать ранее отмеченных отсутствующих внутренних якорей и пять ограниченных снимков сохраняют свои пометки. В просмотрщике две прежние широкие сторонние страницы остаются шире области просмотра; это не относится к официальным страницам текущей проверки. Исторические серверные вход, покупки и отправка форм в статическом архиве не воспроизводятся.

На поздней странице Воина выявлена ещё не исправленная в R51 связь с ранним оформлением: сохранённый HTTPS-адрес подключает раннюю иллюстрацию профессии с японскими подписями. Для следующей сборки уже проверяется точная привязка этой страницы к поздним стилям и соответствующему оригиналу изображения. Доступность текста этой страницы не считается завершённым восстановлением её графики.

Следующий этап продолжает восстановление официальных страниц и их ресурсов по точным исходным адресам. Новая реставрация остальных сайтов остаётся приостановленной до завершения официального портала.

## Идентификация сборок

| Объект | SHA-256 |
|---|---|
| Базовый ZIP | `35871b8c9ab993d622640c081e6eb4b373686f4ba6bf42fec8bb914f765ea24d` |
| Расширенный ZIP | `86920a43c4a1838ef0cf0958d484c3558e3afa56df42638fcf827955010093f4` |
| Поздние исходники с очищенными HTML | `0ab3144d61c2e6f833a33f8544187cf1ddc5c0acad75fa900a53b1ec9befdf69` |
| Русская шапка позднего оформления | `e098a8e63a736e1dd2a6a0c935208ba815b9ef2c746b4c969f31502dae1af35b` |
| Пакет 106 обычных локализованных изображений | `26d4a1db41a92147ce196885305cdfb90c2f0d484399997aa442ce4ccc18a9b8` |
| Шифротекст выпуска | `82b2a198da6fa7799a81afbe19c8cd56b90c097a7ae7627cb1a30211c065d735` |

Расширенный ZIP: 151 033 520 байт. Шифротекст: 151 033 536 байт. Имя выпуска: `Pandora-Saga-RU-Private-Review-R51.zip`. Проверяемые значения находятся в [манифесте](../data/reader-release/manifest.json). Публично размещаются код, метаданные и аутентифицированный шифротекст; исходные HTML, изображения и закрытые ключи в публичный репозиторий не добавляются.
