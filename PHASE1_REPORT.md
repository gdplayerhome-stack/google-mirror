# 구글 색인 미러 사이트 1단계 설계 보고서 (Meta Muse 협업)

- **작성일**: 2026-12-30
- **작업 폴더**: `D:\google_mirror`
- **목적**: 네이버 블로그 3종의 RSS(본문 스크래핑 금지)만으로 구글 검색에 색인 가능한 요약 미러 사이트를 구축·운영하여, 네이버 검색 누락 기간의 구글 유입 우회로를 확보
- **주의 준수**: 호스팅 가입·도메인 구매·외부 계정 생성 미진행, 블로그 본문 스크래핑 미진행, `THEHYUNDAIHI_AUTO` 미접근, 토큰/비밀번호/쿠키 미포함

---

## 1. RSS 3종 실측 검증 결과

검증 스크립트: [check_rss.py](file:///D:/google_mirror/check_rss.py)  
원본 결과: [rss_check_result.json](file:///D:/google_mirror/rss_check_result.json)

| 블로그명 | 블로그 ID | RSS URL | HTTP | 응답 크기 | 글 수 | title | link/guid | pubDate | 요약(description) | 썸네일(`img`) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 커스티바이브 | `noppakuc` | `https://rss.blog.naver.com/noppakuc.xml` | 200 | 111.3 KB | 50 | 50/50 | 50/50 | 50/50 | 50/50 | 50/50 |
| 노머니핫이슈 | `newsbreaker` | `https://rss.blog.naver.com/newsbreaker.xml` | 200 | 111.0 KB | 50 | 50/50 | 50/50 | 50/50 | 50/50 | 50/50 |
| 노빠꾸테크토닉 | `noppaku` | `https://rss.blog.naver.com/noppaku.xml` | 200 | 109.6 KB | 50 | 50/50 | 50/50 | 50/50 | 50/50 | 50/50 |

### 확인된 세부 사항
- **모든 필수 항목 추출 가능**: 3개 피드 모두 최신 50건 전체에서 제목, 링크, 발행일, 요약 텍스트(평문 약 360~375자), 썸네일 이미지 URL(`blogthumb.pstatic.net/...?type=s3`)이 100% 포함되어 있습니다.
- **추가 활용 가능 필드**: `category`, `author`, `tag`, `guid` 모두 제공됩니다.
- **클린 URL 확보**: `link`에는 `?fromRss=true&trackingCode=rss`가 붙지만, `guid`는 깔끔한 원본 URL(`https://blog.naver.com/<blog_id>/<logNo>`) 형태입니다. `logNo`를 고유 슬러그/파일명으로 쓰면 URL이 안정적입니다.
- **RSS 50건 한계 대응 필요**: 네이버 RSS는 피드당 최신 50개만 반환합니다. 새 글이 쌓여도 이전 글이 사이트에서 사라지지 않도록 **`data/posts.json`에 누적 저장(upsert)** 해야 합니다.
- **썸네일 핫링크 주의**: `blogthumb.pstatic.net` 이미지는 외부 도메인에서 `Referer` 제한으로 깨질 수 있으므로, 2단계 구현 시 `<img referrerpolicy="no-referrer">` 테스트를 우선 적용하고, 차단 시 빌드 단계에서 썸네일만 로컬 `assets/thumbs/`에 캐싱하는 대안을 둡니다.
- **참고(제목 패턴)**: 커스티바이브·노머니핫이슈·노빠꾸테크토닉의 최신 글 제목 끝에 `V2C9`, `N2H6`, `[V3N6]` 같은 관리 코드가 붙어 있습니다. 미러의 `<title>`/`<h1>`에서 그대로 둘지, 표시용으로만 정리할지는 2단계 전에 Muse/사용자 확인이 필요합니다.

---

## 2. 무료 호스팅 옵션 비교

| 항목 | GitHub Pages | Cloudflare Pages | Blogger |
| --- | --- | --- | --- |
| **비용** | 무료 (공개 저장소 기준) | 무료 (무제한 대역폭, 월 500회 빌드) | 무료 |
| **기본 도메인** | `<user>.github.io/<repo>` | `<project>.pages.dev` | `<name>.blogspot.com` |
| **Search Console 소유 확인** | 매우 쉬움 (HTML 파일 업로드 또는 `<meta>` 태그) | 매우 쉬움 (HTML 파일/`<meta>`/DNS TXT) | 가능 (자동 또는 `<meta>` 태그) |
| **사이트맵 제출** | `sitemap.xml` / `robots.txt` 자유 구성 | `sitemap.xml` / `robots.txt` 자유 구성 | 기본 제공되나 구조 커스텀 제한 |
| **자동 동기화 난이도** | **낮음** (GitHub Actions cron으로 RSS 수집 → HTML 생성 → 자동 커밋/배포) | 낮음~중간 (GitHub 연동 + Actions로 데이터 커밋 시 자동 재배포) | **높음** (Blogger API OAuth 토큰/갱신 관리 필요, RSS 3종 병합 제어 불편) |
| **SEO/마크업 제어력** | 완전 제어 (`canonical`, JSON-LD, 정적 HTML) | 완전 제어 (헤더·리다이렉트까지 제어 가능) | 제한적 (테마 제약, 중복 구조 위험) |
| **보안/토큰 부담** | 없음 (`GITHUB_TOKEN` 기본 제공) | 낮음 (Git 연동 시 별도 토큰 불필요) | 높음 (Google OAuth 자격증명 필요) |

### 추천안: **GitHub Pages + GitHub Actions (1순위 추천)**
- **이유**:
  1. 별도 서버나 PC 상시 가동 없이 **GitHub Actions 스케줄(cron)**만으로 RSS 수집 → 누적 JSON 갱신 → 정적 HTML/`sitemap.xml` 생성 → 배포까지 한 저장소에서 끝납니다.
  2. 외부 API 키·OAuth 토큰·비밀번호를 관리할 필요가 없어 보안 리스크가 가장 낮습니다.
  3. 정적 HTML로 제공되므로 구글봇 크롤링·색인 속도가 빠르고, `robots.txt`, `sitemap.xml`, `canonical`, JSON-LD를 완전히 제어할 수 있습니다.
  4. 나중에 트래픽이 늘거나 커스텀 도메인/헤더 제어가 필요해지면 동일 저장소를 그대로 **Cloudflare Pages**에 연결해 5분 내 이전할 수 있습니다.

---

## 3. 미러 페이지 구조 및 canonical 설계

### 사이트 URL 구조 (예시)
```text
/                                   # 전체 통합 최신 글 허브 (3개 블로그 통합)
/blog/noppakuc/                     # 커스티바이브 전용 목록
/blog/newsbreaker/                  # 노머니핫이슈 전용 목록
/blog/noppaku/                      # 노빠꾸테크토닉 전용 목록
/posts/noppakuc/<logNo>/            # 개별 글 요약 미러 페이지
/posts/newsbreaker/<logNo>/         # 개별 글 요약 미러 페이지
/posts/noppaku/<logNo>/             # 개별 글 요약 미러 페이지
/sitemap.xml                        # 전체 URL 자동 생성 (lastmod 포함)
/robots.txt                         # Allow: / + Sitemap 경로 명시
```

### 개별 글 페이지 구성 요소
- **본문 전체 복사 금지**: RSS에서 받은 정보만 사용
- **표시 요소**:
  - `<h1>`: 글 제목
  - 메타 영역: 블로그명, 카테고리, 발행일(`YYYY-MM-DD HH:mm KST`), 태그
  - 썸네일 이미지 1장 (`alt`는 글 제목, `loading="lazy"`, `referrerpolicy="no-referrer"`)
  - RSS 요약 텍스트(약 360자 평문)
  - 명확한 CTA 버튼: **"네이버 블로그에서 원문 보기 →"** (`href="<guid>"`, `target="_blank" rel="noopener noreferrer"`)
  - 하단 탐색 강화(Thin Content 완화): 같은 블로그의 최근 관련 글 4~5개 내부 링크 + 통합 허브 이동 링크
- **구조화 데이터(JSON-LD)**: `BlogPosting` 스키마 적용 (`headline`, `datePublished`, `image`, `description`, `author`, `isBasedOn`으로 네이버 원본 URL 명시)

### `canonical` 처리 전략
- **옵션 A — `self-canonical` 적용 (권장)**
  - `<link rel="canonical" href="https://<미러도메인>/posts/<blog_id>/<logNo>/">`
  - **이유**: 이 프로젝트의 목적은 **"구글에 미러 페이지가 색인되어 유입 우회로 역할을 하는 것"**입니다. 만약 canonical을 네이버 원본 URL로 지정하면, 구글은 미러 페이지를 검색 결과에서 제외하려 하므로(중복/대체 페이지 처리) 목적을 달성할 수 없습니다.
  - 대신 **요약본(360자) + 출처 명시 + 원문 이동 CTA + `isBasedOn`** 조합으로 중복 콘텐츠 및 저품질 복사 리스크를 낮춥니다.
- **옵션 B — 네이버 원본으로 cross-domain canonical (비권장)**
  - 중복 문제는 피하지만 구글 색인 우회로 목적에 맞지 않음.

---

## 4. 자동 동기화 방식 설계

### 흐름도
```text
[GitHub Actions Schedule (예: 30분 또는 1시간 주기)]
        │
        ▼
1. RSS 3종 fetch (noppakuc, newsbreaker, noppaku)
   - User-Agent 지정, 타임아웃 20초, 피드 1개 실패 시 다른 피드는 계속 처리
        │
        ▼
2. data/posts.json 병합 (upsert by blog_id + logNo)
   - 기존 글 삭제 금지 (RSS 50건 롤오프 대응)
   - 변경 사항(신규 글 추가 또는 메타 변경) 없으면 종료 → 불필요한 커밋/배포 방지
        │
        ▼
3. 정적 사이트 빌드 (Python 표준 라이브러리만으로 생성 가능)
   - 통합 홈 / 블로그별 목록 / 개별 글 페이지 / sitemap.xml / robots.txt
        │
        ▼
4. 변경분만 git commit & push → GitHub Pages 자동 배포
   - (선택) 배포 성공 시 Search Console 사이트맵 ping 또는 주기적 재크롤링 대기
```

### 권장 감지 주기
- **1시간마다 1회 (추천 기본값)**
  - 블로그 발행 빈도 대비 충분히 빠르고, GitHub Actions 무료 쿼터(월 2,000분) 내에서 여유롭게 운영됩니다(1회 실행 약 15~30초 예상 → 월 약 15~30분 미만 사용).
  - 필요 시 `workflow_dispatch`(수동 즉시 실행)도 함께 열어두어 새 글 발행 직후 즉시 반영 가능.

---

## 5. 2단계 진행 전 Muse / 사용자 확인 사항

1. **호스팅 확정**: 추천안(GitHub Pages + GitHub Actions)으로 진행할지, Cloudflare Pages로 갈지
2. **도메인 정책**: 무료 기본 도메인(`*.github.io` / `*.pages.dev`)으로 바로 시작할지, 별도 커스텀 도메인을 추후 연결할지
3. **canonical 정책**: 목적(구글 색인)에 맞춰 `self-canonical` + 원문 링크/`isBasedOn`으로 확정할지
4. **제목 끝 관리 코드(`V2C9`, `N2H6`, `[V3N6]`)**: 미러 페이지 제목에 그대로 노출할지, 표시 시 제거할지
5. **로컬 작업 방식**: `D:\google_mirror`에서 정적 생성기 프로토타입(로컬 빌드 테스트)을 먼저 만든 뒤 계정 연결 승인 후 배포할지
