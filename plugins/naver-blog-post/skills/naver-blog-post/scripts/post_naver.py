"""네이버 블로그 글쓰기 화면에 초안 HTML을 넣는 Playwright 스크립트 (naver-blog-post 스킬).

- Chrome 창을 열고, 로그인은 사람이 직접 한다 (아이디·비밀번호를 다루지 않음).
- 제목, 본문(Windows 클립보드로 서식 있는 붙여넣기), 소스코드(편집기의 '소스코드' 버튼,
  '회색 가로줄 배경' 스타일), 사진('사진' 버튼으로 내 PC 파일)을 순서대로 넣는다.
- 큰·작은 제목에 번호(1. / 1.1.)를 붙이고, 제목 앞에 빈 줄을 넣고, 첫 제목 앞에 목차를 만든다.
- 발행 버튼은 누르지 않는다. 마지막 확인과 발행은 사람이 한다.

사용법:
    python post_naver.py 초안.html                 # 실행
    python post_naver.py 초안.html --dry-run       # 넣을 순서만 출력 (사진 파일 확인)
    python post_naver.py 초안.html --url "https://blog.naver.com/<아이디>?Redirect=Write&categoryNo=<번호>"
    --step (단계마다 Enter), --pause-on-fail (실패하면 Enter를 기다림)

초안 형식은 같은 폴더의 ../SKILL.md 참고.
"""
import argparse
import os
import html as htmllib
import re
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import sync_playwright

# 글쓰기 주소: --url로 주거나, 환경 변수 NAVER_BLOG_WRITE_URL에 넣어 둔다
#   예: https://blog.naver.com/<아이디>?Redirect=Write&categoryNo=<카테고리 번호>
DEFAULT_URL = os.environ.get("NAVER_BLOG_WRITE_URL")
PROFILE_DIR = Path.home() / ".naver-post-profile"
POST_HTML = None  # main()에서 정함

CODE_P = re.compile(r'<p><span style="font-family:[^"]*">(.*?)</span>(.*?)</p>')
IMG_P = re.compile(r'<p><img [^>]*src="([^"]*)"[^>]*></p>|<p>\[사진: ([^\]]*)\]</p>')
TITLE_P = re.compile(r"<p><b>(?:추천 )?제목:</b>\s*(.*?)</p>\s*")


def text_of(fragment):
    return htmllib.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


HEAD_P = re.compile(r'<p><b><span style="font-size:(\d+)px">(.*?)</span></b></p>')


def normalize_headings(src):
    """<h2>/<h3>을 편집기에 맞는 굵은 글자(24px/19px)로 바꾼다. (h2를 그대로 붙이면 본문이 전부 굵어졌다)"""
    src = re.sub(r"<h2[^>]*>(.*?)</h2>", r'<p><b><span style="font-size:24px">\1</span></b></p>', src, flags=re.S)
    src = re.sub(r"<h3[^>]*>(.*?)</h3>", r'<p><b><span style="font-size:19px">\1</span></b></p>', src, flags=re.S)
    return src


def number_headings(src):
    """굵은 제목에 번호를 붙이고(큰 제목 1. / 작은 제목 1.1.), 첫 제목을 빼고 제목 앞에 빈 줄을 하나 넣는다.
    첫 제목 바로 앞에 목차를 넣는다 (맨 위 AI 안내 인용구 다음)."""
    state = {"big": 0, "small": 0, "first": True}
    toc = []

    def repl(m):
        size, text = int(m.group(1)), m.group(2)
        if size >= 22:
            state["big"] += 1
            state["small"] = 0
            num = f"{state['big']}."
        else:
            state["small"] += 1
            num = f"{max(state['big'], 1)}.{state['small']}."
        mark = "@@TOC@@" if state["first"] else "<p><br></p>"
        state["first"] = False
        toc.append((size, f"{num} {text}"))
        return f'{mark}<p><b><span style="font-size:{size}px">{num} {text}</span></b></p>'

    src = HEAD_P.sub(repl, src)
    if not toc:
        return src
    # 네이버 편집기는 글 안 바로가기 링크를 지원하지 않아 글자로만 쓴다
    lines = ['<p><b><span style="font-size:19px">목차</span></b></p>']
    for size, title in toc:
        indent = "" if size >= 22 else "&nbsp;&nbsp;&nbsp;&nbsp;"
        lines.append(f"<p>{indent}{title}</p>")
    lines.append("<p><br></p>")
    return src.replace("@@TOC@@", "\n".join(lines) + "\n", 1)


