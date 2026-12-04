"""마크다운(README 등)의 mermaid 다이어그램을 블로그용 PNG로 만든다 (naver-blog-post 스킬).

    python render_mermaid.py README.md 출력폴더 [이름1.png 이름2.png ...]

- GitHub처럼 ELK 배치(직각으로 꺾이는 선)를 쓴다.
- 블로그 본문 폭(약 860px)에서도 읽히도록 글자를 크게(22px) 하고, 가로로 긴(LR) 그림은 위에서 아래로(TB) 바꾼다.
- 이름을 주지 않으면 01.png, 02.png ... 로 저장한다.
"""
import json
import sys
import re
from pathlib import Path

from playwright.sync_api import sync_playwright


FONT_PX = 22  # 블로그 본문 폭으로 줄어들어도 읽히도록 GitHub(16px)보다 크게

PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8">
<style>body{margin:0;background:#fff;font-family:-apple-system,'Segoe UI','Malgun Gothic','Noto Sans KR',sans-serif}
#d{display:inline-block;padding:24px}</style></head>
<body><div id="d"></div><script type="module">
// GitHub처럼 ELK 배치(직각으로 꺾이는 선)를 쓴다
import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';
import elkLayouts from 'https://cdn.jsdelivr.net/npm/@mermaid-js/layout-elk@0/dist/mermaid-layout-elk.esm.min.mjs';
mermaid.registerLayoutLoaders(elkLayouts);
mermaid.initialize({startOnLoad:false, theme:'default', layout:'elk',
  themeVariables:{fontFamily:"-apple-system,'Segoe UI','Malgun Gothic','Noto Sans KR',sans-serif", fontSize:'__FONT__px'},
  flowchart:{htmlLabels:true, wrappingWidth:400}});
window.draw = async (code) => {
  const {svg} = await mermaid.render('g' + Date.now(), code);
  document.getElementById('d').innerHTML = svg;
  const el = document.querySelector('#d svg');
  const vb = el.viewBox.baseVal;
  el.style.maxWidth = 'none';
  el.setAttribute('width', vb.width);
  el.setAttribute('height', vb.height);
  return [vb.width, vb.height];
};
window.mermaidReady = true;
</script></body></html>""".replace("__FONT__", str(FONT_PX))


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    readme = Path(sys.argv[1]).read_text(encoding="utf-8")
    OUT = Path(sys.argv[2])
    blocks = re.findall(r"```mermaid\r?\n(.*?)```", readme, re.S)
    NAMES = sys.argv[3:] or [f"{i:02}.png" for i in range(1, len(blocks) + 1)]
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(device_scale_factor=2, viewport={"width": 3000, "height": 2000})
        page.set_content(PAGE)
        page.wait_for_function("window.mermaidReady === true", timeout=60000)
        for name, code in zip(NAMES, blocks):
            # 블로그 본문은 폭이 좁아서, 가로로 긴(LR) 그림은 위에서 아래로(TB) 바꿔 글자가 작아지지 않게 한다
            code = re.sub(r"^flowchart LR", "flowchart TB", code)
            w, h = page.evaluate(f"window.draw({json.dumps(code)})")
            page.locator("#d").screenshot(path=str(OUT / name))
            # 블로그 본문 폭(약 860px)으로 줄었을 때의 실제 글자 크기
            shown = FONT_PX * min(1, 860 / (w + 48))
            print(f"저장: {OUT / name}  ({w:.0f}x{h:.0f}, 블로그에서 글자 약 {shown:.0f}px)")
        b.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
