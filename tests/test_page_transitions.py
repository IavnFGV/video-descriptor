"""Static contracts for page and tab transitions (issue #16)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRANSITIONS = (ROOT / 'design-system/transitions.css').read_text(encoding='utf-8')
WORKSPACE = (ROOT / 'design-system/workspace.css').read_text(encoding='utf-8')
VIEW_JS = (ROOT / 'video_descriptor/assets/workspace-view.js').read_text(encoding='utf-8')


def test_only_shell_bundles_opt_in_and_only_without_reduced_motion():
    assert '@media (prefers-reduced-motion: no-preference) {\n  @view-transition { navigation: auto; }\n}' in TRANSITIONS
    for name in ['windows-app/ui/app.css', 'video_descriptor/assets/create.css']:
        assert 'Source: design-system/transitions.css' in (ROOT / name).read_text(encoding='utf-8'), name
    editor = (ROOT / 'video_descriptor/assets/editor.css').read_text(encoding='utf-8')
    assert '@view-transition' not in editor and 'view-transition-name' not in editor


def test_top_bar_is_named_once_and_media_name_is_set_by_script_only():
    assert '.desktop-header{view-transition-name:vd-header}' in TRANSITIONS
    assert 'view-transition-name:vd-media' not in TRANSITIONS
    assert VIEW_JS.count("style.viewTransitionName='vd-media'") == 1


def test_scripts_skip_transitions_without_motion_and_outside_embedded_mode():
    swap = VIEW_JS[VIEW_JS.index("addEventListener('pageswap'"):]
    reveal = VIEW_JS[VIEW_JS.index("addEventListener('pagereveal'"):]
    for handler in (swap, reveal):
        assert 'if(!window.vdMotion.allowed()){transition.skipTransition();return;}' in handler[:handler.index('});')]
    # Registered after the embedded early return: the embedded editor never names or animates anything.
    assert VIEW_JS.index("get('embedded')==='1')return;") < VIEW_JS.index("addEventListener('pageswap'")
    assert "if(!window.vdMotion.allowed()||!duration" in VIEW_JS


def test_tab_panels_rise_in_with_tokens_and_forced_colours_keep_the_active_reply():
    assert ('.recording-workspace.has-recording :is(#stage-speech,#stage-notes,#recording-details,#recording-processing-tab)'
            '{animation:vd-enter var(--vd-duration-medium) var(--vd-ease-enter)}') in WORKSPACE
    assert '@media(forced-colors:active){.recording-workspace .utterance.active::before{forced-color-adjust:none;' in WORKSPACE
    assert 'background:Highlight' in WORKSPACE
