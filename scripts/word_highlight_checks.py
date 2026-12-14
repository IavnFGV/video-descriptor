"""Highlight of the word being spoken on a disposable recording fixture (issue #20).

Synthetic word times only: `original` was recognised with words, `notes-b` is a version made from it
(no words.json of its own) with an edited, a rewritten and an ambiguous reply, `article-a` has reply
timing and a words.json that holds whole replies, `long` has 5000 replies. Playback is simulated by a
stubbed currentTime/paused. No inference, no real media.
"""
import json
import time
from pathlib import Path

FEED = '#speech-feed'
LONG = 5000
WORDS = 14
STUB = '''(()=>{const v=document.querySelector('#process-video');let t=0,paused=true;
  Object.defineProperty(v,'currentTime',{configurable:true,get:()=>t,set:x=>{t=x}});
  Object.defineProperty(v,'paused',{configurable:true,get:()=>paused});
  window.playTo=x=>{t=x;v.dispatchEvent(new Event('timeupdate'))};
  window.setTime=x=>{t=x};
  window.setPlaying=on=>{paused=!on;v.dispatchEvent(new Event(on?'play':'pause'))};})()'''
COUNT = '''(()=>{const base=window.fetch;window.wordRequests=[];window.fetch=(url,options)=>{
  if(String(url).startsWith('/api/speech-words'))wordRequests.push(String(url));return base(url,options)}})()'''
EDITS = {1: 'Реплика 1. Сверка синхронизации и всех правок.', 2: 'Совсем другой текст, набранный вручную.', 3: 'да нет конечно'}
SPOKEN = {3: 'да да нет конечно'}


def spoken(index, text, start, step=2.0, length=1.5):
    return [{'start': start + i * step, 'end': start + i * step + length, 'text': word, 'speaker': 'Без разметки'}
            for i, word in enumerate(SPOKEN.get(index, text).split())]


def prepare(root, write_json, names=('original', 'notes-b', 'article-a')):
    output = Path(root) / 'output'
    original, derived, plain = (output / name for name in names)

    def load(path):
        return json.loads(path.read_text(encoding='utf-8'))
    rows = load(original / 'speech.json')['segments']
    words = [word for i, row in enumerate(rows) for word in spoken(i, row['text'], row['start'])]
    write_json(original / 'words.json', words)
    write_json(original / 'speech.json', {**load(original / 'speech.json'), 'engine': 'whisper'})
    write_json(derived / 'manifest.json', {**load(derived / 'manifest.json'), 'version_of': original.name})
    write_json(derived / 'transcript-edits.json', {'translations': {}, 'segments': [
        {**row, 'text': EDITS.get(i, row['text'])} for i, row in enumerate(rows)]})
    write_json(plain / 'speech.json', {**load(plain / 'speech.json'), 'timing': 'segment'})
    write_json(plain / 'words.json', rows)
    vocabulary = ['модель', 'пишет', 'слова', 'подряд', 'чтобы', 'текст', 'читался', 'как', 'обычная', 'речь', 'человека', 'на', 'записи']
    many = [{'id': f's{i}', 'start': i * 6, 'end': i * 6 + 5.9, 'speaker': 'speaker_1',
             'text': ' '.join([f'Реплика{i}', *vocabulary[:WORDS - 1]])} for i in range(LONG)]
    for name, timing in (('long', 'word'), ('long-plain', 'segment')):  # the second is the cost without the feature
        (output / name).mkdir()
        write_json(output / name / 'manifest.json', {'video': load(original / 'manifest.json')['video'], 'processed_duration': LONG * 6})
        write_json(output / name / 'speech.json', {'folder': name, 'status': 'done', 'engine': 'whisper', 'timing': timing,
                                                   'segments': many, 'speaker_names': {'speaker_1': 'Саша'}, 'created': 1})
    write_json(output / 'long' / 'words.json', [word for i, row in enumerate(many) for word in spoken(i, row['text'], row['start'], .42, .4)])


