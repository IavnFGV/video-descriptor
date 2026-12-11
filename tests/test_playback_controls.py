"""Static guarantees for playback controls; behaviour runs in verify-recording-ui.py --playback-only."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'video_descriptor/assets'


def test_playback_module_is_served_and_loaded_after_the_recording_controller():
    html = (ASSETS / 'create.html').read_text(encoding='utf-8')
    assert html.index('/studio-assets/recording.js') < html.index('/studio-assets/playback.js')
    assert "'playback.js'" in (ROOT / 'video_descriptor/serve.py').read_text(encoding='utf-8')


def test_shortcuts_use_key_positions_in_the_capture_phase_and_only_with_ctrl():
    js = (ASSETS / 'playback.js').read_text(encoding='utf-8')
    assert "window.addEventListener('keydown',handle,true)" in js
    assert 'actions[event.code]' in js and 'actions[event.key]' not in js
    assert '!event.ctrlKey||event.altKey||event.metaKey||event.isComposing' in js
    assert 'event.preventDefault();event.stopPropagation();' in js
    for code in ['Space:', 'Comma:', 'Period:']:
        assert code in js
    # Transport only: no requests, no editor or transcript state, no follow-link reset.
    for forbidden in ['fetch(', 'recordingUI.seek', 'pauseLink', 'innerHTML', 'closeQuickReplyEdit']:
        assert forbidden not in js
    embed = (ASSETS / 'report-embed.js').read_text(encoding='utf-8')
    assert "window.addEventListener('keydown', event => parent.playbackControls?.handle(event), true)" in embed


def test_speed_is_persisted_and_keeps_pitch():
    js = (ASSETS / 'playback.js').read_text(encoding='utf-8')
    assert "KEY='video-descriptor:ui:playback'" in js
    assert 'RATES=[0.75,1,1.25,1.5,1.75,2]' in js
    assert 'player.defaultPlaybackRate=value;player.playbackRate=value;player.preservesPitch=true' in js


def test_rewind_applies_only_when_resuming_at_the_paused_position():
    js = (ASSETS / 'playback.js').read_text(encoding='utf-8')
    assert 'REWIND=1.5' in js
    assert "resumeFrom=player.ended?null:player.currentTime" in js
    assert "player.addEventListener('seeking'" in js and "player.addEventListener('emptied'" in js
    assert 'Math.max(0,from-REWIND)' in js


def test_help_menu_lists_shortcuts_in_a_native_dialog():
    shell = (ASSETS / 'desktop-shell.js').read_text(encoding='utf-8')
    assert "keys.id='desktop-shortcuts-dialog'" in shell and "keys.setAttribute('aria-labelledby','desktop-shortcuts-heading')" in shell
    assert "command(help.body,'Сочетания клавиш',openShortcuts).id='desktop-shortcuts-open'" in shell
    assert 'keys.showModal()' in shell
    assert 'helpAction' not in shell  # one «Справка» menu in every environment, never a single-item menu
    for combo in ['Ctrl+Пробел', 'Ctrl+Shift+Пробел', 'Shift+Enter', 'Ctrl+Enter', 'Ctrl+щелчок']:
        assert combo in shell
    css = (ROOT / 'design-system/components.css').read_text(encoding='utf-8')
    assert '.vd-shortcuts{' in css and '.vd-shortcuts kbd{' in css
