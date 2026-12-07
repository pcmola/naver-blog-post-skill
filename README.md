# naver-blog-post: 네이버 블로그 글쓰기 스킬 (Claude Code)

Claude Code가 프로젝트(코드, 커밋 기록, README)를 보고 네이버 블로그 글을 쓰고, 그 글을 네이버 글쓰기 화면에 채워 넣는 스킬입니다.

네이버 블로그에는 외부 프로그램이 글을 쓰는 공식 API가 없습니다. 그래서 이 스킬은 이렇게 동작합니다.

1. Claude가 글 초안을 HTML 파일로 씁니다.
2. **사용자가 직접** `post_naver.py`를 실행합니다. Chrome 창이 열리고, 스크립트가 편집기의 버튼을 눌러 제목, 본문, 소스코드 블록, 사진을 순서대로 넣습니다.
3. 확인하고 **발행은 사용자가 누릅니다.** 스크립트는 발행 버튼을 누르지 않습니다.

## 하는 일

- 본문은 서식(굵게, 목록, 링크, 인용구)을 살려 붙여넣습니다.
- 코드는 편집기의 '소스코드' 버튼으로 넣고, '회색 가로줄 배경' 스타일을 고릅니다.
- 사진은 '사진' 버튼으로 내 PC의 파일을 올립니다.
- 큰 제목·작은 제목에 번호(1. / 1.1.)를 붙이고, 맨 위에 목차를 만듭니다.
- 네이버 편집기에서 겪은 문제를 피합니다: 붙여넣을 때 켜지는 취소선, 앞 문단(제목)의 굵기·크기가 다음 문단으로 번지는 문제, 사진이 문장 중간에 끼는 문제.
- README의 mermaid 다이어그램을 블로그용 그림(직각 선, 큰 글자)으로 만들어 줍니다.
- 글 제목을 넣은 대표 이미지(표지)를 만들어 첫 사진으로 넣습니다.
- 실행 기록을 초안 폴더의 `log/`에 파일로 남깁니다 (`초안이름_연월일_시분초.log`, 시험 실행은 `_dry-run`).

## 준비물

- Windows (클립보드에 서식 있는 HTML을 넣을 때 PowerShell을 씁니다)
- Google Chrome
- Python 3.10 이상, Playwright
  ```
  pip install playwright
  ```
  다이어그램 그림을 만들려면 `playwright install chromium`도 한 번 실행합니다.

## 설치

설치하면 이 GitHub 저장소에서 받아 옵니다. `pcmola/naver-blog-post-skill`은 GitHub 주소(아이디/저장소 이름)를 줄여 쓴 것입니다.

**플러그인으로 설치** (터미널의 Claude Code에서)
```
/plugin marketplace add pcmola/naver-blog-post-skill
/plugin install naver-blog-post@naver-blog-post-skill
```
첫 줄은 이 저장소를 '플러그인을 받아 올 곳'으로 등록하고, 둘째 줄은 그 목록에서 스킬을 골라 설치합니다.

**VS Code 확장에서 쓸 때**
VS Code 확장에서는 `/plugin` 명령이 되지 않습니다. 터미널에서 같은 일을 하는 명령을 씁니다.
```
claude plugin marketplace add pcmola/naver-blog-post-skill
claude plugin install naver-blog-post@naver-blog-post-skill
```
`claude` 명령이 없으면 아래처럼 직접 복사합니다.

**직접 복사**
`plugins/naver-blog-post/skills/naver-blog-post` 폴더를 사용자 폴더의 `.claude/skills/` 아래에 복사합니다.
```
C:\Users\<사용자>\.claude\skills\naver-blog-post\SKILL.md
C:\Users\<사용자>\.claude\skills\naver-blog-post\scripts\...
```

## 사용

Claude Code에서 프로젝트 폴더를 열고 이렇게 말하면 됩니다.

> 이 프로젝트 만든 과정을 네이버 블로그 글로 써 줘

Claude가 자료를 모아 초안 HTML을 쓰고, 넣을 순서를 확인한 뒤 실행할 명령어를 알려 줍니다. 명령어는 이런 모양입니다.

```
python <스킬 폴더>/scripts/post_naver.py 초안.html --url "https://blog.naver.com/<아이디>?Redirect=Write&categoryNo=<카테고리 번호>"
```

- 글쓰기 주소는 환경 변수 `NAVER_BLOG_WRITE_URL`에 넣어 두면 `--url`을 빼도 됩니다.
- 처음 실행하면 열린 Chrome 창에서 네이버에 직접 로그인합니다. 로그인이 끝나면 스크립트가 알아서 이어 갑니다.
- `--dry-run`: 넣을 순서와 사진 파일만 확인합니다.
- `--pause-on-fail`: 실패한 단계에서 멈춥니다. 기본은 기록만 하고 끝에 모아서 보여 줍니다.

초안 HTML 형식과 글 규칙은 [SKILL.md](plugins/naver-blog-post/skills/naver-blog-post/SKILL.md)에 있습니다.

## 주의

- **네이버 운영정책**: 네이버는 자동화 프로그램 사용을 제한합니다. 이 도구는 자기 블로그에 자기 글 한 편을, 자기가 지켜보는 창에서 넣는 용도로만 쓰세요. 글을 대량으로 올리는 데 쓰면 안 됩니다.
- **로그인 정보가 남는 폴더**: 로그인 상태는 사용자 폴더의 `.naver-post-profile`에 저장됩니다. 이 폴더가 남에게 넘어가면 내 계정으로 로그인할 수 있습니다. 공유하거나 저장소에 올리지 마세요.
- **실행 중 클립보드**: 스크립트가 클립보드를 계속 바꾸니, 실행 중에는 복사·붙여넣기를 하지 마세요.
- **남이 만든 스킬**: 스킬은 내 PC에서 스크립트를 실행합니다. 이 스킬을 포함해, 남이 공개한 스킬은 SKILL.md와 스크립트를 읽어 보고 설치하세요.
- 네이버 편집기 화면이 바뀌면 버튼을 못 찾을 수 있습니다. 그때는 실패한 단계가 터미널에 표시되고, 그 부분만 직접 넣으면 됩니다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `SKILL.md` | 작업 순서, 글 규칙, 초안 형식 |
| `scripts/post_naver.py` | 초안 HTML을 네이버 글쓰기 화면에 넣는 스크립트 |
| `scripts/clip_html.ps1` | Windows 클립보드에 서식 있는 HTML을 넣는 도우미 |
| `scripts/render_mermaid.py` | 마크다운의 mermaid 다이어그램을 블로그용 그림으로 |
| `scripts/make_cover.py` | 대표 이미지(표지) 만들기. 네이버는 첫 사진을 대표로 쓴다 |

이 스킬과 스크립트는 Claude Code로 만들었습니다.

## 라이선스

MIT. 자유롭게 쓰고 고쳐도 되며, 저작권 표시와 라이선스 문구만 남겨 주세요. 자세한 내용은 [LICENSE](LICENSE)에 있습니다.