def resolve_image(ref):
    """[사진: 경로] / <img src="경로">의 경로를 초안 HTML 폴더 기준으로 찾는다."""
    p = Path(htmllib.unescape(ref))
    if not p.is_absolute():
        p = POST_HTML.parent / p
    return p


def build_segments():
    """글 HTML을 ('title'|'html'|'code'|'image', 값) 목록으로 나눈다."""
    src = POST_HTML.read_text(encoding="utf-8")
    src = re.sub(r"<!DOCTYPE html>|<meta charset=\"utf-8\">|</?body>|</?html>|<!--.*?-->", "", src, flags=re.S | re.I)
    m = TITLE_P.search(src)
    if not m:
        sys.exit("초안에 '<p><b>제목:</b> ...</p>' 줄이 없습니다.")
    title = text_of(m.group(1))
    src = TITLE_P.sub("", src, count=1)

    # <pre> 블록은 소스코드 블록으로
    def pre_to_code(mp):
        body = htmllib.unescape(re.sub(r"<[^>]+>", "", mp.group(1)))
        return "".join(f"@@CODE@@{l}\n" for l in body.strip("\n").split("\n")) + "@@ENDCODE@@\n"

    src = re.sub(r"<pre[^>]*>(.*?)</pre>", pre_to_code, src, flags=re.S)
    src = normalize_headings(src)
    src = blank_between_paragraphs(src)
    src = number_headings(src)

    segs = [("title", title)]
    html_buf, code_buf = [], []

    def flush_html():
        chunk = "\n".join(html_buf).strip()
        if chunk:
            segs.append(("html", chunk))
        html_buf.clear()

    def flush_code():
        if code_buf:
            segs.append(("code", "\n".join(code_buf)))
        code_buf.clear()

    for line in src.splitlines():
        if line.startswith("@@CODE@@"):
            flush_html()
            code_buf.append(line[len("@@CODE@@"):])
            continue
        if line.strip() == "@@ENDCODE@@":
            flush_code()
            continue
        for part in re.split(r"(?<=</p>)(?=<p>)", line):
            part_s = part.strip()
            if not part_s:
                continue
            mc = CODE_P.fullmatch(part_s)
            if mc:
                flush_html()
                cmd, note = text_of(mc.group(1)), text_of(mc.group(2)).lstrip("— ").strip()
                code_buf.append(f"{cmd}  # {note}" if note else cmd)
                continue
            flush_code()
            mi = IMG_P.fullmatch(part_s)
            if mi and not (mi.group(1) or "").startswith("http"):
                flush_html()
                path = resolve_image(mi.group(1) or mi.group(2))
                if not path.exists():
                    sys.exit(f"사진 파일을 찾지 못함: {path}")
                segs.append(("image", str(path)))
                continue
            html_buf.append(part_s)
    flush_code()
    flush_html()
    return blank_before_tags(separate_after_image(separate_code_intro(guard_heading_before_block(segs))))


NORMAL_SPACER = '<p><span style="font-size:15px">&nbsp;</span></p>'


def guard_heading_before_block(segs):
    """제목 바로 다음에 코드·사진이 오면 제목 뒤에 보통 글꼴의 빈 문단을 하나 붙인다.
    네이버 편집기는 새 문단이 바로 앞 문단의 글꼴(굵게·크기)을 따라가서,
    코드·사진 아래 새 문단이 제목처럼 굵고 크게 나왔다. 같은 붙여넣기 안의 문단은
    서로 따라가지 않으므로, 코드·사진 바로 앞 문단을 보통 글꼴로 만들어 둔다."""
    out = []
    for i, (kind, val) in enumerate(segs):
        nxt = segs[i + 1][0] if i + 1 < len(segs) else None
        if kind == "html" and nxt in ("code", "image"):
            last = re.findall(r"<p>.*?</p>", val, flags=re.S)
            if last and HEAD_P.fullmatch(last[-1].strip()):
                val = val + "\n" + NORMAL_SPACER
        out.append((kind, val))
    return out


