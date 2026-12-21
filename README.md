# iboss-slack-bot

아이보스 디지털마케팅뉴스 뉴스클리핑(`https://digitalmarketingnews.co.kr/clipping/`)을 수집하여 Slack으로 발송하고, 실행 결과를 구글 스프레드시트 `raw` 탭에 기록하는 자동화 봇입니다.

## 주요 구현 및 결정 사항 (2026-12-07 작업 내역)

1. **웹 크롤러 (`src/crawler.py`)**
   - 실제 DOM 구조에 맞게 `LIST_LINK_SELECTORS` 최상단에 `div.ListForm div.cell a` 적용 및 `.AB-LF-common`에서 순수 제목만 추출
   - 본문 선택자 `CONTENT_SELECTORS` 최상단에 `.article-body`, `.article` 적용
   - 번호(`1.`, `2.`, ...) 항목별 빈 줄 개행 추가 및 하단 고정 문구(`온라인마케팅 포털, 아이보스`, `[매일 카톡으로 뉴스보기]`, `www.i-boss.co.kr/...`) 제거
2. **Slack Block Kit 발송 (`src/slack_sender.py`)**
   - 번호 제목 `*굵게*` 강조 및 2,900자 초과 시 섹션 자동 분할
   - 하단 `context` 블록에 하이퍼링크(`아이보스 원문 보기`, `매일 카톡으로 뉴스보기`) 및 `원문 전체 보기` 버튼 구성
   - 프로필 이름/아이콘은 Slack App 설정(`Basic Information → Display Information`)에서 관리
3. **구글 시트 로깅 및 중복 발송 방지 (`src/sheets_logger.py`)**
   - 회사 계정 GCP/결제 등록 이슈를 피하기 위해 **Google Apps Script 웹 앱 (`GOOGLE_APPS_SCRIPT_URL`)** 연동 방식 채택 (기존 `gspread` 서비스 계정 방식은 fallback으로 유지)
   - 대상 시트 `raw` 탭에 `일시 | 크롤링 여부 | 전송 여부 | 본문 | 제목 | 원문 URL | 수집 방식 | 항목 1~10` 기록
   - **기발송 중복 차단**: 슬랙 발송 직전 구글 시트 `raw` 탭에서 동일 `원문 URL`(또는 `제목`)의 발송 성공(`전송 여부 = Y`) 이력을 먼저 조회하여, 이미 발송된 게시물이면 중복 발송 및 중복 적재를 자동 스킵(`--force` 옵션으로만 강제 재발송 가능)
4. **GitHub Actions 자동 실행 (`.github/workflows/iboss_clipping.yml`)**
   - 원격 저장소: `https://github.com/sanghoonjeon-sudo/iboss-slack-bot` (`main` 브랜치)
   - 실행 주기: 외부 스케줄러(`cron-job.org`)에서 평일 오전 9시 30분 KST `workflow_dispatch` 트리거 호출 + `concurrency` 직렬화 적용으로 지연된 실행과 수동 실행이 겹쳐도 중복 발송 원천 차단
   - GitHub Secrets 등록 완료: `SLACK_WEBHOOK_URL`, `GOOGLE_APPS_SCRIPT_URL`

## 로컬 실행 방법

```bash
# 드라이런 (슬랙/시트 전송 없이 파싱 및 페이로드 확인)
.venv/bin/python -m src.main --latest --dry-run

# 최신 글 1건 실제 발송 및 시트 로깅 테스트
.venv/bin/python -m src.main --latest
```

> 민감한 Webhook/Apps Script URL은 로컬 `.env`(Git 제외) 및 GitHub Actions Secrets에만 보관합니다.
