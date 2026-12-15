"""Produce a portable, offline Unslop report from the reviewed local screenshots."""

import base64
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
folder = root / "report"
html = (folder / "index.html").read_text("utf-8")
output = root / "dist" / "Hexagram-Unslop.html"
output.parent.mkdir(exist_ok=True)
images = {}
for path in sorted(folder.glob("*/*.png")):
    label = path.relative_to(folder).as_posix()
    images[label] = "data:image/png;base64," + base64.b64encode(
        path.read_bytes()
    ).decode("ascii")
assert len(images) == 20
html = html.replace("a.href=dir+'/'+file+'.png'", "a.href=images[dir+'/'+file+'.png']")
html = html.replace(
    "a.firstElementChild.src=a.href", "a.firstElementChild.src=a.getAttribute('href')"
)
html = html.replace("<script>", "<script>\nconst images=" + json.dumps(images) + "\n")
# Full-resolution views use a local viewer. Top-level data: navigation is blocked in Chrome.
html = html.replace(
    "update()\n</script>",
    """update()
const viewer=document.createElement('dialog')
viewer.style.cssText='max-width:96vw;max-height:96vh;cursor:zoom-out;border:0;padding:0;background:#1a1718'
document.body.appendChild(viewer)
viewer.onclick=()=>viewer.close()
for(const a of document.querySelectorAll('figure a')){
 const img=a.querySelector('img')
 if(images[img.getAttribute("src")])img.src=images[img.getAttribute("src")]
 a.onclick=ev=>{
  ev.preventDefault()
  const original=img.cloneNode()
  original.style.cssText='width:auto;max-width:94vw;max-height:94vh'
  original.loading='eager'
  viewer.replaceChildren(original)
  viewer.showModal()
 }
}
</script>""",
)
html = html.replace('href="before/desktop-chats.png"', 'href="#"').replace(
    'href="after/desktop-chats.png"', 'href="#"'
)
for key in images:
    html = html.replace('href="' + key + '"', 'href="#"').replace(
        'src="' + key + '"', 'src="' + images[key] + '"'
    )
output.write_text(html, encoding="utf-8")
print(output.name, output.stat().st_size)