def separate_code_intro(segs):
    """코드 블록 - 설명 문단 - 코드 블록 순서면 설명 문단 앞에 빈 문단을 하나 넣는다.
    붙어 있으면 다음 코드의 설명이 위 코드에 대한 설명처럼 읽힌다.
    사이에 제목이 있으면 제목 앞 빈 줄이 이미 나누므로 넣지 않는다."""
    out = []
    for i, (kind, val) in enumerate(segs):
        prv = segs[i - 1][0] if i > 0 else None
        nxt = segs[i + 1][0] if i + 1 < len(segs) else None
        if kind == "html" and prv == "code" and nxt == "code" and not HEAD_P.search(val):
            val = NORMAL_SPACER + "\n" + val
        out.append((kind, val))
    return out


CAPTION_P = re.compile(r"\s*<p>\s*\(.*?</p>", re.S)


def separate_after_image(segs):
    """사진 뒤에 빈 문단을 하나 넣어 다음 내용과 띄운다.
    사진 바로 아래 '(…)' 설명 문단이 있으면 사진과 떨어지지 않게 그 설명 다음에 넣는다.
    사진 뒤가 코드·사진이면 빈 문단만 따로 넣는다. 글 맨 끝의 사진은 그대로 둔다.
    단, 사진 설명 바로 다음에 또 사진이 오면 이어지는 사진으로 보고 띄우지 않는다(사용자가 고친 1004번 글).
    다음이 제목이면 제목 앞 빈 줄이 이미 있으므로 넣지 않는다."""
    def blank_already(s):
        return s.lstrip().startswith(("<p><br></p>", NORMAL_SPACER))

    out = []
    for i, (kind, val) in enumerate(segs):
        prv = segs[i - 1][0] if i > 0 else None
        if kind == "html" and prv == "image":
            m = CAPTION_P.match(val)
            if m:
                rest = val[m.end():]
                nxt = segs[i + 1][0] if i + 1 < len(segs) else None
                if (rest.strip() or nxt not in (None, "image")) and not blank_already(rest):
                    val = val[:m.end()] + "\n" + NORMAL_SPACER + rest
            elif not blank_already(val):
                val = NORMAL_SPACER + "\n" + val
        elif kind in ("code", "image") and prv == "image":
            out.append(("html", NORMAL_SPACER))
        out.append((kind, val))
    return out


TAG_P = re.compile(r"(<p><br></p>\s*|" + re.escape(NORMAL_SPACER) + r"\s*)?(<p><b>태그:</b>)")


def blank_before_tags(segs):
    """맨 끝 '태그:' 문단 앞에 빈 문단을 하나 넣어 본문과 띄운다."""
    out = []
    for kind, val in segs:
        if kind == "html":
            val = TAG_P.sub(lambda m: m.group(0) if m.group(1) else NORMAL_SPACER + "\n" + m.group(2), val)
        out.append((kind, val))
    return out


LINK_ONLY_P = re.compile(r"<p>\s*<a [^>]*>[^<]*</a>\s*</p>")
BLOCK_P = re.compile(r"<(p|ul|ol|blockquote|table)\b.*?</\1>|@@CODE@@[^\n]*\n|@@ENDCODE@@\n", re.S)


def blank_between_paragraphs(src):
    """글 문단과 글 문단 사이에 빈 문단을 하나씩 넣는다. 사용자가 이쪽이 읽기 편하다고 정했다.
    인용구, 사진 설명도 글 문단으로 본다. 제목, 사진, 소스코드, 이미 있는 빈 줄의 앞뒤에는 넣지 않는다.
    목록(ul/ol)은 앞뒤 문단에 붙여 둔다(사용자가 고친 1004번 글).
    주소 하나만 있는 문단은 바로 앞 문장과 짝이라 그 사이에는 넣지 않고, 주소 다음에 넣는다.
    (제목 앞 빈 줄, 사진 뒤 빈 줄은 다른 단계가 넣는다. 목록 안의 항목 사이에는 넣지 않는다.)"""
    def kind(block):
        b = block.strip()
        if b.startswith("@@"):
            return "code"
        if HEAD_P.fullmatch(b):
            return "head"
        if CODE_P.fullmatch(b):
            return "code"
        mi = IMG_P.fullmatch(b)
        if mi and not (mi.group(1) or "").startswith("http"):
            return "image"
        if b.startswith("<p") and not text_of(b).replace("\xa0", "").strip():
            return "blank"
        if LINK_ONLY_P.fullmatch(b):
            return "link"
        if b.startswith(("<ul", "<ol")):
            return "list"
        return "text"

    out, pos, prev = [], 0, None
    for m in BLOCK_P.finditer(src):
        k = kind(m.group(0))
        if prev in ("text", "link") and k == "text":
            out.append(src[pos:m.start()].rstrip() + "\n" + NORMAL_SPACER + "\n")
        else:
            out.append(src[pos:m.start()])
        out.append(m.group(0))
        pos, prev = m.end(), k
    out.append(src[pos:])
    return "".join(out)


