"""Build an offline private demonstration file from the already-built local dist.
Contains locally generated data; NEVER add the resulting HTML to git or publish it."""
from pathlib import Path
import re
APP=Path(__file__).resolve().parents[1]
dist=APP/"dist"
html=(dist/"index.html").read_text()
def script(m):
    js=(dist/m[1].lstrip("/")).read_text()
    js=js.replace("</script","<\\/script")
    return "<script type=\"module\">"+js+"</script>"
def style(m):
    return "<style>"+(dist/m[1].lstrip("/")).read_text()+"</style>"
html,n=re.subn(r'<script type="module"[^>]*src="([^"]+)"[^>]*></script>',script,html)
html,k=re.subn(r'<link rel="stylesheet"[^>]*href="([^"]+)"[^>]*>',style,html)
assert n==k==1
target=APP/".local/YARKAYA_PRICE_Pilot.html";target.parent.mkdir(exist_ok=True)
target.write_text(html)
print("Private offline demo:",target.name)
