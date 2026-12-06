"""Public aggregate checkpoint status; never copy raw archive content or private URLs."""
from pathlib import Path
import json,os,re
from datetime import datetime,timezone
from collections import Counter
from cloud_wayback import visual_asset_lane
from checkpoint_report import report_match
STATUSES={'accepted','pending','retry','unresolved','rejected-topic','rejected-language'}
FORMATS={'html','image','script','css','font','svg-inert'}
def checkpoint_inventory(queue, source_runs=()):
    """Aggregate recorded payload hashes and retained run IDs, not unique pages."""
    accepted=[q for q in queue if q['status']=='accepted']
    hashes={}
    missing=Counter()
    outside=Counter()
    outside_runs=set()
    unknown_run=0
    known_runs=set(source_runs)
    for q in accepted:
        fmt=q['format']
        digest=q.get('sha256')
        if isinstance(digest,str) and re.fullmatch(r'[a-f0-9]{64}',digest):
            hashes.setdefault(fmt,set()).add(digest)
        else:
            missing[fmt]+=1
        if q.get('retained'):
            run=q.get('retainedRun')
            if not isinstance(run,str) or not re.fullmatch(r'\d{1,20}',run):
                unknown_run+=1
            elif run not in known_runs:
                outside[fmt]+=1
                outside_runs.add(run)
    return {
        'distinctRecordedPayloadsByFormat':{k:len(v) for k,v in sorted(hashes.items())},
        'acceptedWithoutValidHashByFormat':dict(sorted(missing.items())),
        'retainedOutsideAssemblyByFormat':dict(sorted(outside.items())),
        'retainedOutsideAssemblyRunCount':len(outside_runs),
        'retainedWithoutValidRun':unknown_run,
    }