class TimestampWriter:
    """콘솔에 찍히는 줄마다 앞에 [YYYY-MM-DD HH:MM:SS]를 붙인다. 빈 줄은 그대로 둔다."""

    def __init__(self, stream):
        self.stream = stream
        self.at_line_start = True

    def write(self, s):
        out = []
        for part in s.splitlines(keepends=True):
            if self.at_line_start and part not in ("\n", "\r\n"):
                out.append(time.strftime("[%Y-%m-%d %H:%M:%S] "))
            out.append(part)
            self.at_line_start = part.endswith("\n")
        self.stream.write("".join(out))
        return len(s)

    def flush(self):
        self.stream.flush()

    def __getattr__(self, name):
        return getattr(self.stream, name)


class TeeWriter:
    """콘솔과 로그 파일에 같은 내용을 쓴다."""

    def __init__(self, stream, path):
        self.stream = stream
        self.file = open(path, "w", encoding="utf-8", buffering=1)

    def write(self, s):
        self.stream.write(s)
        self.file.write(s)
        return len(s)

    def flush(self):
        self.stream.flush()
        self.file.flush()

    def __getattr__(self, name):
        return getattr(self.stream, name)


def start_log(dry_run):
    """초안 폴더의 log/에 실행 기록을 남긴다. 예: log/초안_20261208_153000.log"""
    d = POST_HTML.parent / "log"
    d.mkdir(exist_ok=True)
    tail = "_dry-run" if dry_run else ""
    path = d / f"{POST_HTML.stem}_{time.strftime('%Y%m%d_%H%M%S')}{tail}.log"
    sys.stdout = TeeWriter(sys.stdout, path)
    return path


def find_editor_frame(page, timeout=60):
    """'소스코드' 버튼이 있는 프레임(글쓰기 편집기)을 찾는다."""
    end = time.time() + timeout
    while time.time() < end:
        for fr in page.frames:
            try:
                if fr.locator('button:has-text("소스코드")').count() > 0:
                    return fr
            except Exception:
                pass
        time.sleep(1)
    raise RuntimeError("글쓰기 편집기를 찾지 못했습니다. 글쓰기 화면이 열렸는지 확인하세요.")


def dismiss_popups(fr):
    """'작성 중인 글이 있습니다', 도움말 패널 같은 안내 창을 닫는다."""
    try:
        if fr.get_by_text("작성 중인 글이 있습니다").count():
            fr.get_by_role("button", name="취소").first.click(timeout=3000)
            print("  - '작성 중인 글' 안내 창: 취소(새로 작성)")
    except Exception:
        pass
    for sel in ["button.se-help-panel-close-button", 'button[aria-label="닫기"]']:
        try:
            if fr.locator(sel).count():
                fr.locator(sel).first.click(timeout=2000)
        except Exception:
            pass


def last_component_kind(fr):
    """본문 마지막 컴포넌트가 text/image/code 중 무엇인지."""
    return fr.evaluate(
        """() => {
            const cs = [...document.querySelectorAll('.se-component')]
                .filter(c => !c.classList.contains('se-documentTitle'));
            const c = cs[cs.length - 1];
            if (!c) return 'none';
            if (c.classList.contains('se-text')) return 'text';
            if (c.classList.contains('se-image')) return 'image';
            if (c.classList.contains('se-code')) return 'code';
            return c.className;
        }"""
    )


