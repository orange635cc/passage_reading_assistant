import test from 'node:test';
import assert from 'node:assert/strict';
import {renderRichText} from '../static/js/math_render.js';

test('successful formula rendering imports each parsed child exactly once', async () => {
  const previousDocument = globalThis.document;
  const previousParser = globalThis.DOMParser;
  const node = () => ({children: [], dataset: {}, appendChild(child) { this.children.push(child); },
    setAttribute() {}, addEventListener() {}});
  const child = {type: 'rendered-formula'};
  let imports = 0;
  globalThis.document = {
    createDocumentFragment: node, createElement: node,
    createTextNode: value => ({text: value}),
    importNode(value) {
      imports += 1;
      if (imports > 1) throw new Error('Repeated cloning of the same firstChild would hang the page');
      return {...value};
    },
  };
  globalThis.DOMParser = class { parseFromString() { return {body: {firstChild: child, childNodes: [child]}}; } };
  try {
    const fragment = await renderRichText('$x^2$', async () => ({renderToString: () => '<span>x²</span>'}));
    assert.equal(imports, 1);
    assert.equal(fragment.children[0].children.length, 1);
  } finally {
    globalThis.document = previousDocument;
    globalThis.DOMParser = previousParser;
  }
});