def snapshot(directory,ready,editorial,source_runs=()):
    result={'version':1,'publication':{'gameArticles':sum(x.get('topic')!='publisher-history' for x in ready.values()),'relatedArticles':sum(x.get('topic')=='publisher-history' for x in ready.values()),'fullOfficialPortalSections':0,'fullSites':0},'privatePrepared':{'html':sum(g['html'] for g in editorial['groups']),'nodes':sum(g['nodes'] for g in editorial['groups']),'asOf':editorial['asOf'],'groups':editorial['groups']},'cloud':None}
    if not directory:return result
    directory=Path(directory)
    if not (directory/'state.json').is_file():return result
    state_bytes=(directory/'state.json').read_bytes()
    state=json.loads(state_bytes)
    assert state['version']==1 and isinstance(state['queue'],dict)
    queue=list(state['queue'].values())
    statuses=Counter(q['status'] for q in queue)
    if set(statuses)-STATUSES:raise ValueError('unknown queue status')
    formats=Counter(q.get('format') for q in queue if q['status']=='accepted')
    if set(formats)-FORMATS:raise ValueError('unknown capture format')
    cloud={'queue':len(queue),'statusCounts':dict(statuses),'acceptedFormats':dict(formats),'retained':sum(bool(q.get('retained')) and q['status']=='accepted' for q in queue),'verifiedScopes':len(set(state['verifiedScopes'])),'cdxChecked':len(state['index']),'cdxComplete':sum(bool(x.get('complete')) for x in state['index'].values()),'checkpointCommit':None,'runId':None,'reportMatchesCheckpoint':False,'reportMatchMode':'missing'}
    cloud['activeScopePolicy']='official-site-first'
    cloud['officialQueueEntries']=sum(q.get('scope')=='pandorasaga.com/' for q in queue)
    cloud['deferredQueueEntries']=len(queue)-cloud['officialQueueEntries']
    cloud['acceptedUniqueUrls']=len({(q.get('scope'),q['url']) for q in queue if q['status']=='accepted'})
    if (directory/'commit.txt').is_file():
        value=(directory/'commit.txt').read_text().strip()
        if re.fullmatch(r'[a-f0-9]{40}',value):cloud['checkpointCommit']=value
    if (directory/'report.json').is_file():
        report=json.loads((directory/'report.json').read_text(encoding='utf-8'))
        mode=report_match(state_bytes,report,len(queue),dict(statuses))
        cloud['reportMatchMode']=mode
        cloud['reportMatchesCheckpoint']=mode=='sha256'
        if mode in ('sha256','legacy-counts-only'):
            run=str(report.get('sealedRun',''))
            if re.fullmatch(r'\d+',run):cloud['runId']=run
            cloud['lastCleanedHtml']=int(report.get('cleanPages',0))
        coverage_fields=('fanNavigationCoverageAttempts','fanNavigationCoverageAttemptedScopes')
        if mode=='sha256' and any(k in report for k in coverage_fields):
            if not all(type(report.get(k)) is int and 0<=report[k]<=2 for k in coverage_fields) or report[coverage_fields[0]]!=report[coverage_fields[1]]:
                raise ValueError('invalid fan navigation coverage attempt counts')
            cloud['lastFanNavigationCoverageAttempts']=report[coverage_fields[0]]
            cloud['lastFanNavigationCoverageAttemptedScopes']=report[coverage_fields[1]]
    cloud['pendingHtml']=sum(q['status']=='pending' and q['kind']=='page' for q in queue)
    cloud['pendingAssets']=sum(q['status']=='pending' and q['kind']=='asset' for q in queue)
    cloud['pendingAssetLanes']=dict(Counter(visual_asset_lane(q) for q in queue if q['status']=='pending' and q['kind']=='asset'))
    cloud['retryWithScheduledTime']=sum(q['status']=='retry' and bool(q.get('retryAfter')) for q in queue)
    cloud['navigationPrioritized']=sum(q['kind']=='page' and q['status'] in ('pending','retry') and bool(q.get('navigationReferenceCount')) for q in queue)
    cloud['fanVisualPrioritized']=sum(q['kind']=='asset' and q['status'] in ('pending','retry') and bool(q.get('fanVisualReferenceCount')) for q in queue)
    cloud['fanNavigationPrioritized']=sum(q['kind']=='page' and q['status'] in ('pending','retry') and bool(q.get('fanNavigationReferenceCount')) for q in queue)
    coverage=[q for q in queue if q['kind']=='page' and q['status'] in ('pending','retry') and q.get('fanNavigationCoverageReferenceCount')==1 and q.get('priority',0)>5]
    cloud['fanNavigationCoveragePrioritized']=len(coverage)
    cloud['fanNavigationCoverageScopes']=len({q['scope'] for q in coverage})
    until=state.get('serviceRetryAfter')
    if type(until) in (int,float) and until>0 and state.get('serviceStopCode') in (403,429,503):
        cloud['serviceStopCode']=state['serviceStopCode']
        cloud['serviceRetryAfter']=until
    cloud['inventory']=checkpoint_inventory(queue,source_runs)
    result['cloud']=cloud
    return result
