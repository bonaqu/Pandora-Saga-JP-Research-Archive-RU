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
    put('reader-terms.json',json.dumps(terms,ensure_ascii=False,indent=2))
    put('reader.html',page('Прежний экспериментальный читатель отключён','<p>Этот способ не является локализацией сайта и больше не предлагается посетителям. Готовые русские страницы публикуются непосредственно в библиотеке.</p><p><a href="library.html">Русские сайты</a> · <a href="glossary.html">Игровой словарь</a></p>'))
    return len(terms)
