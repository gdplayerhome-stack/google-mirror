# google-mirror

네이버 블로그 3종(커스티바이브, 노머니핫이슈, 노빠꾸테크토닉)의 **공개 RSS 정보만** 이용해 생성하는 구글 색인용 정적 요약 아카이브입니다.

- 본문 전체 복사를 하지 않고, 제목(후행 식별 코드 제거)·썸네일·RSS 요약·원본 링크(`isBasedOn`)만 제공합니다.
- `data/posts.json`에 누적 저장하여 RSS 50건 윈도우를 벗어난 이전 글도 유지합니다.
- GitHub Actions가 매 1시간마다 기본 `GITHUB_TOKEN`으로 RSS를 동기화하고 GitHub Pages에 배포합니다.

## 로컬 빌드

```bash
python build.py
```

생성된 정적 파일은 `dist/` 폴더에 출력됩니다.
