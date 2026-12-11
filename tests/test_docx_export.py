import json
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from io import BytesIO
from urllib.parse import quote
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import requests

from video_descriptor.docx_export import MIME, REL, W, filename, render_docx
from video_descriptor.serve import RangeRequestHandler

NS = {'w': W, 'rel': REL}


def test_docx_package_and_markdown_structure():
    text = '''# Запись

## [00:05:30] Раздел

### Подраздел

Текст с **жирным** и _курсивом_, & «кавычки» и [ссылка](https://example.org/?a=1&b=2).

- Список
  - Вложенный пункт

3. Нумерованный пункт
4. Ещё один

Разрыв списка

1. Новый список

| Участник | Заметка |
| --- | --- |
'''
    text += '\n'.join(f'| Анна | Строка {i} с [00:05:30] |' for i in range(150))
    with ZipFile(BytesIO(render_docx(text))) as archive:
        assert archive.testzip() is None
        assert set(archive.namelist()) == {'[Content_Types].xml', '_rels/.rels',
                                         'word/document.xml', 'word/styles.xml',
                                         'word/numbering.xml', 'word/_rels/document.xml.rels'}
        parts = {name: ET.fromstring(archive.read(name)) for name in archive.namelist()}
    doc = parts['word/document.xml']
    assert [n.attrib[f'{{{W}}}val'] for n in doc.findall('.//w:pStyle', NS)] == [
        'Heading1', 'Heading2', 'Heading3']
    bold = [r.findtext('w:t', namespaces=NS) for r in doc.findall('.//w:r', NS)
            if r.find('w:rPr/w:b', NS) is not None]
    assert bold == ['жирным', 'Участник', 'Заметка']
    assert any(r.find('w:rPr/w:i', NS) is not None and r.findtext('w:t', namespaces=NS) == 'курсивом'
               for r in doc.findall('.//w:r', NS))
    assert len(doc.findall('.//w:numPr', NS)) == 5
    numbering = parts['word/numbering.xml']
    assert [n.attrib[f'{{{W}}}val'] for n in numbering.findall('.//w:numFmt', NS)] == ['bullet', 'decimal']
    assert [n.attrib[f'{{{W}}}val'] for n in numbering.findall('.//w:startOverride', NS)] == ['3', '1']
    assert len(doc.findall('.//w:tbl/w:tr', NS)) == 151
    assert doc.find('.//w:trPr/w:tblHeader', NS) is not None
    assert '[00:05:30] Раздел' in [n.text for n in doc.findall('.//w:t', NS)]
    assert doc.findall('.//w:tbl//w:t', NS)[-1].text == 'Строка 149 с [00:05:30]'
    link = parts['word/_rels/document.xml.rels'].find('rel:Relationship[@TargetMode="External"]', NS)
    assert link.attrib['Target'] == 'https://example.org/?a=1&b=2'
    assert doc.find('.//w:hyperlink/w:r/w:t', NS).text == 'ссылка'


def test_empty_document_and_filename():
    with ZipFile(BytesIO(render_docx(''))) as archive:
        root = ET.fromstring(archive.read('word/document.xml'))
        assert root.find('w:body/w:p', NS) is not None
        assert root.find('w:body/w:sectPr', NS) is not None
    with ZipFile(BytesIO(render_docx('текст\x01\ud800 [не ссылка](../local)'))) as archive:
        root = ET.fromstring(archive.read('word/document.xml'))
        assert 'текст\ufffd\ufffd не ссылка' == ''.join(n.text for n in root.findall('.//w:t', NS))
        assert root.find('.//w:hyperlink', NS) is None
    assert filename(' CON.текст ') == '_CON.текст.docx'
    assert filename('  ') == 'Запись.docx'


def test_docx_download_is_audited_and_does_not_save_editor(tmp_path, monkeypatch):
    events = tmp_path / 'events.jsonl'
    monkeypatch.setenv('VIDEO_DESCRIPTOR_EVENTS', str(events))
    folder = tmp_path / 'output/recording'
    folder.mkdir(parents=True)
    saved = folder / 'notes.user.md'
    saved.write_text('сохранённый текст', encoding='utf-8')
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(RangeRequestHandler, directory=str(tmp_path))) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        url = base + '/api/notes-export/docx'
        body = {'title': 'Название: встречи', 'text': 'Личный черновик [00:05:30]'}
        try:
            response = requests.post(url, json=body, headers={'Origin': base}, timeout=5)
            assert response.status_code == 200
            assert response.headers['Content-Type'] == MIME
            assert response.headers['Content-Disposition'].endswith(quote('Название_ встречи.docx'))
            assert response.headers['Cache-Control'] == 'no-store'
            with ZipFile(BytesIO(response.content)) as archive:
                assert body['text'].encode() in archive.read('word/document.xml')
            assert requests.post(url, json={'text': None, 'title': ''}, timeout=5).status_code == 400
            assert requests.post(url, json=body, headers={'Origin': 'http://example.org'}, timeout=5).status_code == 403
        finally:
            server.shutdown()
            thread.join()
    assert saved.read_text(encoding='utf-8') == 'сохранённый текст'
    assert list(folder.iterdir()) == [saved]
    log = events.read_text(encoding='utf-8')
    assert all(value not in log for value in body.values())
    entries = [json.loads(line) for line in log.splitlines()]
    assert sorted(e['code'] for e in entries if 'code' in e) == [200, 400, 403]
    assert len({e['operation_id'] for e in entries}) == 3