def click_end_of_last_paragraph(fr, page):
    """마지막 텍스트 문단의 '오른쪽 아래 끝'을 눌러 커서를 글 맨 끝에 둔다.
    (문단 가운데를 누르면 커서가 글 중간에 들어가 사진이 문장 사이에 끼었다.)"""
    para = fr.locator(".se-component.se-text .se-text-paragraph").last
    para.scroll_into_view_if_needed(timeout=3000)
    box = para.bounding_box()
    para.click(position={"x": max(box["width"] - 2, 1), "y": max(box["height"] - 3, 1)}, timeout=3000)
    page.keyboard.press("End")


def go_to_end(fr, page):
    """글 맨 끝에 커서를 둔다. 마지막이 사진·코드면 그 아래에 빈 문단을 만든다."""
    kind = last_component_kind(fr)
    if kind != "text":
        # 사진·코드 컴포넌트를 선택한 뒤 Enter → 아래에 새 텍스트 문단
        last = fr.locator(".se-component").last
        last.scroll_into_view_if_needed(timeout=3000)
        box = last.bounding_box()
        last.click(position={"x": 5, "y": max(box["height"] - 5, 1)}, timeout=3000)
        if kind == "code":
            page.keyboard.press("Control+End")
            page.keyboard.press("ArrowDown")
        else:
            page.keyboard.press("Enter")
        time.sleep(0.5)
        if last_component_kind(fr) != "text":
            raise RuntimeError(f"마지막 {kind} 아래에 새 문단을 만들지 못함 — 그 아래를 직접 클릭해 주세요")
    click_end_of_last_paragraph(fr, page)


CLIP_PS1 = Path(__file__).with_name("clip_html.ps1")
CLIP_TMP = Path.home() / ".naver-post-clip.html"


STRIKE_BTN = 'button[data-name="strikethrough"], button[class*="strikethrough"], button:has-text("취소선")'


def strike_on(fr):
    btn = fr.locator(STRIKE_BTN).first
    state = (btn.get_attribute("class") or "") + " " + (btn.get_attribute("aria-pressed") or "")
    return any(k in state for k in ("se-is-selected", "se-is-on", "true"))


# 네이버 도구막대 버튼은 data-name으로 구분하고, 켜진 상태는 se-is-selected 클래스로 나타난다
# (예: 굵게 data-name="bold", 글자 크기 15 data-name="font-size" data-value="fs15")
BOLD_BTN = 'button[data-name="bold"]'
BASE_PX = 15  # 본문 기본 글꼴: 본문 / 나눔고딕 / 15 / 굵게 꺼짐


def is_selected(btn):
    """도구막대 버튼이 켜져 있는지. 굵게가 켜지면 class에 se-is-selected가 붙고 툴팁이 '굵기 해제'로 바뀐다 (확인함)."""
    return "se-is-selected" in (btn.get_attribute("class") or "")


def bold_off_at_cursor(fr):
    """커서 위치에 굵게가 켜져 있으면 끈다. 화면에 보이는 맨 위 도구막대의 버튼만 쓴다
    (글자 위에 뜨는 작은 도구막대에도 같은 버튼이 있다).
    (제목 바로 다음에 코드·사진이 오면, 그 아래 새 문단이 제목의 굵기·크기를 물려받았다)"""
    btn = fr.locator(f"{BOLD_BTN}:visible")
    if not btn.count():
        return  # 코드 블록 안처럼 굵게 버튼이 없는 자리
    if is_selected(btn.first):
        btn.first.click(timeout=2000)
        print("  - 켜져 있던 굵게를 껐음")


def reset_text_style(fr):
    """붙여넣기 전에 커서 위치의 굵게를 끈다.
    글자 크기는 도구막대로 바꾸지 않는다. 코드 블록 다음에는 도구막대에 코드 글자 크기가 보여서
    15가 아닌 줄 알고 크기 목록을 열려다 시간 초과가 났다. 크기는 with_base_size()가 문단에 15px를 직접 적어 맞춘다."""
    try:
        bold_off_at_cursor(fr)
    except Exception as e:
        print(f"  - 굵게 끄기 실패 ({e.__class__.__name__}). 붙여넣은 뒤 그 문단이 굵게 나왔는지 확인해 주세요")


