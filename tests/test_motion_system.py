"""Static contracts for the motion system (issue #15): tokens, the no-motion layer and the switch."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / 'design-system'
SOURCES = [DESIGN / name for name in ['components.css', 'desktop.css', 'editor.css', 'foundation.css', 'surfaces.css', 'transitions.css', 'workspace.css']]
SOURCES.append(ROOT / 'windows-app/ui/layout.css')
TOKENS = (DESIGN / 'tokens.css').read_text(encoding='utf-8')
FOUNDATION = (DESIGN / 'foundation.css').read_text(encoding='utf-8')
VIEW_JS = (ROOT / 'video_descriptor/assets/workspace-view.js').read_text(encoding='utf-8')


def test_duration_and_easing_tokens_have_a_zero_layer_for_both_switches():
    for token in ['--vd-duration-fast: 150ms', '--vd-duration-medium: 250ms', '--vd-duration-slow: 450ms',
                  '--vd-ease-standard:', '--vd-ease-enter:', '--vd-ease-exit:']:
        assert token in TOKENS
    zero = '--vd-duration-fast: 0s; --vd-duration-medium: 0s; --vd-duration-slow: 0s;'
    assert '@media (prefers-reduced-motion: reduce) {\n  :root { ' + zero in TOKENS
    assert ':root[data-motion=off] { ' + zero in TOKENS
    assert '--vd-motion:' not in TOKENS


def test_source_css_uses_tokens_for_every_duration():
    for path in SOURCES:
        css = path.read_text(encoding='utf-8')
        assert 'var(--vd-motion)' not in css and 'transition:all' not in css.replace(' ', ''), path.name
        for declaration in re.findall(r'(?:transition|animation)(?:-duration)?:[^;}]*', css):
            assert not re.search(r'(?<![\w-])\d*\.?\d+m?s\b', declaration), (path.name, declaration)


def test_foundation_stops_loops_and_smooth_scroll_for_the_os_setting_and_the_switch():
    stop = '{animation:none!important;transition:none!important;scroll-behavior:auto!important}'
    assert '@media(prefers-reduced-motion:reduce){*,*::before,*::after,::backdrop' + stop in FOUNDATION
    assert '[data-motion=off],[data-motion=off] *,[data-motion=off] *::before,[data-motion=off] *::after,[data-motion=off] ::backdrop' + stop in FOUNDATION
    assert 'dialog:modal{animation:vd-enter var(--vd-duration-medium) var(--vd-ease-enter)}' in FOUNDATION
    assert '.vd-tabs::after{' in FOUNDATION and 'anchor-name:--vd-tab' in FOUNDATION


def test_switch_is_persisted_apart_from_the_view_reset_and_shared_with_settings():
    assert "const MOTION_KEY='video-descriptor:ui:motion'" in VIEW_JS
    # Applied before the embedded early return, so embedded reports honour it too.
    assert VIEW_JS.index('MOTION_KEY') < VIEW_JS.index("get('embedded')==='1')return;")
    reset = VIEW_JS[VIEW_JS.index('function reset('):]
    assert 'MOTION' not in reset[:reset.index('\n')]
    assert "motionInput.id='view-motion'" in VIEW_JS
    index = (ROOT / 'windows-app/ui/index.html').read_text(encoding='utf-8')
    assert 'id="settings-motion" class="vd-check" data-motion-toggle' in index
    for name in ['video_descriptor/assets/speech.js', 'video_descriptor/report.py', 'windows-app/ui/app.js']:
        assert 'window.vdMotion?window.vdMotion.allowed()' in (ROOT / name).read_text(encoding='utf-8'), name


def test_bundles_carry_the_motion_layer():
    for name in ['windows-app/ui/app.css', 'video_descriptor/assets/create.css', 'video_descriptor/assets/editor.css']:
        bundle = (ROOT / name).read_text(encoding='utf-8')
        assert ':root[data-motion=off]' in bundle and '[data-motion=off] *::before' in bundle, name
