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
    assert 'if(!active){clearInterval(loadingTimer);loadingTimer=0;loadingSince=0;return;}' in set_loading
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
    assert "if(reducedMotion?.matches)return LOADING_TEXT+'…'" in APP_JS
    assert "showLoading($('system-status'))" in APP_JS and "showLoading($('bootstrap-message'))" in APP_JS
    assert 'role="status"' in INDEX[INDEX.index('id="system-status"') - 40:INDEX.index('id="system-status"') + 40]


def test_header_indicator_fits_and_narrow_windows_show_only_the_timer():
    assert '.loading-phrase{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}' in DESKTOP_CSS
    assert '.loading-time{flex:none' in DESKTOP_CSS
    assert '@media(max-width:800px){.desktop-header #system-status .loading-phrase' in DESKTOP_CSS
    assert '@media(prefers-reduced-motion:reduce){.dot.loading{animation:none}}' in DESKTOP_CSS
    assert ':has(.dot.good),.desktop-header .system-summary:has(.dot.pending){display:none}' in DESKTOP_CSS
