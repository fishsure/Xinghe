"""Package the original logo without changing its pixels or upstream packages."""
from pathlib import Path
import hashlib
import shutil

ROOT=Path(__file__).resolve().parents[1]
source=ROOT/'docs/logo.png'
if not source.is_file():raise SystemExit('Missing branding source: docs/logo.png')
revision=hashlib.sha1(source.read_bytes()).hexdigest()[:12]
package=ROOT/'plugins/branding'
assets=package/'lib/assets'
assets.mkdir(parents=True,exist_ok=True)
filename=f'logo.{revision}{source.suffix}'
shutil.copyfile(source,assets/filename)
template=(package/'client.template.js').read_text()
(package/'lib/client.js').write_text(template.replace('__AI4AI_LOGO_ASSET__',f'plugins/@ai4ai/harness-branding/assets/{filename}'))
print('Built AI4AI branding assets')