def build_cloud_progress(root,ready,put,page,esc):
    editorial=json.loads((root/'data/editorial-progress.json').read_text(encoding='utf-8'))
    assembly=json.loads((root/'data/assembly-progress.json').read_text(encoding='utf-8'))
    data=snapshot(os.environ.get('WAYBACK_STATUS_DIR'),ready,editorial,assembly['sourceRunIds'])
    data['offlineAssembly']=assembly
    fan=json.loads((root/'data/fan-visual-priorities.json').read_text(encoding='utf-8'))
    data['fanVisualPriorities']={'nonOfficialHtmlChecked':fan['nonOfficialHtmlChecked'],'nonOfficialScopesChecked':fan['nonOfficialScopesChecked'],'eligibleResources':len(fan['rows']),'cssDependentResources':sum(bool(r['cssDependentPages']) for r in fan['rows']),'priorityResources':sum(r.get('priorityReferenceCount',r['referenceCount'])>=2 for r in fan['rows']),'headIconOnlyResources':sum(r.get('priorityReferenceCount',r['referenceCount'])==0 for r in fan['rows'])}
    fan_nav=json.loads((root/'data/fan-navigation-priorities.json').read_text(encoding='utf-8'))
    coverage=fan_nav.get('coverageRows',[]) if fan_nav['version']==2 else []
    data['fanNavigationPriorities']={'nonOfficialHtmlChecked':fan_nav['nonOfficialHtmlChecked'],'nonOfficialScopesChecked':fan_nav['nonOfficialScopesChecked'],'eligiblePageTargets':len(fan_nav['rows']),'eligibleCoveragePageTargets':len(coverage),'eligibleCoverageScopes':len({r['scope'] for r in coverage})}
    pub=data['publication'];p=data['privatePrepared'];c=data['cloud']
    rows=[('Полные опубликованные игровые статьи',pub['gameArticles']),('Связанные опубликованные исторические статьи',pub['relatedArticles']),('Полностью опубликованные разделы оригинального портала',pub['fullOfficialPortalSections']),('Полностью восстановленные сайты',pub['fullSites']),('Подготовленные HTML вне публичной библиотеки',p['html']),('Обработанные текстовые узлы этих HTML',p['nodes'])]
    body='<p>Технический отчёт, не библиотека готовых переводов. Данные разделены по этапам, а приватные переводы не считаются опубликованными.</p><p>Текущий этап — полное восстановление официального сайта на основе его последней подтверждённой рабочей версии. Восстановление и перевод остальных сайтов приостановлены; их материалы и очереди сохранены для следующего этапа.</p><h2>Публикация и подготовка</h2>'
    def table(rows):return '<div class="scroll"><table><thead><tr><th>Показатель</th><th>Количество</th></tr></thead><tbody>'+''.join('<tr><td>'+esc(k)+'</td><td>'+esc(v)+'</td></tr>' for k,v in rows)+'</tbody></table></div>'
    body+=table(rows)+'<p>Подготовленные файлы: отчёт по состоянию на '+esc(p['asOf'])+'. Возможны разные архивные снимки одной страницы и утраченные изображения.</p>'
    body+='<h2>Объединение уже полученных исходников</h2>'
    body+=table([('Проверенные облачные пакеты',len(assembly['sourceRunIds'])),('Собранные HTML',assembly['formats']['html']),('Области в приватной сборке',assembly['scopes']),('Страницы с восстановленными ссылками',assembly['improvedHtml']),('Неразрешённые ссылки до / после',str(assembly['unresolvedBefore'])+' / '+str(assembly['unresolvedAfter'])),('Исключённые архивные файлы',assembly['excludedCaptures'])])
    if assembly.get('directSourcePackages'):
        body+=table([('Прямые архивные пакеты',assembly['directSourcePackages']),('Всего пакетов в базовой сборке',len(assembly['sourceRunIds'])+assembly['directSourcePackages'])])
    body+='<p>'+esc(assembly['note'])+'</p>'
    topic=assembly.get('topicAudit')
    if topic:
        body+=table([('Подтверждённые снимки других игр вне сборки',topic['quarantinedCaptures']),('Исключённые неподтверждённые обнаружения',topic['removedUnverifiedDiscoveries']),('Сохранённые тематические адреса',topic['retainedDiscoveryUrls'])])
        body+='<p>'+esc(topic['note'])+'</p>'
    topic=assembly.get('slmoonTopicAudit')
    if topic:
        body+=table([('Снимки slmoon вне темы',topic['quarantinedCaptures']),('Исключённые неподтверждённые обнаружения slmoon',topic['removedUnverifiedDiscoveries']),('Сохранённые тематические адреса slmoon',topic['retainedDiscoveryUrls'])])
        body+='<p>'+esc(topic['note'])+'</p>'
    rep=assembly.get('reproducibility')
    if rep:
        body+=table([('Повторные побайтово совпавшие сборки исходников',rep['assemblyRuns']),('Повторные побайтово совпавшие сборки редакций',rep['reviewRuns']),('Исходные пакеты',rep['sourcePackages']),('Редакторские пакеты',rep['editorialBundles'])])
        body+='<p>'+esc(rep['note'])+'</p>'
    shared=assembly.get('sharedStaticRecovery')
    if shared:
        body+=table([('Повторно использовано общих статических файлов',shared['uniqueFiles']),('Областей с общими ресурсами',shared['scopeCount']),('HTML с восстановленными общими ресурсами',shared['htmlCount']),('Восстановленные пары HTML/ресурс',shared['distinctPageResourceReferences']),('Восстановленные элементы изображений',shared['restoredImageElements']),('Восстановленные подключения CSS',shared['restoredStylesheetLinks'])])
        body+='<p>'+esc(shared['note'])+'</p>'

    review=assembly.get('privateReview')
    if review:
        body+=table([('Повторно применённые русские редакции',review['appliedHtml']),('Текстовые узлы этих редакций',review['nodes']),('Изменившиеся хэши исходного HTML',review['changedSourceHash']),('Ручная проверка окончаний строк',review['manualLineEndingReviewHtml']),('Без применённого перевода в этой сборке',review['notAppliedInThisReview'])])
        body+='<p>'+esc(review['note'])+'</p>'
        if 'officialHtmlTranslated' in review:
            body+=table([('Официальные HTML с русской редакцией в этой сборке',str(review['officialHtmlTranslated'])+' / '+str(review['officialHtmlTotal']))])
            body+='<p>Только уже полученные официальные страницы этой сборки; не весь исторический портал и не публичные копии.</p>'
        workload=review.get('workload')
        if workload:
            body+=table([('Японские узлы в доступных исходниках сборки',workload['sourceNodes']),('Узлы без применённой русской редакции',workload['untranslatedNodes']),('Из них на проверенных ограниченных снимках',workload['limitedUntranslatedNodes']),('Ограниченные снимки без редакции',workload['limitedUntranslatedHtml'])])
            if 'limitedTranslatedHtml' in workload:
                body+=table([('Ограниченные снимки с редакцией доступного текста',workload['limitedTranslatedHtml']),('Обработанные узлы этих снимков',workload['limitedTranslatedNodes'])])
                body+='<p>Редактура доступного текста не восстанавливает скрытые записи, недоступные ответы или полную тему.</p>'
            body+='<p>Узлы считаются в полученных HTML, включая навигацию и текстовые атрибуты. Это объём доступного текста, а не процент восстановления всего исторического сайта; отсутствующий в снимке текст не учитывается.</p>'
        reuse=review.get('editorialReuse')
        if reuse:
            body+=table([('Узлы с единогласным точным вариантом (требуется проверка)',reuse['unanimous']),('Узлы с конфликтующими точными вариантами',reuse['conflicting']),('Узлы без точного совпадения',reuse['unmatched'])])
            body+='<p>'+esc(reuse['note'])+'</p>'
        asset_audit=review.get('assetDecodeAudit')
        if asset_audit:
            body+=table([('Полученные изображения и ICO с проверенным декодированием',asset_audit['images']),('Из них 1×1 пиксель',asset_audit['onePixelImages']),('Декодированные шрифты',asset_audit['fonts']),('Проверенные CSS',asset_audit['css']),('Файлы заглушек',asset_audit['placeholderFiles'])])
            if asset_audit.get('derivedImages'):
                body+=table([('Отдельно проверенные производные статические изображения',asset_audit['derivedImages'])])
            body+='<p>'+esc(asset_audit['note'])+'</p>'
        browser_audit=review.get('browserAudit')
        if browser_audit:
            labels={'offline-browser-blocked':'Браузер заблокирован политикой среды','offline-browser-incomplete':'Браузерная проверка не завершена','offline-browser-preflight-only':'Проверен только инвентарь','offline-browser-render-only':'Завершена браузерная проверка'}
            body+=table([('Браузерная проверка приватной сборки',labels[browser_audit['status']]),('HTML, проверенные по хэшу',browser_audit['expectedPages']),('HTML, отрисованные браузером',str(browser_audit['renderedPages'])+' / '+str(browser_audit['expectedPages'])),('Файлы ресурсов в проверенном инвентаре',browser_audit['inventoryAssetFiles'])])
            body+='<p>'+esc(browser_audit['note'])+'</p>'
        visuals=review.get('visual')
        if visuals:
            body+=table([('Элементы изображений в HTML',visuals['imageElements']),('Из них с заглушкой',visuals['placeholderImages']),('HTML с заглушками',visuals['pagesWithPlaceholders']),('Подключения CSS в HTML',visuals['stylesheetLinks']),('Проверено локальных ссылок на ресурсы',visuals['localAssetReferences']),('Отсутствующие локальные цели ресурсов',visuals['missingLocalAssetTargets']),('Пустые ссылки CSS',visuals['emptyCssReferences'])])
            body+='<p>'+esc(visuals['note'])+'</p>'
        navigation=review.get('navigation')
        if navigation:
            body+=table([('Проверено локальных переходов HTML',navigation['localHtmlLinks']),('Отсутствующие локальные цели',navigation['missingLocalHtmlTargets']),('Конфликтующие редакции',navigation['conflictingEditions'])])
            if 'fragmentLinks' in navigation:
                body+=table([('Якорные переходы',navigation['fragmentLinks']),('Разрешённые фрагменты',navigation['resolvedFragments']),('Отсутствующие фрагменты',navigation['missingFragments']),('HTML с отсутствующими фрагментами',navigation['pagesWithMissingFragments']),('Текстовые директивы без проверки',navigation['textFragmentDirectives'])])
            body+='<p>'+esc(navigation['note'])+'</p>'
        if 'reviewedPrunedHtml' in review:
            body+=table([('HTML с проверенной проекцией после очистки',review['reviewedPrunedHtml']),('Узлы редакции, удалённые при очистке',review['reviewedPrunedNodes'])])
        if 'verifiedEditorialBundles' in review:
            body+=table([('Проверено зашифрованных редакторских пакетов',review['verifiedEditorialBundles']),('Восстановлено страниц из этих пакетов',review['verifiedEditorialPages']),('Проверено узлов в пакетах',review['verifiedEditorialNodes']),('Ошибок восстановления пакетов',review['failedEditorialBundles'])])
    pilot=assembly.get('localStaticPilot')
    if pilot:
        body+='<h2>Дополнительная приватная сборка из локального исходного ZIP</h2>'
        if pilot['baseReviewSha256']!=review['navigation']['archiveSha256']:
            body+='<p>Исторический отдельный эксперимент; базовая редакторская сборка уже изменилась.</p>'
        body+=table([('Изображения в локальном дополнении',pilot['addedImages']),('CSS в локальном дополнении',pilot['addedCss']),('Совпадающие с базовой сборкой изображения',pilot.get('overlapImages',0)),('Совпадающие с базовой сборкой CSS',pilot.get('overlapCss',0)),('Дополнительные изображения относительно базовой сборки',pilot['addedImages']-pilot.get('overlapImages',0)),('Дополнительные CSS относительно базовой сборки',pilot['addedCss']-pilot.get('overlapCss',0)),('Сохранённые русские редакции',str(pilot['translatedHtml'])+' / '+str(pilot['html'])),('Заглушки изображений (до → после)',str(pilot['placeholderBefore'])+' → '+str(pilot['placeholderAfter'])),('Подключения CSS (до → после)',str(pilot['stylesheetBefore'])+' → '+str(pilot['stylesheetAfter'])),('Пустые ссылки CSS (до → после)',str(pilot['emptyCssBefore'])+' → '+str(pilot['emptyCssAfter'])),('Декодированные ресурсы',pilot['decodedAssets']),('Повторные совпавшие сборки',pilot['reviewRuns'])])
        body+='<p>'+esc(pilot['note'])+'</p>'
    media=assembly.get('derivedMediaPresentation')
    if media:
        body+=table([('Страницы с архивным фоном и явными датами снимков',media['extended']['backgroundPages']),('Отметки об утраченном оформлении карусели',media['extended']['carouselNotices']),('Найденные изображения из этой карусели',media['extended']['retainedCarouselArtwork'])])
        body+='<p>'+esc(media['note'])+'</p>'
    visual=assembly.get('visualRecovery')
    if visual:
        body+='<h2>Восстановление оригинального оформления</h2>'
        body+=table([('Проверено HTML официального портала',visual['officialHtmlChecked']),('HTML с подключённым сохранённым main.css',visual['officialHtmlWithRestoredMainCss']),('Недостающие ресурсы базовой сборки с повторяющимися зависимостями',visual['eligiblePriorityUrls']),('Из них через зависимости CSS',visual['priorityUrlsThroughCss'])])
        if 'extraPriorityUrls' in visual:
            body+=table([('Получают дополнительный приоритет очереди',visual['extraPriorityUrls']),('Вес уточнён по статическим CSS-селекторам',visual['reducedDependencyWeights'])])
        if 'basePriorityUrlsResolvedByLocalSupplement' in visual:
            body+=table([('Из них уже восстановлены в расширенной сборке',visual['basePriorityUrlsResolvedByLocalSupplement']),('Остаются отсутствующими в расширенной сборке',visual['extendedMissingPriorityUrls'])])
        body+='<p>'+esc(visual['note'])+'</p>'
    fv=data['fanVisualPriorities']
    body+=table([('Проверено HTML других сайтов',fv['nonOfficialHtmlChecked']),('Проверено областей других сайтов',fv['nonOfficialScopesChecked']),('Недостающие общие ресурсы других сайтов',fv['eligibleResources']),('Из них через зависимости CSS',fv['cssDependentResources']),('Сохранённые приоритетные ресурсы следующего этапа',fv['priorityResources']),('Только иконки вкладок, без дополнительного приоритета',fv['headIconOnlyResources'])])
    body+='<p>Счётчики зависимостей и прежние веса других сайтов сохранены. Они не запускают запросы во время официального этапа. Доказанные иконки вкладок из исходного head, которые просмотрщик не отображает, не имеют дополнительного веса.</p>'
    fn=data['fanNavigationPriorities']
    body+=table([('Недостающие внутренние страницы других сайтов с несколькими входящими переходами',fn['eligiblePageTargets'])])
    body+=table([('Связанные кандидаты для сайтов с одним HTML',fn['eligibleCoveragePageTargets']),('Сайты с одним HTML и такими кандидатами',fn['eligibleCoverageScopes'])])
    body+='<p>Кандидаты развития других сайтов сохранены для последующего этапа. До завершения официального сайта их очереди и приоритеты не обрабатываются, запросы на них не выделяются.</p>'
    previous=assembly.get('previousReview')
    if previous:
        body+='<p>Предыдущая независимая проверка: '+esc(previous['appliedHtml'])+' из '+esc(previous['assembledHtml'])+' HTML; '+esc(previous['nodes'])+' узлов. Не суммировать проверки разных сборок.</p>'
    body+='<h2>Облачная очередь</h2>'
    if c:
        body+=table([('Сохранённые записи очереди',c['queue']),('Записи официального этапа',c['officialQueueEntries']),('Отложенные записи других сайтов',c['deferredQueueEntries']),('Принятые снимки HTML',c['acceptedFormats'].get('html',0)),('Принятые снимки всех форматов',c['statusCounts'].get('accepted',0)),('Разные принятые адреса в пределах областей',c['acceptedUniqueUrls']),('Принятые снимки с сохранённым пакетом',c['retained']),('Ожидающие HTML',c['pendingHtml']),('Ожидающие ресурсы',c['pendingAssets']),('Повторные попытки',c['statusCounts'].get('retry',0)),('С заданным сроком повтора',c['retryWithScheduledTime']),('Неразрешённые',c['statusCounts'].get('unresolved',0)),('Отклонены языком/темой',c['statusCounts'].get('rejected-language',0)+c['statusCounts'].get('rejected-topic',0)),('Области сайтов',c['verifiedScopes']),('CDX завершено / проверялось',str(c['cdxComplete'])+' / '+str(c['cdxChecked']))])
        body+='<p>Общие статусы включают отложенные записи. Несколько снимков одного URL сохраняются отдельно и не считаются разными страницами. Ни получение снимка, ни его сохранение не означает завершённый перевод.</p>'
        inv=c['inventory']
        hashes=inv['distinctRecordedPayloadsByFormat']
        missing=inv['acceptedWithoutValidHashByFormat']
        outside=inv['retainedOutsideAssemblyByFormat']
        body+=table([('Различные SHA-256 исходных HTML',hashes.get('html',0)),('Различные SHA-256 по форматам (сумма)',sum(hashes.values())),('Принятые адреса без корректного SHA-256',sum(missing.values())),('Сохранённые адреса из пачек вне текущей сборки',sum(outside.values())),('Из них HTML',outside.get('html',0)),('Пачки вне текущей сборки',inv['retainedOutsideAssemblyRunCount']),('Сохранённые адреса без корректного ID пачки',inv['retainedWithoutValidRun'])])
        body+='<p>Хэши взяты из checkpoint: совпадающие байты одного формата не считаются разными полезными нагрузками. Разные хэши не доказывают уникальность страницы. Пачки вне сборки определяются по retainedRun и списку sourceRunIds; это не подтверждает расшифровку, тематическую пригодность или отсутствие совместимой редакции.</p>'
        lanes=c['pendingAssetLanes']
        body+=table([('Ожидающие стили и шрифты',lanes.get('layout',0)),('Ожидающие изображения',lanes.get('image',0)),('Прочие ожидающие ресурсы',lanes.get('inert-or-unknown',0)),('Полученные CSS',c['acceptedFormats'].get('css',0)),('Полученные шрифты',c['acceptedFormats'].get('font',0)),('Полученные изображения',c['acceptedFormats'].get('image',0))])
        body+=table([('Приоритетные цели навигации официального сайта в очереди',c['navigationPrioritized']),('Отложенные приоритетные цели навигации других сайтов',c['fanNavigationPrioritized']),('Отложенные приоритетные общие ресурсы других сайтов',c['fanVisualPrioritized'])])
        body+=table([('Кандидаты развития сайтов с одним HTML в очереди',c['fanNavigationCoveragePrioritized']),('Сайты с такими кандидатами в очереди',c['fanNavigationCoverageScopes'])])
        if 'lastFanNavigationCoverageAttempts' in c:
            body+=table([('Выделенные попытки для сайтов с одним HTML в последнем связанном запуске',c['lastFanNavigationCoverageAttempts']),('Разные сайты в этих попытках',c['lastFanNavigationCoverageAttemptedScopes'])])
        if c.get('serviceRetryAfter'):
            try:until=datetime.fromtimestamp(c['serviceRetryAfter'],timezone.utc).isoformat()
            except (ValueError,OverflowError,OSError):until=str(c['serviceRetryAfter'])
            body+='<p>Последняя сохранённая сервисная пауза HTTP '+esc(c['serviceStopCode'])+': не ранее '+esc(until)+'. Это срок следующей допустимой попытки, а не гарантия доступности.</p>'
        if c['checkpointCommit']:body+='<p>Снимок очереди: <code>'+esc(c['checkpointCommit'])+'</code></p>'
        if c['runId']:
            label='Последняя пачка, связанная с checkpoint по SHA-256' if c['reportMatchesCheckpoint'] else 'Пачка из старого отчёта, совпавшего только по счётчикам'
            body+='<p>'+esc(label)+': <a href="https://github.com/bonaqu/Pandora-Saga-JP-Research-Archive-RU/actions/runs/'+esc(c['runId'])+'">'+esc(c['runId'])+'</a>.</p>'
        if c['reportMatchMode']=='legacy-counts-only':
            body+='<p>Старый отчёт не содержит SHA-256 снимка очереди; точное соответствие не подтверждено.</p>'
        elif not c['reportMatchesCheckpoint']:
            body+='<p>Итоговый отчёт отсутствует или не совпал с checkpoint; приведены только счётчики очереди.</p>'
    else:body+='<p>Checkpoint не предоставлен этой сборке. Не считать отсутствие данных нулём.</p>'
    body+='<p>WIKIWIKI исключена из дальнейшего поиска. <a href="library.html">Открыть опубликованные страницы</a> · <a href="cloud-progress.json">Машиночитаемый статус</a>.</p>'
    put('cloud-progress.html',page('Состояние облачного восстановления и публикации',body))
    put('cloud-progress.json',json.dumps(data,ensure_ascii=False,indent=2))
