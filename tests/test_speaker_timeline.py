"""Static guarantees for the speaker timeline under the shared player."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_timeline_uses_genuine_times_and_shared_seek():
    js = (ROOT / 'video_descriptor/assets/recording.js').read_text(encoding='utf-8')
    block = js[js.index("timeline.id='speaker-timeline'"):js.index("player.addEventListener('seeked',paintHead)")]
    # A reply without a genuine end is drawn as a thin tick, never given a manufactured end.
    assert 'valid=Number.isFinite(row.end)&&row.end>row.start' in block
    assert 'seek(' in block and "role','slider'" in block
    assert 'window.speakerTones(snapshot)' in block
    assert 'paintTimeline();' in js[js.index("addEventListener('recording-snapshot'"):]


def test_timeline_colours_come_from_tokens():
    css = (ROOT / 'design-system/workspace.css').read_text(encoding='utf-8')
    for tone in range(1, 9):
        assert f'.speaker-timeline .tone-{tone}' in css and f'var(--vd-speaker-{tone})' in css
    assert '.speaker-timeline:focus-visible' in css
