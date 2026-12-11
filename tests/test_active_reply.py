"""Static guarantees for the active reply wash and live reply arrival; behaviour runs in
verify-recording-ui.py --active-reply-only."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / 'design-system/workspace.css').read_text(encoding='utf-8')


def rule(selector):
    match = re.search(re.escape(selector) + r'\{([^}]*)\}', CSS)
    assert match, selector
    return match.group(1)


def test_active_reply_is_an_opacity_wash_without_layout_change():
    wash = rule('.recording-workspace .utterance::before')
    assert 'position:absolute' in wash and 'inset:0' in wash and 'z-index:-1' in wash
    assert 'var(--vd-accent-tint)' in wash and 'pointer-events:none' in wash
    assert 'transition:opacity var(--vd-duration-slow) var(--vd-ease-standard)' in wash
    assert rule('.recording-workspace .utterance.active::before') == 'opacity:1'
    assert 'isolation:isolate' in rule('.recording-workspace .utterance')
    # The instant fill is gone from the workspace; the row itself keeps its size.
    assert '.recording-workspace .utterance.active{' not in CSS


def test_new_replies_use_the_shared_enter_motion_once():
    assert rule('.recording-workspace .utterance.reply-new') == 'animation:vd-enter var(--vd-duration-medium) var(--vd-ease-enter)'
    js = (ROOT / 'video_descriptor/assets/create.js').read_text(encoding='utf-8')
    assert 'window.vdMotion.allowed()' in js and 'snapshot.running' in js
    assert "['animationend','animationcancel']" in js
    assert "document.addEventListener('recording-selection', () => { shownReplies = {folder: null, keys: null}; });" in js
