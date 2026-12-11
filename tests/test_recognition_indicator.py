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
