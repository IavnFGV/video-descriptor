"""Frame preview on the participants timeline (issue #23) on a disposable recording.

A real synthetic video (made by FFmpeg) is the source: hovering shows the time first, then
the nearest cached frame once the background sprite is ready; the tooltip stays inside the
window, never intercepts clicks, hides on leave, on touch and on blur, and follows keyboard
focus. An audio-only source and a missing source show the time only and never request frames.
The media element is stubbed (duration 2400 s), so the sprite covers the real clip only: the
tile index is clamped to the last frame, which is what this check asserts.
"""
import json
import time

from video_descriptor.media import run as ffmpeg

TIP = '.speaker-timeline-tip'


def run(c, wait_for, workspace_ready, root, out):
    evaluate = c.evaluate
    manifests = {path: json.loads(path.read_text(encoding='utf-8')) for path in (root / 'output').glob('*/manifest.json')}

    def source(path):
        for file, value in manifests.items():
            file.write_text(json.dumps({**value, **({'video': str(path)} if path else {})}), encoding='utf-8')

    def box(selector):
        return evaluate(f'(()=>{{const r=document.querySelector({json.dumps(selector)}).getBoundingClientRect();'
                        'return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:r.width,height:r.height}})()')

    def move(x, y, kind='mouseMoved', **extra):
        c.call('Input.dispatchMouseEvent', type=kind, x=x, y=y, **extra)

    def tip():
        return evaluate(f'''(()=>{{const t=document.querySelector({json.dumps(TIP)});if(!t||t.hidden)return null;
          const f=t.querySelector('.speaker-timeline-tip-frame'),r=t.getBoundingClientRect();
          return {{time:t.querySelector('.speaker-timeline-tip-time').textContent,frame:!f.hidden,position:f.style.backgroundPosition,
          left:r.left,right:r.right,top:r.top,bottom:r.bottom,pointer:getComputedStyle(t).pointerEvents}}}})()''')

    def load():
        evaluate('window.oldPage=true')
        c.call('Page.reload')
        wait_for(lambda: evaluate('!window.oldPage&&document.readyState==="complete"'), timeout=35)
        wait_for(workspace_ready, timeout=35)
        wait_for(lambda: evaluate('!document.querySelector("#speaker-timeline").hidden'), timeout=20)

    def requests_made():
        return evaluate('performance.getEntriesByType("resource").filter(e=>e.name.includes("/api/preview-frames")).length')

    wait_for(lambda: evaluate('!document.querySelector("#speaker-timeline")?.hidden'), timeout=20)
    track = box('#speaker-timeline .speaker-timeline-track')
    y = track['top'] + track['height'] / 2

    # Before the frames exist, or if they never do, the tooltip still shows the time.
    move(track['left'] + track['width'] * .5, y)
    wait_for(lambda: tip() is not None, timeout=5)
    first = tip()
    assert first['time'] == '00:20:00' and first['pointer'] == 'none', first

    # Ready: the frame appears while hovering, at the sprite tile nearest to the time.
    def framed():
        move(track['left'], y)
        value = tip()
        return value if value and value['frame'] else None
    value = wait_for(framed, timeout=60)
    assert value['position'] == '0px 0px' and value['time'] == '00:00:00', value
    c.screenshot(out / 'frame-preview-start.png')
    move(track['right'] - 2, y)
    value = tip()
    assert value['frame'] and value['position'] == '-480px 0px' and value['time'].startswith('00:39:5'), value  # last tile (clamped)
    assert value['left'] >= 0 and value['right'] <= evaluate('innerWidth'), value

    # The tooltip does not eat clicks: seeking still works through the same point.
    move(track['left'] + track['width'] * .25, y)
    move(track['left'] + track['width'] * .25, y, 'mousePressed', button='left', clickCount=1)
    move(track['left'] + track['width'] * .25, y, 'mouseReleased', button='left', clickCount=1)
    assert abs(evaluate('document.querySelector("#process-video").currentTime') - 600) < 5
    assert evaluate(f'document.elementFromPoint({track["left"] + track["width"] * .25},{y}).closest("#speaker-timeline")!==null')
    before = requests_made()
    for step in range(40):  # a mouse move never makes a request
        move(track['left'] + track['width'] * (0.3 + step / 100), y)
    assert requests_made() == before, (before, requests_made())
    assert evaluate('performance.getEntriesByType("resource").filter(e=>e.name.includes("sprite=1")).length') == 1

    # Leaving hides it; touch input never shows it.
    move(5, 5)
    assert tip() is None
    c.call('Input.dispatchTouchEvent', type='touchStart', touchPoints=[{'x': track['left'] + 40, 'y': y}])
    c.call('Input.dispatchTouchEvent', type='touchEnd', touchPoints=[])
    assert tip() is None

    # Keyboard focus shows the tooltip at the playhead and blur hides it.
    evaluate('document.querySelector("#process-video").currentTime=60;document.querySelector("#speaker-timeline").focus()')
    c.call('Input.dispatchKeyEvent', type='keyDown', key='ArrowRight', code='ArrowRight', windowsVirtualKeyCode=39)
    c.call('Input.dispatchKeyEvent', type='keyUp', key='ArrowRight', code='ArrowRight', windowsVirtualKeyCode=39)
    wait_for(lambda: tip() is not None, timeout=5)
    assert tip()['time'] == '00:01:05', tip()
    evaluate('document.activeElement.blur()')
    assert tip() is None

    # Narrow window: the tooltip is clamped to the viewport at both edges.
    c.call('Emulation.setDeviceMetricsOverride', width=1000, height=900, deviceScaleFactor=1, mobile=False)
    track = box('#speaker-timeline .speaker-timeline-track')
    for x in (track['left'] + 1, track['right'] - 1):
        move(x, track['top'] + track['height'] / 2)
        value = tip()
        assert value and value['left'] >= 0 and value['right'] <= 1000 and value['top'] >= 0, value
    c.screenshot(out / 'frame-preview-1000.png')
    move(5, 5)
    c.call('Emulation.setDeviceMetricsOverride', width=1440, height=900, deviceScaleFactor=1, mobile=False)
    track = box('#speaker-timeline .speaker-timeline-track')
    move(track['left'] + 300, track['top'] + track['height'] / 2)
    assert tip()['frame']
    c.screenshot(out / 'frame-preview-1440.png')

    # Audio-only source: time only, no frame, no sprite request.
    audio = root / 'data/talk.wav'
    ffmpeg(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=3', str(audio)])
    source(audio)
    load()
    track = box('#speaker-timeline .speaker-timeline-track')
    y = track['top'] + track['height'] / 2
    for _ in range(5):
        move(track['left'] + 50, y)
        move(track['left'] + 400, y)
    value = tip()
    assert value and not value['frame'] and value['time'], value
    time.sleep(.5)
    assert evaluate('performance.getEntriesByType("resource").filter(e=>e.name.includes("sprite=1")).length') == 0

    # Missing source: no frame, no error.
    source(root / 'data/gone.mp4')
    load()
    move(track['left'] + 50, y)
    value = tip()
    assert value and not value['frame'], value
    source(None)
    errors = evaluate('window.uiErrors')
    assert errors == [], errors
    print('PASS: frame preview on the participants timeline: video frame, edges, clicks, touch, keyboard, audio and missing source', flush=True)
