# Local editor dependencies

These pinned files are copied alongside each generated report. Runtime requests
to external CDNs are not needed.

- EasyMDE 2.20.0, MIT: https://github.com/Ionaru/easy-markdown-editor/tree/2.20.0
  - `https://cdn.jsdelivr.net/npm/easymde@2.20.0/dist/easymde.min.js`
  - `https://cdn.jsdelivr.net/npm/easymde@2.20.0/dist/easymde.min.css`
  - License: `https://raw.githubusercontent.com/Ionaru/easy-markdown-editor/2.20.0/LICENSE`
- DOMPurify 3.4.16, Apache-2.0 OR MPL-2.0: https://github.com/cure53/DOMPurify/tree/3.4.16
  - `https://raw.githubusercontent.com/cure53/DOMPurify/3.4.16/dist/purify.min.js`
  - License: `https://raw.githubusercontent.com/cure53/DOMPurify/3.4.16/LICENSE`

- Vibe, MIT: https://github.com/thewh1teagle/vibe (commit `0a957b0`)
  - `speech-edit.js` adapts the in-place reply editing from
    `desktop/src/pages/main/components/segment-editor.tsx`: caret offset from the
    click point or carried selection, and the Enter/Tab/arrow/Escape/blur flow.
  - License: `vibe-LICENSE.txt`

`editor.js` and `editor.css` are the project's own integration.
