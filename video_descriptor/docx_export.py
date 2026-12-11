"""Convert the editor's Markdown to a small, macro-free Word document."""

import re
from io import BytesIO
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode

MIME = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
TYPES = 'http://schemas.openxmlformats.org/package/2006/content-types'
INVALID_XML = re.compile(r'[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]')


def element(parent, tag, **attrs):
    node = ET.Element(f'{{{W}}}{tag}', {f'{{{W}}}{key}': str(value) for key, value in attrs.items()})
    if parent is not None:
        parent.append(node)
    return node


def filename(title):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\ud800-\udfff]', '_', title).strip(' .')[:120].rstrip(' .')
    if re.fullmatch(r'(?i:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])', name.split('.')[0]):
        name = '_' + name
    return (name or 'Запись') + '.docx'


def run(parent, text='', *, bold=False, italic=False, link=False, line_break=False):
    node = element(parent, 'r')
    if bold or italic or link:
        props = element(node, 'rPr')
        if bold:
            element(props, 'b')
        if italic:
            element(props, 'i')
        if link:
            element(props, 'u', val='single')
    if line_break:
        element(node, 'br')
    else:
        value = element(node, 't')
        value.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
        value.text = INVALID_XML.sub('\ufffd', text)


class Document:
    def __init__(self):
        self.document = element(None, 'document')
        self.body = element(self.document, 'body')
        self.styles = element(None, 'styles')
        self.numbering = element(None, 'numbering')
        self.relationships = ET.Element(f'{{{REL}}}Relationships')
        self.relationship('styles', 'styles.xml')
        self.relationship('numbering', 'numbering.xml')
        self.list_count = 0
        for level, size in enumerate((36, 30, 26), start=1):
            style = element(self.styles, 'style', type='paragraph', styleId=f'Heading{level}')
            element(style, 'name', val=f'heading {level}')
            props = element(style, 'pPr')
            element(props, 'keepNext')
            element(props, 'spacing', before=240, after=120)
            element(props, 'outlineLvl', val=level - 1)
            props = element(style, 'rPr')
            element(props, 'b')
            element(props, 'sz', val=size)
        for abstract_id, (fmt, label) in enumerate((('bullet', '•'), ('decimal', '%1.'))):
            abstract = element(self.numbering, 'abstractNum', abstractNumId=abstract_id)
            level = element(abstract, 'lvl', ilvl=0)
            element(level, 'start', val=1)
            element(level, 'numFmt', val=fmt)
            element(level, 'lvlText', val=label)
            element(level, 'lvlJc', val='left')

    def relationship(self, kind, target, external=False):
        ident = f'rId{len(self.relationships) + 1}'
        attrs = {'Id': ident, 'Type': f'{R}/{kind}', 'Target': target}
        if external:
            attrs['TargetMode'] = 'External'
        ET.SubElement(self.relationships, f'{{{REL}}}Relationship', attrs)
        return ident

    def inline(self, parent, nodes, bold=False, italic=False, link=False):
        for node in nodes:
            kind = node.type
            if kind in ('text', 'code_inline'):
                run(parent, node.content, bold=bold, italic=italic, link=link)
            elif kind in ('softbreak', 'hardbreak'):
                run(parent, ' ', line_break=kind == 'hardbreak')
            elif kind == 'link':
                url = node.attrGet('href') or ''
                try:
                    safe = urlsplit(url).scheme in {'http', 'https', 'mailto'}
                except ValueError:
                    safe = False
                if safe:
                    target = element(parent, 'hyperlink')
                    target.set(f'{{{R}}}id', self.relationship('hyperlink', url, external=True))
                else:
                    target = parent
                self.inline(target, node.children, bold, italic, safe)
            else:
                self.inline(parent, node.children, bold or kind == 'strong', italic or kind == 'em', link)

    def paragraph(self, parent, nodes=(), *, heading=None, number=None, depth=0, bold=False):
        p = element(parent, 'p')
        if heading or number or depth:
            props = element(p, 'pPr')
            if heading:
                element(props, 'pStyle', val=heading)
            if number:
                numbering = element(props, 'numPr')
                element(numbering, 'ilvl', val=0)
                element(numbering, 'numId', val=number)
            if depth:
                element(props, 'ind', left=depth * 480, **({'hanging': 240} if number else {}))
        self.inline(p, nodes, bold=bold)
        return p

    def table(self, parent, node):
        rows = [row for group in node.children for row in group.children]
        columns = len(rows[0].children)
        if columns > 63:  # Beyond Word's table limit, keep the cell text in reading order.
            for row in rows:
                for cell in row.children:
                    self.paragraph(parent, cell.children)
            return
        table = element(parent, 'tbl')
        width = 9720 // columns
        props = element(table, 'tblPr')
        element(props, 'tblW', w=columns * width, type='dxa')
        borders = element(props, 'tblBorders')
        for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
            element(borders, edge, val='single', sz=4)
        element(props, 'tblLayout', type='fixed')
        grid = element(table, 'tblGrid')
        for _ in range(columns):
            element(grid, 'gridCol', w=width)
        for index, row in enumerate(rows):
            tr = element(table, 'tr')
            if index == 0:
                element(element(tr, 'trPr'), 'tblHeader')
            for cell in row.children:
                tc = element(tr, 'tc')
                element(element(tc, 'tcPr'), 'tcW', w=width, type='dxa')
                self.paragraph(tc, cell.children, bold=index == 0)

    def blocks(self, parent, nodes, depth=0, number=None):
        for node in nodes:
            kind = node.type
            if kind in ('paragraph', 'heading'):
                heading = f'Heading{min(3, int(node.tag[1]))}' if kind == 'heading' else None
                self.paragraph(parent, node.children, heading=heading, number=number, depth=depth)
                number = None
                continue
            if number:
                self.paragraph(parent, number=number, depth=depth)
                number = None
            if kind in ('ordered_list', 'bullet_list'):
                ordered = kind == 'ordered_list'
                self.list_count += 1
                ident = self.list_count
                num = element(self.numbering, 'num', numId=ident)
                element(num, 'abstractNumId', val=int(ordered))
                if ordered:
                    override = element(num, 'lvlOverride', ilvl=0)
                    element(override, 'startOverride', val=node.attrGet('start') or 1)
                for item in node.children:
                    self.blocks(parent, item.children, min(depth + 1, 8), ident)
            elif kind == 'table':
                self.table(parent, node)
            elif kind in ('fence', 'code_block'):
                for line in node.content.splitlines():
                    run(self.paragraph(parent, depth=depth), line)
            else:
                self.blocks(parent, node.children, depth)
        if number:
            self.paragraph(parent, number=number, depth=depth)

    def package(self):
        if not len(self.body):
            self.paragraph(self.body)
        section = element(self.body, 'sectPr')
        element(section, 'pgSz', w=11906, h=16838)
        element(section, 'pgMar', top=1093, right=1093, bottom=1093, left=1093, header=0, footer=0, gutter=0)
        root_rels = ET.Element(f'{{{REL}}}Relationships')
        ET.SubElement(root_rels, f'{{{REL}}}Relationship', Id='rId1', Type=f'{R}/officeDocument',
                      Target='word/document.xml')
        types = ET.Element(f'{{{TYPES}}}Types')
        ET.SubElement(types, f'{{{TYPES}}}Default', Extension='rels',
                      ContentType='application/vnd.openxmlformats-package.relationships+xml')
        for name, kind in [('document', 'document.main'), ('styles', 'styles'), ('numbering', 'numbering')]:
            ET.SubElement(types, f'{{{TYPES}}}Override', PartName=f'/word/{name}.xml',
                          ContentType=f'application/vnd.openxmlformats-officedocument.wordprocessingml.{kind}+xml')
        output = BytesIO()
        with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
            for name, root in {
                '[Content_Types].xml': types, '_rels/.rels': root_rels,
                'word/document.xml': self.document, 'word/styles.xml': self.styles,
                'word/numbering.xml': self.numbering, 'word/_rels/document.xml.rels': self.relationships,
            }.items():
                archive.writestr(name, ET.tostring(root, encoding='utf-8', xml_declaration=True))
        return output.getvalue()


def render_docx(markdown):
    parser = MarkdownIt('commonmark', {'html': False}).enable('table')
    document = Document()
    document.blocks(document.body, SyntaxTreeNode(parser.parse(markdown)).children)
    return document.package()
