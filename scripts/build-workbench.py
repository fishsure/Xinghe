"""Package authored workbench JS/CSS in the Harness lazy module format."""
from pathlib import Path
import hashlib
import json
from urllib.parse import quote
from xml.sax.saxutils import quoteattr
root=Path(__file__).resolve().parents[1]
package=root/'plugins/workbench'
(package/'lib').mkdir(exist_ok=True)
css='\n'.join((package/name).read_text() for name in ['style.css','sidebar.css','campaign.css','cases.css','literature.css','catalog.css','hardware.css','demo.css'])
lucide_data=json.loads((package/'lucide-artwork.json').read_text())
# Match the pinned Harness's decorative inline paths without altering its React nodes.
inline=lucide_data.pop('inline',{})
mask_styles=[]
for path,name in inline.items():
    nodes=lucide_data['artwork'][name]
    markup=''.join('<'+tag+' '+' '.join(f'{key}={quoteattr(value)}' for key,value in attrs.items())+' />' for tag,attrs in nodes)
    svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'+markup+'</svg>'
    selector=f'svg[aria-hidden="true"]:not([data-icon]):not([data-ai4ai-lucide]):has(> path[d={json.dumps(path)}])'
    mask_styles.append(f'{selector} {{ background-color:currentColor; mask:center / contain no-repeat url("data:image/svg+xml,{quote(svg,safe="")}"); }}')
    mask_styles.append(f'{selector} > * {{ visibility:hidden; }}')
css+='\n@supports (mask-image: none) and selector(svg:has(> path)) {\n'+'\n'.join(mask_styles)+'\n}'
lucide=(package/'lucide.js').read_text().replace('__AI4AI_LUCIDE_ARTWORK__',json.dumps(lucide_data,separators=(',',':')))
photo=(package/'assets/compute-server.svg').read_bytes()
asset_dir=package/'lib/assets'
asset_dir.mkdir(exist_ok=True)
photo_name=f'compute-server.{hashlib.sha256(photo).hexdigest()[:12]}.svg'
(asset_dir/photo_name).write_bytes(photo)
code=(package/'client.template.js').read_text().replace('__AI4AI_ATLAS_ASSET__',f'plugins/@ai4ai/harness-workbench/assets/{photo_name}').replace('__AI4AI_LUCIDE__',lucide).replace('__AI4AI_DEMO__',(package/'demo.js').read_text()).replace('__AI4AI_LITERATURE__',(package/'literature.js').read_text()).replace('__AI4AI_CATALOG__',(package/'catalog.js').read_text()).replace('__AI4AI_CASES__',(package/'cases.js').read_text()).replace('__AI4AI_MERGING__',(package/'merging.js').read_text()).replace('__AI4AI_EDITING__',(package/'editing.js').read_text()).replace('__AI4AI_CAMPAIGN__',(package/'campaign.js').read_text()).replace('__AI4AI_TRAINING_RAIL__',(package/'sidebar.js').read_text()).replace('__AI4AI_WORKBENCH_CSS__',json.dumps(css,ensure_ascii=False))
license=(package/'LUCIDE-LICENSE').read_text().rstrip()
(package/'lib/client.js').write_text(f'/* Lucide artwork license\n{license}\n*/\n'+code)
print('Built AI4AI workbench')
