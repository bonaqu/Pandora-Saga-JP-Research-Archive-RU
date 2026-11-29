from collections import defaultdict
import json,shutil,zipfile
def build_reader(cross,put,page,esc,root,out):
    opts=defaultdict(set)
    for x in cross['rows']:
        jp=x.get('jp','').strip();ru=x.get('ru','').strip()
        if x.get('category') not in ('skill_entry','racial_skill','job','race','equipment_category') or len(jp)<3 or not ru or x.get('osMatch')=='review-label':continue
        opts[jp].add(ru)
    terms={jp:next(iter(v)) for jp,v in sorted(opts.items()) if len(v)==1}
    assert terms['マルチショット']=='Пятикратный выстрел'
    assert terms['スナイパー']=='Стрелок'
    target=out/'reader-extension';target.mkdir()
    for f in (root/'reader-extension').iterdir():
        if f.is_file():shutil.copyfile(f,target/f.name)
    (target/'terms.js').write_text('globalThis.PSReaderTerms='+json.dumps(terms,ensure_ascii=False)+';\n',encoding='utf-8')
    (target/'terms.json').write_text(json.dumps(terms,ensure_ascii=False,indent=2),encoding='utf-8')
    with zipfile.ZipFile(out/'reader-extension.zip','w',zipfile.ZIP_DEFLATED) as z:
        for f in sorted(target.iterdir()):z.write(f,f.name)
    body='<p><strong>Бесплатный локальный инструмент:</strong> '+str(len(terms))+' однозначных игровых названий из сверки по ID. Изменяет только видимые текстовые узлы по вашему нажатию; CSS, изображения, ссылки и медиа остаются на исходной странице. Не копирует чужие сайты на GitHub, не отправляет их в сторонний API.</p><p><a href="reader-extension.zip">Скачать расширение ZIP</a> · <a href="reader-extension/terms.json">Словарь расширения</a></p><h2>Как читать оригинальные сайты</h2><ol><li>Скачайте ZIP расширения v0.3.0 и распакуйте в отдельную папку.</li><li>В Chrome откройте chrome://extensions, включите режим разработчика и загрузите распакованную папку. В совместимом Chromium-браузере интерфейс установки может отличаться.</li><li>Откройте страницу Wayback из нашей библиотеки: если расширение установлено, ссылка автоматически запускает русский читатель на исходной странице. Для других сайтов нажмите значок расширения.</li><li>Выберите «Игровые названия» для точных названий. Затем при необходимости включите встроенный перевод страницы браузера.</li><li>В Chrome с доступным Translator API русский перевод запускается автоматически для Wayback-переходов; для остальных страниц можно нажать «Перевести локально»: сначала переводится целый текстовый блок с защищёнными названиями; если модель потеряет метки, используется консервативный перевод фрагментов. Первый запуск может загружать языковые пакеты. Если API недоступен, используйте перевод самого браузера.</li></ol><h2>Ограничения</h2><p>Это экспериментальный инструмент, а не утверждённый перевод всего сайта. Японские слова могут быть неоднозначными; автоматическая замена ограничена именами классов, рас, навыков и однозначными категориями экипировки. Машинный перевод не гарантирует корректный контекст, не переводит текст внутри картинок, видео, Flash и закрытых фреймов. Оригинальный браузерный перевод может изменить уже подставленные названия. Не вводите логины и пароли на старых сайтах. Перевод сторонним браузерным сервисом регулируется его настройками и политикой приватности.</p><p><a href="https://browser.yandex.ru/help/ru/search-and-browse/translators-settings.html" rel="noopener noreferrer">Переводчик Яндекс Браузера</a> · <a href="https://developer.chrome.com/docs/ai/translator-api" rel="noopener noreferrer">Chrome Translator API</a></p>'
    put('reader.html',page('Чтение японских оригиналов на русском',body))
    return len(terms)