def with_base_size(chunk):
    """크기를 정하지 않은 문단·목록에 본문 기본 크기(15px)를 직접 적는다.
    정하지 않으면 붙여넣을 때 커서 위치의 크기(예: 바로 앞 제목의 19px)를 따라간다. 인용구는 건드리지 않는다."""
    quotes = []

    def keep(m):
        quotes.append(m.group(0))
        return f"@@QUOTE{len(quotes) - 1}@@"

    chunk = re.sub(r"<blockquote.*?</blockquote>", keep, chunk, flags=re.S)

    def wrap(m):
        tag, attrs, body = m.group(1), m.group(2) or "", m.group(3)
        if "font-size" in body or body.strip() in ("", "<br>") or "<ul" in body or "<ol" in body:
            return m.group(0)
        return f'<{tag}{attrs}><span style="font-size:{BASE_PX}px">{body}</span></{tag}>'

    chunk = re.sub(r"<(p|li)(\s[^>]*)?>(.*?)</\1>", wrap, chunk, flags=re.S)
    for i, q in enumerate(quotes):
        chunk = chunk.replace(f"@@QUOTE{i}@@", q)
    return chunk


def strike_off_at_cursor(fr):
    """커서 위치에 취소선이 켜져 있으면 끈다."""
    try:
        if fr.locator(STRIKE_BTN).count() and strike_on(fr):
            fr.locator(STRIKE_BTN).first.click(timeout=2000)
            print("  - 켜져 있던 취소선을 껐음")
    except Exception:
        pass


def clear_strike_everywhere(fr, page):
    """본문 전체를 선택해 취소선을 없앤다.
    일부에만 취소선이 있으면 한 번 누를 때 전체가 켜지므로, 켜진 상태면 한 번 더 눌러 끈다."""
    if not fr.locator(STRIKE_BTN).count():
        print("  - 취소선 버튼을 찾지 못해 전체 정리는 건너뜀")
        return
    click_end_of_last_paragraph(fr, page)
    page.keyboard.press("Control+A")
    time.sleep(0.5)
    btn = fr.locator(STRIKE_BTN).first
    btn.click(timeout=2000)
    time.sleep(0.3)
    if strike_on(fr):
        btn.click(timeout=2000)
    click_end_of_last_paragraph(fr, page)


def paste_html(page, chunk):
    """Windows 클립보드에 HTML로 넣고 Ctrl+V. (손으로 붙여넣었을 때와 같은 결과)"""
    CLIP_TMP.write_text(chunk, encoding="utf-8")
    subprocess.run(
        ["powershell", "-STA", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(CLIP_PS1), "-Path", str(CLIP_TMP)],
        check=True,
    )
    page.keyboard.press("Control+V")
    time.sleep(1.5)


def insert_image(fr, page, path):
    before = fr.locator(".se-component.se-image").count()
    with page.expect_file_chooser(timeout=10000) as fc:
        fr.locator('button:has-text("사진")').first.click()
    fc.value.set_files(path)
    end = time.time() + 60
    while time.time() < end and fr.locator(".se-component.se-image").count() <= before:
        time.sleep(1)
    time.sleep(1)


def insert_code(fr, page, code):
    before = fr.locator(".se-component.se-code").count()
    fr.locator('button:has-text("소스코드")').first.click()
    end = time.time() + 10
    while time.time() < end and fr.locator(".se-component.se-code").count() <= before:
        time.sleep(0.5)
    time.sleep(0.5)
    lines = code.split("\n")
    for i, line in enumerate(lines):
        page.keyboard.insert_text(line)
        if i < len(lines) - 1:
            page.keyboard.press("Enter")
    time.sleep(0.5)
    set_code_style(fr)


CODE_STYLE = "회색 가로줄 배경"  # 코드 블록 도구막대의 두 번째 스타일


