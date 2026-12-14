// The build embeds the selected SVG nodes from the pinned Lucide release.
const lucide = __AI4AI_LUCIDE_ARTWORK__;
const svgNamespace = 'http://www.w3.org/2000/svg';
const filledIcons = new Set(['triangle-right-fill', 'like-fill', 'dislike-fill', 'stop-fill', 'pin-fill']);
const spriteSelector = 'svg[data-dsh-icon-sprite]';
const iconStrokes = {regular:1, medium:1.3};

function Icon({kind = 'grid', size = 18}) {
  const name = lucide.workbench[kind] ?? lucide.workbench.grid;
  return h('svg', {
    width:size, height:size, viewBox:'0 0 24 24', fill:['play','stop'].includes(kind) ? 'currentColor' : 'none',
    stroke:'currentColor', strokeWidth:iconStrokes.regular, strokeLinecap:'round', strokeLinejoin:'round',
    'aria-hidden':true, 'data-ai4ai-lucide':name,
  }, lucide.artwork[name].map(([tag, attrs], index) => h(tag, {key:index, vectorEffect:'non-scaling-stroke', ...attrs})));
}

function installLucideIcons() {
  let sprite;
  let originals = new Map();
  function restore() {
    for (const [symbol, original] of originals) {
      if (!symbol.isConnected) continue;
      for (const {name} of [...symbol.attributes]) symbol.removeAttribute(name);
      for (const {name,value} of original.attributes) symbol.setAttribute(name,value);
      symbol.replaceChildren(...original.childNodes);
    }
    originals.clear();
  }
  function update() {
    for (const symbol of originals.keys()) {
      if (symbol.parentNode !== sprite) originals.delete(symbol);
    }
    for (const symbol of sprite?.children ?? []) {
      const parts = /^dsw-icon-(.+)-(regular|medium)$/.exec(symbol.id);
      if (!parts || originals.has(symbol)) continue;
      const [, glyph, weight] = parts;
      const name = lucide.harness[glyph];
      if (!name) continue;
      const nodes = lucide.artwork[name].map(([tag, attrs]) => {
        const shape = document.createElementNS(svgNamespace, tag);
        for (const [key,value] of Object.entries(attrs)) shape.setAttribute(key,value);
        shape.setAttribute('vector-effect','non-scaling-stroke');
        return shape;
      });
      originals.set(symbol, symbol.cloneNode(true));
      symbol.setAttribute('viewBox','0 0 24 24');
      symbol.setAttribute('fill',filledIcons.has(glyph) ? 'currentColor' : 'none');
      symbol.setAttribute('stroke','currentColor');
      symbol.setAttribute('stroke-width',String(iconStrokes[weight]));
      symbol.setAttribute('stroke-linecap','round');
      symbol.setAttribute('stroke-linejoin','round');
      symbol.setAttribute('data-ai4ai-lucide',name);
      symbol.replaceChildren(...nodes);
    }
  }
  const symbols = new MutationObserver(update);
  // Keep the user's native light/dark/system preference and follow sprite remounts.
  function bindSprite() {
    const next = document.querySelector(spriteSelector);
    if (next === sprite) return;
    symbols.disconnect();
    restore();
    sprite = next;
    if (!sprite) return;
    symbols.observe(sprite,{childList:true});
    update();
  }
  const body = new MutationObserver(bindSprite);
  body.observe(document.body,{childList:true});
  bindSprite();
  return () => {body.disconnect();symbols.disconnect();restore();};
}