def run(c, wait_for, out):
    evaluate = c.evaluate

    def frames():
        evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')

    def word():
        return evaluate('[...CSS.highlights.get("vd-word")].map(r=>r.toString()).join("|")')

    def at(seconds):
        evaluate(f'playTo({seconds})')
        frames()
        return word()

    def select(folder):
        evaluate(f'recordingSelection.select({{folder:{json.dumps(folder)}}})')
        wait_for(lambda: evaluate(f'document.querySelector("#recording-speech").value==={json.dumps(folder)}'
                                  '&&!!document.querySelector("#speech-feed .utterance")'), timeout=60)

    def metrics():
        c.call('Performance.enable')
        rows = {item['name']: item['value'] for item in c.call('Performance.getMetrics')['metrics']}
        return {key: rows[key] for key in ('TaskDuration', 'ScriptDuration', 'LayoutDuration', 'RecalcStyleDuration')}

    wait_for(lambda: evaluate('!!document.querySelector("#speech-feed .utterance")'), timeout=20)
    c.click('#workspace-tab-transcript')
    evaluate(STUB)
    evaluate(COUNT)
    select('notes-b')
    wait_for(lambda: evaluate('wordHighlight.state().available'), timeout=20)

    # Nothing is requested before playback; a version reads the words of the recognition it was made from.
    assert evaluate('wordRequests.length') == 0
    evaluate('setPlaying(true)')
    wait_for(lambda: evaluate('wordHighlight.state().loaded') > 0)
    evaluate('setPlaying(false)')
    evaluate('window.feedNodes=[...document.querySelectorAll("#speech-feed *")];window.feedMutations=0;'
             'window.feedObserver=new MutationObserver(list=>feedMutations+=list.filter(x=>x.type==="childList").length);'
             'feedObserver.observe(document.querySelector("#speech-feed"),{childList:true,subtree:true})')
    assert at(0.1) == 'Реплика' and at(2.1) == '0.'
    assert at(1.8) == '', 'a pause of half a second between words is not filled'
    assert at(4.5) == 'Проверка' and at(6.2) == 'синхронизации'
    assert at(25) == '', 'after the last word'
    # An edited reply: recognised words stay, changed and added ones are never highlighted.
    edited = {34: '', 36: 'синхронизации', 38: 'и', 40: 'правок.', 30: 'Реплика', 32: '1.'}
    assert {second: at(second + .2) for second in edited} == edited
    assert [at(60 + i * 2 + .2) for i in range(6)] == [''] * 6, 'a rewritten reply is left alone'
    # «да» could be either of two spoken words, so only the certain words are used.
    assert [at(90 + i * 2 + .2) for i in range(4)] == ['', '', 'нет', 'конечно']
    assert at(6.2) == 'синхронизации', 'moving back works'
    assert evaluate('feedMutations===0&&[...document.querySelectorAll("#speech-feed *")].every((n,i)=>n===feedNodes[i])'), 'no re-render'
    assert evaluate('wordRequests.length') == 1

    # Together with search matches: both stay registered, search is painted on top.
    evaluate('transcriptFind.open(false);document.querySelector("#find-query").value="синхронизации";'
             'document.querySelector("#find-query").dispatchEvent(new Event("input"))')
    frames()
    assert at(36.2) == 'синхронизации'
    layers = evaluate('["vd-word","vd-find","vd-find-current"].map(n=>[CSS.highlights.get(n).size,CSS.highlights.get(n).priority])')
    assert layers[0] == [1, -1] and layers[1][0] > 10 and layers[2] == [1, 1], layers
    c.screenshot(out / 'word-highlight-find.png')
    evaluate('transcriptFind.close()')

    # The active reply, paragraphs, translation view.
    at(4.5)
    evaluate('document.querySelector("#speech-feed").scrollTop=0')
    assert evaluate('document.querySelector("#speech-feed .utterance.active").dataset.speechIndex') == '0'
    for width in (1000, 1440):
        c.call('Emulation.setDeviceMetricsOverride', width=width, height=900, deviceScaleFactor=1, mobile=False)
        evaluate('document.querySelector("#stage-speech").scrollIntoView({block:"start",behavior:"instant"})')
        frames()
        assert word() == 'Проверка'
        c.screenshot(out / f'word-highlight-{width}.png')
    evaluate('document.documentElement.dataset.transcriptDisplay="paragraphs"')
    assert at(36.2) == 'синхронизации'
    c.screenshot(out / 'word-highlight-paragraphs.png')
    evaluate('delete document.documentElement.dataset.transcriptDisplay')
    previous = evaluate('document.body.dataset.subtitles')
    for mode in ('ru', 'both'):
        evaluate(f'document.body.dataset.subtitles={json.dumps(mode)}')
        assert at(4.5) == 'Проверка'
        assert evaluate('[...CSS.highlights.get("vd-word")].every(r=>!r.startContainer.parentElement.matches(".subtitle-ru"))')
    evaluate(f'document.body.dataset.subtitles={json.dumps(previous)}')

    # Forced colours and reduced motion keep the state and add no animation.
    c.call('Emulation.setEmulatedMedia', features=[{'name': 'forced-colors', 'value': 'active'}, {'name': 'prefers-reduced-motion', 'value': 'reduce'}])
    assert at(4.5) == 'Проверка'
    c.screenshot(out / 'word-highlight-forced.png')
    c.call('Emulation.setEmulatedMedia', features=[])

    # An open inline editor has no highlight; closing it brings the highlight back without a tick.
    c.click(f'{FEED} .utterance:nth-child(1) [data-quick-reply]')
    wait_for(lambda: evaluate('speechReplyEditing()'))
    frames()
    assert word() == '' and at(6.2) == ''
    evaluate('document.querySelector(".quick-reply-editor textarea").dispatchEvent(new KeyboardEvent("keydown",{key:"Escape",bubbles:true}))')
    frames()
    assert word() == 'синхронизации'
    # A saved edit re-renders the list; the new text is matched again.
    c.click(f'{FEED} .utterance:nth-child(1) [data-quick-reply]')
    wait_for(lambda: evaluate('speechReplyEditing()'))
    evaluate('document.activeElement.select()')
    c.call('Input.insertText', text='Реплика 0. Проверка звука и правок.')
    evaluate('document.activeElement.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",ctrlKey:true,bubbles:true}))')
    wait_for(lambda: evaluate('!speechReplyEditing()&&document.querySelector("#speech-feed .subtitle-original").textContent.includes("звука")'), timeout=10)
    frames()
    assert word() == '' and at(8.2) == 'и' and at(4.2) == 'Проверка'

    # Reply timing: no request and no highlight although words.json exists.
    select('article-a')
    evaluate('setPlaying(true)')
    frames()
    assert at(4.5) == '' and evaluate('[wordHighlight.state().available,wordRequests.length]') == [False, 1]
    evaluate('setPlaying(false)')

    # 5000 replies: cost of the lookup and of simulated playback.
    select('long')
    wait_for(lambda: evaluate('document.querySelectorAll("#speech-feed .utterance").length') == LONG, timeout=90)
    load_ms = evaluate('(async()=>{const a=performance.now();setPlaying(true);while(!wordHighlight.state().loaded)await new Promise(r=>setTimeout(r,1));setPlaying(false);return performance.now()-a})()')
    size = evaluate('fetch("/api/speech-words?folder=long").then(r=>r.text()).then(t=>t.length)')
    frames()
    cost = evaluate(f'''(()=>{{let calls=0,worst=0;const a=performance.now();
      for(let t=12000;t<12600;t+=1/60){{setTime(t);const b=performance.now();wordHighlight.update();worst=Math.max(worst,performance.now()-b);calls++}}
      const sequential=performance.now()-a,s=performance.now();
      for(let i=0;i<500;i++){{setTime((i*7919%{LONG})*6+1);wordHighlight.update()}}
      return {{calls,perCallUs:sequential/calls*1000,worstMs:worst,seekMs:(performance.now()-s)/500}}}})()''')
    assert evaluate('wordHighlight.state().word') != ''
    assert cost['perCallUs'] < 200 and cost['worstMs'] < 16 and cost['seekMs'] < 8, cost

    def playback():
        # Five seconds of ordinary frames; timeupdate four times a second as in the browser.
        evaluate('recordingUI.pauseLink();setPlaying(true);playTo(15000)')
        frames()
        before = metrics()
        painted = evaluate('''(async()=>{const start=performance.now(),seen=new Set();let last=0;
          while(performance.now()-start<5000){const t=15000+(performance.now()-start)/1000;setTime(t);
            if(t-last>=.25){last=t;playTo(t)}
            await new Promise(r=>requestAnimationFrame(r));seen.add(wordHighlight.state().word)}return seen.size})()''')
        after = metrics()
        evaluate('setPlaying(false)')
        return painted, {key: round((after[key] - before[key]) * 200, 2) for key in after}  # ms per second
    painted, with_words = playback()
    assert painted > 8, painted
    select('long-plain')
    wait_for(lambda: evaluate('document.querySelectorAll("#speech-feed .utterance").length') == LONG, timeout=90)
    painted, without = playback()
    assert painted == 1 and not evaluate('wordHighlight.state().available')
    print('Measured on', LONG, 'replies:', json.dumps({
        'words': LONG * WORDS, 'response_bytes': size, 'load_ms': round(load_ms), **{k: round(v, 3) for k, v in cost.items()},
        'ms_per_second_with': with_words, 'ms_per_second_without': without}), flush=True)
    errors = [item for item in evaluate('window.uiErrors') if not item.startswith('ResizeObserver loop')]
    assert errors == [], errors

    # A browser without the API: the page works, the module is absent and asks for nothing.
    c.call('Page.addScriptToEvaluateOnNewDocument', source='delete window.Highlight;window.wordRequests=[];'
           '{const base=window.fetch;window.fetch=(u,o)=>{if(String(u).startsWith("/api/speech-words"))wordRequests.push(u);return base(u,o)}}')
    evaluate('window.oldWordPage=true;location.href="/create?folder=original&stage=speech"')
    wait_for(lambda: evaluate('!window.oldWordPage&&document.readyState==="complete"&&!!document.querySelector("#speech-feed .utterance")'), timeout=35)
    evaluate('document.querySelector("#process-video").dispatchEvent(new Event("play"))')
    time.sleep(.3)
    assert evaluate('[typeof window.wordHighlight,wordRequests.length,window.uiErrors.length]') == ['undefined', 0, 0]
    print('PASS: words from the source recognition, edited/rewritten/ambiguous replies, pauses, search layers, paragraphs,'
          ' translation, forced colours, inline editor, saved edit, reply timing off, 5000 replies, no Highlight API', flush=True)
