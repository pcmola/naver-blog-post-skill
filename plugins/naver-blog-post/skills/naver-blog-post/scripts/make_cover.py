"""블로그 대표 이미지(표지)를 만든다 (naver-blog-post 스킬).

    python make_cover.py 출력.png --title "글 제목" [--kicker "위 작은 글씨"] [--steps "단계1|단계2|단계3"] [--footer "아래 작은 글씨"]

- 네이버는 글의 첫 사진을 대표 이미지로 쓴다. 이 표지를 본문 맨 앞 사진으로 넣는다.
- 목록·검색에서 정사각형으로 잘려도 보이도록 1080x1080 정사각형으로 만든다.
- 제목에 줄을 바꾸고 싶은 곳은 \\n 으로 적는다.
"""
import argparse
import html
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

SIZE = 1080

PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
*{box-sizing:border-box;margin:0}
body{width:__S__px;height:__S__px;font-family:'Malgun Gothic','Noto Sans KR','Apple SD Gothic Neo',sans-serif;
 background:linear-gradient(150deg,#1b2333 0%,#121826 60%,#0d1220 100%);color:#f4f1ea;
 display:flex;flex-direction:column;justify-content:center;padding:0 96px;position:relative;overflow:hidden}
.glow{position:absolute;right:-220px;top:-220px;width:640px;height:640px;border-radius:50%;
 background:radial-gradient(circle,rgba(217,119,87,.35),rgba(217,119,87,0) 70%)}
.kicker{display:inline-block;align-self:flex-start;font-size:30px;font-weight:700;color:#e8a184;
 border:2px solid #e8a184;border-radius:40px;padding:10px 26px;margin-bottom:44px}
h1{font-size:74px;line-height:1.28;font-weight:800;letter-spacing:-1px;word-break:keep-all}
.steps{display:flex;flex-wrap:nowrap;align-items:center;gap:10px;margin-top:64px}
.step{background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.18);border-radius:14px;
 padding:14px 18px;font-size:26px;font-weight:600;white-space:nowrap}
.step.last{background:#d97757;border-color:#d97757;color:#fff}
.arrow{font-size:26px;color:#8b93a7}
.footer{position:absolute;left:96px;right:96px;bottom:72px;font-size:26px;color:#8b93a7}
</style></head><body><div class="glow"></div>__BODY__</body></html>"""


def build(title, kicker, steps, footer):
    parts = []
    if kicker:
        parts.append(f'<div class="kicker">{html.escape(kicker)}</div>')
    parts.append('<h1>' + '<br>'.join(html.escape(t) for t in title.split('\\n')) + '</h1>')
    if steps:
        items = []
        for i, s in enumerate(steps):
            cls = 'step last' if i == len(steps) - 1 else 'step'
            items.append(f'<span class="{cls}">{html.escape(s)}</span>')
        parts.append('<div class="steps">' + '<span class="arrow">→</span>'.join(items) + '</div>')
    if footer:
        parts.append(f'<div class="footer">{html.escape(footer)}</div>')
    return PAGE.replace('__S__', str(SIZE)).replace('__BODY__', ''.join(parts))


def main():
    ap = argparse.ArgumentParser(description="블로그 대표 이미지(표지) 만들기")
    ap.add_argument("out")
    ap.add_argument("--title", required=True)
    ap.add_argument("--kicker", default="")
    ap.add_argument("--steps", default="", help="'|'로 나눈 단계. 마지막 단계가 강조된다")
    ap.add_argument("--footer", default="")
    a = ap.parse_args()
    steps = [s.strip() for s in a.steps.split('|') if s.strip()]
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": SIZE, "height": SIZE})
        pg.set_content(build(a.title, a.kicker, steps, a.footer))
        pg.screenshot(path=str(out))
        b.close()
    print(f"표지 저장: {out}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n중단했습니다.")
        sys.exit(130)
