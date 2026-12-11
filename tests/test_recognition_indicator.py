"""Static contracts for the recognition readiness notice and loading indicator."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_JS = (ROOT / 'windows-app/ui/app.js').read_text(encoding='utf-8')
INDEX = (ROOT / 'windows-app/ui/index.html').read_text(encoding='utf-8')
DESKTOP_CSS = (ROOT / 'design-system/desktop.css').read_text(encoding='utf-8')


def test_notice_ids_and_attention_rule_are_preserved():
    for marker in ['id="bootstrap-notice"', 'id="bootstrap-message"', 'id="prepare-speech"', 'data-state="checking"']:
        assert marker in INDEX
    assert '#bootstrap-notice:not([data-state=attention]){display:none}' in DESKTOP_CSS
    assert "$('prepare-speech').onclick=" in APP_JS


def test_plain_loading_notice_is_shown_only_on_new_record():
    # Hidden on records/diagnostics while scope is "new"; settings never shows it.
    assert "notice.hidden=view==='settings'||(view!=='new'&&notice.dataset.scope==='new')" in APP_JS
    assert "placeBootstrapNotice(c.preparing?'new':'all')" in APP_JS
    # showView re-applies the rule on every navigation.
    show_view = APP_JS[APP_JS.index('function showView('):APP_JS.index("window.addEventListener('hashchange'")]
    assert 'placeBootstrapNotice();' in show_view
    assert "$('bootstrap-notice').hidden=view==='settings'" not in APP_JS


def test_component_operations_and_storage_keep_the_notice_on_every_page():
    component = APP_JS[APP_JS.index('if(data.active){const active=data.components.find'):]
    assert component.index("placeBootstrapNotice('all')") < component.index("$('bootstrap-message').textContent")
    assert "if(data.active||data.restart_required){$('start').disabled=true;placeBootstrapNotice('all')" in APP_JS


def test_loading_phrases_live_in_one_list_with_a_calm_fallback():
    phrases = APP_JS[APP_JS.index('const LOADING_PHRASES=['):]
    phrases = phrases[:phrases.index('];')]
    for phrase in ['Разминаем нейроны…', 'Наливаем модели кофе…', 'Почти проснулись…']:
        assert phrase in phrases
    assert 'LOADING_CALM_AFTER=60' in APP_JS
    assert 'Первый запуск на нейропроцессоре бывает долгим, это нормально' in APP_JS
    assert 'Не удалось загрузить модель распознавания' in APP_JS
    assert 'Готовим распознавание…' not in APP_JS and 'Подготавливаем распознавание…' not in APP_JS


def test_timer_starts_once_and_one_interval_is_cleared_when_loading_ends():
    set_loading = APP_JS[APP_JS.index('function setLoading('):APP_JS.index('function showLoading(')]
    assert set_loading.count('setInterval(') == 1
    assert 'if(!loadingTimer)loadingTimer=setInterval(paintLoading,1000)' in set_loading
    assert 'if(!active){clearInterval(loadingTimer);loadingTimer=0;loadingSince=0;' in set_loading
    assert 'else if(!loadingSince)loadingSince=Date.now()' in set_loading  # polls do not reset it
    assert 'since*1000' in set_loading  # backend start time wins when known
    assert APP_JS.count('setInterval(paintLoading') == 1
    assert 'setLoading(c.preparing,c.preparing_since,' in APP_JS
    assert "setLoading(false);systemStatus(d.npu.ready&&d.ffmpeg)" in APP_JS


def test_screen_reader_hears_constant_text_and_reduced_motion_freezes_phrase():
    show = APP_JS[APP_JS.index('function showLoading('):APP_JS.index('function systemStatus(')]
    assert "if(target.querySelector('.loading-phrase'))return;" in show  # built once, polls stay quiet
    assert "spoken.className='visually-hidden';spoken.textContent=LOADING_TEXT" in show
    assert "node.setAttribute('aria-hidden','true')" in show
    assert "const LOADING_TEXT='Загружаем модель распознавания'" in APP_JS
    assert "if(!motionAllowed())return LOADING_TEXT+'…'" in APP_JS
    assert "showLoading($('system-status'))" in APP_JS and "showLoading($('bootstrap-message'))" in APP_JS
    assert 'role="status"' in INDEX[INDEX.index('id="system-status"') - 40:INDEX.index('id="system-status"') + 40]


def test_header_indicator_fits_and_narrow_windows_show_only_the_timer():
    assert '.loading-phrase{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}' in DESKTOP_CSS
    assert '.loading-time{flex:none' in DESKTOP_CSS
    assert '@media(max-width:800px){.desktop-header #system-status .loading-phrase' in DESKTOP_CSS
    assert '@media(prefers-reduced-motion:reduce){.loading-glyph,.loading-glyph::before{animation:none}' in DESKTOP_CSS
    assert '@keyframes vd-loading-shape{' in DESKTOP_CSS and 'var(--vd-speaker-8)' in DESKTOP_CSS
    assert "glyph.className='loading-glyph';glyph.style.animationDelay=-(Math.random()" in APP_JS
    assert 'for(const node of [glyph,phrase,separator,time])node.setAttribute' in APP_JS
    assert ':has(.dot.good),.desktop-header .system-summary:has(.dot.pending){display:none}' in DESKTOP_CSS


def test_compute_snapshot_reports_preparation_start_only_while_loading(tmp_path, monkeypatch):
    import importlib.util
    import sys
    import threading
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location('indicator_compute', ROOT / 'windows-app/compute.py')
    compute = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(compute)
    manager = compute.ComputeManager({'workspace': str(tmp_path / 'ws'), 'npu_worker_directory': str(tmp_path / 'npu')}, tmp_path)
    monkeypatch.setattr(manager, 'capabilities', lambda: {name: {'ready': False} for name in ['NPU', 'GPU', 'CPU']})
    release, started = threading.Event(), threading.Event()

    def make_plan(requested, on_attempt=None):
        started.set()
        release.wait(5)
        raise compute.BackendUnavailable('нет устройства')
    monkeypatch.setattr(manager, 'make_plan', make_plan)
    assert manager.snapshot()['preparing_since'] is None
    monkeypatch.setattr(compute.time, 'time', lambda: 1000.0)
    manager.prepare()
    assert started.wait(5)
    state = manager.snapshot()
    assert state['preparing'] is True and state['preparing_since'] == 1000.0
    assert manager.prepare() == {'status': 'loading'}  # a second request keeps the original start
    assert manager.snapshot()['preparing_since'] == 1000.0
    release.set()
    for _ in range(100):
        if not manager.preparing:
            break
        threading.Event().wait(.05)
    state = manager.snapshot()
    assert state['preparing'] is False and state['preparing_since'] is None
    assert state['error'] == 'нет устройства'


def test_device_phrases_follow_the_attempted_device_and_fallback():
    assert "const DEVICE_PHRASES={NPU:'Будим нейропроцессор…',GPU:'Будим видеокарту…',CPU:'Будим процессор…'}" in APP_JS
    assert "const FALLBACK_PHRASES={GPU:'Зовём на помощь видеокарту…',CPU:'Зовём на помощь процессор…'}" in APP_JS
    assert 'c.preparing_device,c.preparing_fallback);' in APP_JS
    phrase = APP_JS[APP_JS.index('function loadingPhrase('):APP_JS.index('function paintLoading(')]
    # No motion (OS setting or the switch) and the calm phrase still win over device phrases.
    assert phrase.index('motionAllowed') < phrase.index('LOADING_CALM_AFTER') < phrase.index('DEVICE_PHRASES')
    assert 'if(turn%3===0)return device;' in phrase
    assert '!Object.values(DEVICE_PHRASES).includes(phrase)' in phrase  # no NPU joke while the CPU loads
    set_loading = APP_JS[APP_JS.index('function setLoading('):APP_JS.index('function showLoading(')]
    assert 'if(device&&device!==loadingDevice){loadingTurnFrom=Date.now();loadingDevice=device;}' in set_loading
    assert "loadingDevice='';loadingFallback=false;loadingTurnFrom=0;return;}" in set_loading
    assert 'Переключились на другое устройство, загрузка продолжается' in set_loading


def test_plan_reports_each_attempted_device_in_order(tmp_path, monkeypatch):
    from video_descriptor import local_backends
    attempts = []

    def ensure(backend, runtime):
        if backend['device'] != 'CPU':
            raise local_backends.BackendUnavailable(backend['device'] + ': нет')
        return {'model_sha256': 'x'}
    monkeypatch.setattr(local_backends, 'ensure_backend', ensure)
    monkeypatch.setattr(local_backends, 'record', lambda *a, **k: None)
    monkeypatch.setattr(local_backends, 'candidates', lambda requested, caps: ['NPU', 'GPU', 'CPU'])
    backends = {name: {'device': name} for name in ['NPU', 'GPU', 'CPU']}
    result = local_backends.plan('AUTO', {}, backends, tmp_path, on_attempt=attempts.append)
    assert attempts == ['NPU', 'GPU', 'CPU'] and result['selected'] == 'CPU'
    assert local_backends.plan('AUTO', {}, backends, tmp_path)['selected'] == 'CPU'  # callback is optional


def test_compute_snapshot_reports_attempted_device_and_fallback(tmp_path, monkeypatch):
    import importlib.util
    import sys
    import threading
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location('indicator_compute_device', ROOT / 'windows-app/compute.py')
    compute = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(compute)
    manager = compute.ComputeManager({'workspace': str(tmp_path / 'ws'), 'npu_worker_directory': str(tmp_path / 'npu')}, tmp_path)
    monkeypatch.setattr(manager, 'capabilities', lambda: {name: {'ready': False} for name in ['NPU', 'GPU', 'CPU']})
    steps = [threading.Event() for _ in range(3)]
    seen = [threading.Event() for _ in range(3)]

    def make_plan(requested, on_attempt=None):
        for index, device in enumerate(['NPU', 'CPU']):
            on_attempt(device)
            seen[index].set()
            steps[index].wait(5)
        raise compute.BackendUnavailable('нет устройства')
    monkeypatch.setattr(manager, 'make_plan', make_plan)
    idle = manager.snapshot()
    assert idle['preparing_device'] is None and idle['preparing_fallback'] is False
    manager.prepare()
    assert seen[0].wait(5)
    state = manager.snapshot()
    assert state['preparing_device'] == 'NPU' and state['preparing_fallback'] is False
    steps[0].set()
    assert seen[1].wait(5)
    state = manager.snapshot()
    assert state['preparing_device'] == 'CPU' and state['preparing_fallback'] is True
    steps[1].set()
    for _ in range(100):
        if not manager.preparing:
            break
        threading.Event().wait(.05)
    state = manager.snapshot()
    assert state['preparing_device'] is None and state['preparing_fallback'] is False
    assert manager.preparing_device is None
