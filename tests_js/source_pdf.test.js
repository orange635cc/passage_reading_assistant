import test from 'node:test';
import assert from 'node:assert/strict';
import {ensureDocument, currentDocument, resetDocument, paintHighlight} from '../static/js/source_pdf.js';

test('a located citation scrolls the PDF viewport to its highlighted text', () => {
  const oldDocument = globalThis.document;
  globalThis.document = {createElement: () => ({style: {}, setAttribute() {}})};
  try {
    let position;
    const viewport = {scrollTop: 0, scrollLeft: 0, clientHeight: 400,
      getBoundingClientRect: () => ({top: 100, left: 0}), scrollTo: value => { position = value; }};
    const span = {classList: {add() {}, remove() {}}, getBoundingClientRect: () => ({top: 900, left: 30, width: 100, height: 18})};
    const handle = {spans: [span], textLayer: {querySelector: () => span},
      wrap: {parentElement: viewport, querySelectorAll: () => [], appendChild() {}, getBoundingClientRect: () => ({top: 100, left: 0})}};
    assert.equal(paintHighlight(handle, [0]), 1);
    assert.equal(position.top, 660);
  } finally { globalThis.document = oldDocument; }
});

test('PDF.js loading task must resolve to its document proxy', async () => {
  resetDocument();
  const doc = {numPages: 3, getPage() {}};
  const library = {getDocument: () => ({promise: Promise.resolve(doc)})};
  assert.equal(await ensureDocument('/first.pdf', async () => library), doc);
  assert.equal(currentDocument(), doc);
});

test('switching documents cannot reuse the previous proxy or late result', async () => {
  resetDocument();
  let resolveFirst;
  const firstDoc = {numPages: 2};
  const secondDoc = {numPages: 5};
  const library = {getDocument: ({url}) => ({promise: url === '/slow.pdf'
    ? new Promise(resolve => {resolveFirst = resolve;}) : Promise.resolve(secondDoc)})};
  const first = ensureDocument('/slow.pdf', async () => library);
  const caught = first.catch(() => null);
  await Promise.resolve();
  assert.equal(await ensureDocument('/second.pdf', async () => library), secondDoc);
  resolveFirst(firstDoc);
  await caught;
  assert.equal(currentDocument(), secondDoc);
});