def set_code_style(fr):
    """방금 넣은 코드 블록에 '회색 가로줄 배경' 스타일을 고른다."""
    for sel in [
        f'button:has-text("{CODE_STYLE}")',
        f'button[aria-label*="{CODE_STYLE}"]',
        f'button[title*="{CODE_STYLE}"]',
        f'[data-name*="{CODE_STYLE}"]',
    ]:
        btn = fr.locator(sel)
        try:
            if btn.count():
                btn.first.click(timeout=3000)
                time.sleep(0.5)
                return
        except Exception:
            pass
    # 이름으로 못 찾으면, 화면에 보이는 '툴팁에 회색 가로줄 배경'이 있는 요소의 버튼을 찾는다
    tip = fr.get_by_text(CODE_STYLE, exact=True)
    if tip.count():
        tip.first.locator("xpath=ancestor-or-self::button[1]").click(timeout=3000)
        return
    raise RuntimeError(f"코드 스타일 '{CODE_STYLE}' 버튼을 찾지 못함 — 도구막대 두 번째 버튼을 직접 눌러 주세요")


KIND_NAME = {"title": "제목", "html": "본문", "image": "사진", "code": "소스코드"}


def describe(kind, val, width=24):
    """콘솔에 보여 줄 단계 설명. 예: 사진 01-excel.png, 본문 "이 글은 AI…", 소스코드 11줄"""
    name = KIND_NAME.get(kind, kind)
    if kind == "title":
        return f'{name} "{val}"'
    if kind == "image":
        return f"{name} {Path(val).name}"
    if kind == "code":
        return f"{name} {len(val.splitlines())}줄"
    words = " ".join(text_of(val).split())
    if not words:
        return f"{name} (빈 줄)"
    return f'{name} "{words[:width]}…"' if len(words) > width else f'{name} "{words}"'


def summary(segs):
    """예: 27단계: 제목 1, 사진 12, 본문 13, 소스코드 1"""
    counts = {}
    for kind, _ in segs:
        name = KIND_NAME.get(kind, kind)
        counts[name] = counts.get(name, 0) + 1
    return f"{len(segs)}단계: " + ", ".join(f"{k} {v}" for k, v in counts.items())


def check_extra_args(extra, args):
    """알 수 없는 인자가 있으면 argparse의 영어 오류 대신 무엇이 잘못됐는지 한국어로 알린다.
    흔한 경우: 터미널에 남아 있던 이전 명령 뒤에 새 명령을 붙여넣어 명령 두 개가 한 줄이 됐다.
    (이때 앞 명령의 --url 끝에 'python'이 붙어 주소도 망가진다)"""
    url = args.url or ""
    glued = url.lower().endswith(("python", "python.exe", "py")) or any(
        x.lower().endswith("post_naver.py") or x.lower() in ("python", "python.exe", "py") for x in extra)
    if glued:
        sys.exit("명령 두 개가 한 줄에 이어 붙었습니다. 터미널에 남아 있던 이전 명령 뒤에 새 명령이 붙은 것 같습니다.\n"
                 "터미널 줄을 비우고(Esc) 명령 하나만 다시 붙여넣어 실행하세요.")
    if extra:
        sys.exit(f"알 수 없는 인자: {' '.join(extra)}\n"
                 "사용법: python post_naver.py 초안.html [--url 글쓰기주소] [--dry-run] [--step] [--pause-on-fail]\n"
                 "파일 경로에 빈칸이 있으면 큰따옴표로 감싸세요.")


