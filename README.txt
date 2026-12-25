주식 4스타 올인원 — 독립 실행형 PWA (4스타 계산기 + 패턴 탐색기 + 무료 자동 스캔)
================================================================================

■ 이 폴더(저장소 루트)에 들어 있는 파일
- index.html                : 앱 본체 (단독 HTML · 외부 CDN/이미지 없음)
                              상단 2탭 「📊 4스타 계산기」 / 「🔎 패턴 탐색기」
- manifest.json             : PWA 설치 정보 (앱 이름·아이콘·theme_color #e53935)
- sw.js                     : 서비스 워커 (캐시 stock-4star-v4 · 예전 버전 캐시 자동 삭제)
                              latest-scan.json·HTML은 network-first, 아이콘은 stale-while-revalidate
- icons/                    : 빨간 번개 4스타 아이콘 8종 (192/512/180, maskable 192/512, 파비콘, .ico)
- data/latest-scan.json     : 164종목 자동 스캔 결과 (미국 84 · 코스피 80, 코스닥 제외)
- scripts/generate_scan.py  : 스캔 스크립트 (Naver / Yahoo 시세 → patterns.analyze_stock)
- scripts/patterns.py       : 박스권 돌파 + 컵 앤 핸들 분석 엔진 (mini-apps/stock-allinone/patterns.py 원본)
- .github/workflows/daily-scan.yml : GitHub Actions 매일 자동 스캔 워크플로
- .nojekyll                 : GitHub Pages에서 폴더를 그대로 올리기 위한 빈 파일
- README.txt                : 이 안내문

■ GitHub Pages 배포 (저장소 루트에 이 폴더의 내용을 그대로 올림)
1) 공개 저장소(예: stock-4star-allinone)를 만들고 이 폴더의 모든 파일(.github, .nojekyll 포함)을 main 브랜치 루트에 push
2) Settings → Pages → Branch: main / 폴더: / (root) → Save
3) 잠시 뒤 https://<아이디>.github.io/<저장소이름>/ 가 열립니다.
   (기존 stock-4star 저장소에 덮어써도 됩니다. 서비스 워커 캐시 v4가 예전 버전 캐시를 자동 삭제합니다.)

■ 자동 스캔 (서버 비용 0원)
- GitHub Actions `.github/workflows/daily-scan.yml`
  · 예약: cron '35 22 * * 1-5' (UTC 월~금 22:35 = 한국시간 화~토 07:35)
  · 수동: Actions 탭 → 「주식 4스타 올인원 — 매일 자동 스캔」 → Run workflow
  · `python scripts/generate_scan.py --out data/latest-scan.json` 실행 후
    변경이 있을 때만 data/latest-scan.json 을 커밋·푸시 ([skip ci])
- 워크플로가 data/latest-scan.json 을 바꿀 수 있도록 저장소 Settings → Actions → General →
  Workflow permissions 가 "Read and write permissions" 인지 확인하세요(워크플로에도 permissions: contents: write 선언).

■ 단독 실행으로 스캔해 보기 (PC)
  pip install requests numpy
  python scripts/generate_scan.py --out data/latest-scan.json
  (선택) 디버그용: --workers 4  --vol-mult 4.0  --box-days 30

■ 앱 사용
- 4스타 계산기: 원/달러, 손절·익절 %, 안전 기준·2% 손실·등분 나누기, 40/30/30 분할 매수,
  손절·익절 자동주문표, 보유 종목(localStorage), 4원칙 체크리스트, 손실 복구 계산기, 10번 시뮬레이터
- 패턴 탐색기: 164종목 즉시 검색(한글명·영문명·티커), 시장(전체/미국/코스피) ·
  판정(일치+근접/일치/근접/전체) · 패턴(전체/박스권/컵앤핸들) 필터,
  인라인 SVG 차트(20일선 + 박스권/컵핸들 구간 + 거래량 급증선), 「이 종목 계산기로 넘기기 →」
- 저장 값(설정·보유 종목)은 이 기기 브라우저(localStorage) 안에만 남습니다.
- 투자 추천이 아닌 조건 검색·계산 도구입니다.
