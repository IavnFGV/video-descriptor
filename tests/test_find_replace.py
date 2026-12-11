"""Static guarantees for transcript find and replace; behaviour runs in verify-recording-ui.py --find-replace-only."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'video_descriptor/assets'


def test_module_is_served_and_loaded_after_the_editor_and_recording_controller():
    html = (ASSETS / 'create.html').read_text(encoding='utf-8')
    order = [html.index(f'/studio-assets/{name}') for name in ['speech-edit.js', 'recording.js', 'find-replace.js']]
    assert order == sorted(order)
    assert "'find-replace.js'" in (ROOT / 'video_descriptor/serve.py').read_text(encoding='utf-8')
    # File reports stay read-only and keep the browser's own find.
    assert 'find-replace.js' not in (ROOT / 'video_descriptor/report.py').read_text(encoding='utf-8')


def test_highlights_and_writes_go_through_shared_paths():
    js = (ASSETS / 'find-replace.js').read_text(encoding='utf-8')
    assert "CSS.highlights.set('vd-find',all)" in js and "CSS.highlights.set('vd-find-current',current)" in js
    # No own requests, logging or storage of the search text; saving is speech-edit.js's job.
    for forbidden in ['fetch(', 'XMLHttpRequest', 'console.', 'localStorage', 'sessionStorage', 'replaceChildren']:
        assert forbidden not in js
    assert 'window.settleReplyEdit' in js and 'window.replaceReplyTexts(items)' in js
    assert "['KeyF','KeyH'].includes(event.code)" in js
    edit = (ASSETS / 'speech-edit.js').read_text(encoding='utf-8')
    assert "['edit','split','resolve','replace'].includes(payload.action)" in edit
    assert "action:'replace'" in edit and 'if(editing)throw Error' in edit


def test_highlight_colours_come_from_tokens_and_help_lists_the_shortcuts():
    css = (ROOT / 'design-system/workspace.css').read_text(encoding='utf-8')
    assert '::highlight(vd-find){background-color:var(--vd-mark)' in css
    assert '::highlight(vd-find-current){background-color:var(--vd-accent)' in css
    assert '--vd-mark:' in (ROOT / 'design-system/tokens.css').read_text(encoding='utf-8')
    shell = (ASSETS / 'desktop-shell.js').read_text(encoding='utf-8')
    for combo in ["['Ctrl+F','найти']", "['Ctrl+H','найти и заменить']", "['F3 / Shift+F3'"]:
        assert combo in shell
