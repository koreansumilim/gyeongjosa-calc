# 경조사비 나침반 (gyeongjosa-calc) — 축의금·조의금 적정액 계산기

- **라이브**: https://koreansumilim.github.io/gyeongjosa-calc/
- **저장소**: `koreansumilim/gyeongjosa-calc` (GitHub Pages · main / root)
- **원본 초안**: 1팀(`@limsumi58`) 인계 `2-tool-1-gyeongjosa-gift-calc.html` (2026-12-26)
- **기준 확인일**: 2026-12-27 (NH농협은행·가연 조사 수치 재확인)

## 기능

- 경조사(결혼식 · 장례식 조의금 · 돌잔치) × 관계(가족·친척 / 절친 / 친구·선후배 / 직장 동료 / 지인·안면 / 거래처) × 참석 여부 × 동행 인원(1·2인) × 식대(프리셋 + 직접 입력) × (결혼식) 내 결혼식 때 받은 축의금
- 적정 금액 + 범위(부담 줄이기/더 넉넉하게) + 식대 기준선 + 근거(조사 수치)를 즉시 표시
- 내 경조사 기록장(올해 합계, `localStorage` 키 `kj_gift_compass_v1`), 결과 복사·공유 문구, 전체 지우기

## 조사 기준 (2026-12-27 교차 확인)

- NH농협은행 (2026-05-14 보도 · 2023–2025 축의금 이체 533만 건): 2025년 평균 **11.7만원**, 5만원 42.3% · 10만원 39.7% · 20만원 7.5%, 20·30대 평균 13.8만원, 서울 13.4만원
- 가연 결혼정보 (2026-08-27 보도 · 25~39세 1,008명): 친구 결혼식 참석 적정액 미혼 **13만원** · 기혼 **29만원**, 기혼자 60.6%가 ‘상대가 과거 내 결혼식에 낸 축의금’을 기준으로 선택
- 조선일보·틸리언 프로(2026.5), 인크루트(2025.5), 한국소비자원 식대 조사, 신한은행 「보통사람 금융생활 보고서 2024」

> 참고용 안내이며 공식 기준이 아닙니다. 금액은 조사값과 식대 기준을 바탕으로 한 참고 규칙입니다.

## 갱신 메모

- 조사 수치는 연 1회(농협은행·가연·소비자원 신규 보도 시) 새 값으로 교체합니다. `EVENTS` 기본값과 `why` 문구·조사 자료 표를 함께 갱신하세요.
- 식대 프리셋(`food-select`)도 한국소비자원 조사 갱신 시 맞춥니다.

## 수익화 슬롯

- **AdSense**: placeholder 2곳 제거(승인 광고 단위 수령 후 삽입).
- **쿠팡 파트너스**: `data-aff-slot="coupang-1"` 섹션 `hidden` — 1팀 `?subid=webtool` 단축 링크 발급 후 `hidden` 해제 + 상품 카드 추가. 대가성 문구(`이 페이지는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.`) 유지.
- **AI 부수익 진단기 배너**: `#ai-kit-banner` → https://koreansumilim.github.io/ai-income-finder/ (`target="_blank" rel="noopener"`).
- **GoatCounter**: `koreansumilim` 비공개 통계 — `</body>` 직전 표준 태그 1회.
- **a2hs**: `a2hs.js`(공용과 바이트 동일) + `manifest.webmanifest` + `icons/` + `<div class="a2hs-slot" data-a2hs data-a2hs-lang="ko"></div>`.

## 파일

- `index.html`, `favicon.svg`, `icons/`(192·512·apple-touch), `manifest.webmanifest`, `a2hs.js`, `robots.txt`, `sitemap.xml`, `.nojekyll`
- `tests/verify_app.py` — 로컬 Playwright + 파이썬 레퍼런스 검증(`python3 tests/verify_app.py`)