def main():
    global POST_HTML
    ap = argparse.ArgumentParser(description="네이버 블로그 글쓰기 화면에 초안 HTML을 넣는다 (발행은 사람이)")
    ap.add_argument("html", help="초안 HTML 파일")
    ap.add_argument("--url", default=DEFAULT_URL,
                    help="글쓰기 주소 (카테고리 포함). 없으면 환경 변수 NAVER_BLOG_WRITE_URL")
    ap.add_argument("--dry-run", action="store_true", help="넣을 순서만 출력")
    ap.add_argument("--step", action="store_true", help="단계마다 Enter를 기다림")
    ap.add_argument("--pause-on-fail", action="store_true", help="실패하면 Enter를 기다림 (기본: 기록만 하고 계속)")
    args, extra = ap.parse_known_args()
    check_extra_args(extra, args)
    POST_HTML = Path(args.html).resolve()
    if not POST_HTML.exists():
        sys.exit(f"초안 파일이 없습니다: {POST_HTML}")

    segs = build_segments()
    log_path = start_log(args.dry_run)
    if args.dry_run:
        for i, (kind, val) in enumerate(segs, 1):
            print(f"{i:2}. {describe(kind, val, 50)}")
        print(f"\n{summary(segs)}")
        print(f"로그: {log_path}")
        return
    if not args.url:
        sys.exit('글쓰기 주소가 없습니다. --url "https://blog.naver.com/<아이디>?Redirect=Write&categoryNo=<번호>"를 붙이거나 '
                 "환경 변수 NAVER_BLOG_WRITE_URL에 넣어 주세요.")

    # 실제로 넣을 때는 콘솔 줄마다 연월일 시분초를 붙인다
    sys.stdout = TimestampWriter(sys.stdout)
    print(f"시작: {POST_HTML.name} ({summary(segs)})")
    print(f"로그: {log_path}")

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(PROFILE_DIR), channel="chrome", headless=False, viewport=None,
            args=["--start-maximized"],
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(args.url)

        if "nid.naver.com" in page.url or "login" in page.url:
            print("\n열린 Chrome 창에서 네이버에 로그인하세요. 로그인이 끝나면 자동으로 이어집니다 (최대 5분).")
            page.wait_for_url(re.compile(r"blog\.naver\.com"), timeout=300_000)
            if "Redirect=Write" not in page.url:
                page.goto(args.url)

        fr = find_editor_frame(page)
        time.sleep(2)
        dismiss_popups(fr)

        failed = []
        for i, (kind, val) in enumerate(segs, 1):
            if args.step:
                input(f"[{i}/{len(segs)}] {describe(kind, val)} 넣기 — Enter를 누르세요")
            try:
                if kind == "title":
                    fr.locator(".se-documentTitle .se-text-paragraph, .se-title-text").first.click()
                    page.keyboard.insert_text(val)
                    # 제목 다음 본문으로 이동
                    fr.locator(".se-component.se-text").first.click()
                elif kind == "html":
                    go_to_end(fr, page)
                    strike_off_at_cursor(fr)
                    reset_text_style(fr)
                    paste_html(page, with_base_size(val))
                elif kind == "code":
                    go_to_end(fr, page)
                    insert_code(fr, page, val)
                elif kind == "image":
                    go_to_end(fr, page)
                    insert_image(fr, page, val)
                print(f"  OK {i}/{len(segs)} {describe(kind, val)}")
            except (PWTimeout, Exception) as e:
                msg = str(e).splitlines()[0] if str(e) else ""
                print(f"  실패 {i}/{len(segs)} {describe(kind, val)}: {e.__class__.__name__}: {msg}")
                failed.append((i, describe(kind, val, 50)))
                if args.pause_on_fail:
                    input("  화면에서 직접 처리한 뒤 Enter를 누르면 다음 단계로 넘어갑니다")

        try:
            clear_strike_everywhere(fr, page)
        except Exception as e:
            print(f"  - 취소선 정리 실패: {e.__class__.__name__} — 전체 선택(Ctrl+A) 후 취소선 버튼을 직접 눌러 주세요")

        print("\n다 넣었습니다. 발행은 누르지 않았습니다. 화면을 확인하고 직접 '발행'을 누르세요.")
        if failed:
            print("직접 손봐야 할 단계:")
            for i, what in failed:
                print(f"  {i}. {what}")
        print("브라우저 창을 닫으면 스크립트도 끝납니다 (임시저장·발행 후 닫으세요).")
        try:
            page.wait_for_event("close", timeout=0)
        except Exception:
            pass
        try:
            ctx.close()
        except Exception:
            pass


if __name__ == "__main__":
    # 터미널·파이프 어디서 실행해도 한글이 깨지지 않게 (python -X utf8 없이도 됨)
    for stream in (sys.stdout, sys.stderr):
        try:
            # line_buffering: 파일·파이프로 출력할 때도 진행 상황이 바로바로 찍히게
            stream.reconfigure(encoding="utf-8", line_buffering=True)
        except Exception:
            pass
    try:
        main()
    except KeyboardInterrupt:
        print("\n중단했습니다. 편집기에 들어간 내용은 네이버가 자동 임시저장한 만큼 남아 있습니다.")
        sys.exit(130)
    except Exception as e:
        # 브라우저 창을 먼저 닫은 경우 등은 길게 오류를 보이지 않고 한 줄로 알린다
        if "closed" in str(e).lower() or "Target page" in str(e):
            print("\n브라우저가 닫혀서 끝냈습니다.")
            sys.exit(0)
        raise
