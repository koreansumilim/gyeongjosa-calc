#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
경조사비 나침반 — 축의금·조의금 적정액 계산기 (gyeongjosa-calc) 로컬 검증

실행 (프로젝트 루트 기준):
    python3 tests/verify_app.py

검증 항목
  1) 정적 검사 — 메타(canonical·og:url·google-site-verification·robots) · GoatCounter 1회 ·
     placeholder(광고 자리·TODO) 0건 · 외부 리소스 0건 · 면책/출처/대가성 문구 ·
     AI 부수익 진단기 배너 · a2hs 자산 · robots.txt · sitemap.xml
  2) 계산 정확성 — 파이썬 독립 레퍼런스 구현으로 적정액·범위·식대 기준선 대조
  3) Playwright — 경조사/관계/참석/인원/식대/과거 축의금 · 기록장 · localStorage · 복사 ·
     반응형(1280·390·320) 가로 넘침 0 · 콘솔/페이지 오류 0 · 실패 요청 0 · 외부 요청 GoatCounter 외 0 ·
     스크린샷 tests/preview_desktop.png · tests/preview_mobile.png
"""
import functools
import io
import json
import os
import re
import socket
import threading
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REPORT_PATH = os.path.join(HERE, "report.json")
URL = "https://koreansumilim.github.io/gyeongjosa-calc/"
VERIFY_CODE = "mgAqCzNkf-Hafx-MFRhesnmiX5JUXHTx2pTtI01GIb0"
GC_SRC = "//gc.zgo.at/count.js"
GC_DATA = "https://koreansumilim.goatcounter.com/count"
STORAGE_KEY = "kj_gift_compass_v1"
DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
COUPANG_URL = "https://link.coupang.com/a/jRMyL4dpC0?subid=webtool"
FINDER = "https://koreansumilim.github.io/ai-income-finder/"

BUNDLED_LIBS = "/workspace/.local/chromium-deps/root/usr/lib/x86_64-linux-gnu"
if os.path.isdir(BUNDLED_LIBS):
    cur = os.environ.get("LD_LIBRARY_PATH", "")
    if BUNDLED_LIBS not in cur:
        os.environ["LD_LIBRARY_PATH"] = BUNDLED_LIBS + (":" + cur if cur else "")

from playwright.sync_api import sync_playwright  # noqa: E402

results = []
metrics = {}


def check(cid, name, cond, detail=""):
    ok = bool(cond)
    results.append({"id": cid, "name": name, "ok": ok, "detail": str(detail)[:500]})
    print(f"[{'PASS' if ok else 'FAIL'}] {cid} — {name}" + (f" :: {detail}" if detail else ""))
    return ok


# ============================================================================
# 파이썬 독립 레퍼런스 구현 — 초안 JS 엔진과 같은 정의를 독립적으로 다시 쓴 것
# ============================================================================
RELS = ["family", "best", "friend", "work", "acq", "biz"]
EVENTS = {
    "wedding": {"meal": True,
                "base": {"family": 20, "best": 10, "friend": 10, "work": 10, "acq": 5, "biz": 10},
                "absent": {"family": 20, "best": 10, "friend": 5, "work": 5, "acq": 5, "biz": 10}},
    "funeral": {"meal": False,
                "base": {"family": 20, "best": 10, "friend": 10, "work": 10, "acq": 5, "biz": 10},
                "absent": {"family": 20, "best": 10, "friend": 10, "work": 10, "acq": 5, "biz": 10}},
    "dol": {"meal": True,
            "base": {"family": 10, "best": 10, "friend": 5, "work": 5, "acq": 5, "biz": 10},
            "absent": {"family": 10, "best": 10, "friend": 5, "work": 5, "acq": 5, "biz": 5}},
}
TIERS = [3, 5, 7, 10, 15, 20, 30, 50, 100]


def ref_compute(ev="wedding", rel="friend", att="yes", persons="1", food=60000, past=0):
    e = EVENTS[ev]
    attending = att == "yes"
    n = 2 if (e["meal"] and attending and persons == "2") else 1
    floor = food * n if (e["meal"] and attending) else 0
    rec = e["base"][rel] if attending else e["absent"][rel]
    if ev == "wedding" and rel != "family" and past > 0 and past > rec:
        rec = past
    if e["meal"] and attending and floor > rec * 10000:
        tiers = TIERS if ev == "wedding" else [5, 10, 15, 20, 30, 50, 100]
        t = next((x for x in tiers if x * 10000 >= floor), None)
        if t:
            rec = t
    idx = TIERS.index(rec) if rec in TIERS else -1
    down = None
    up = None
    start = len(TIERS) - 1 if idx == -1 else idx - 1
    for i in range(start, -1, -1):
        if TIERS[i] * 10000 >= floor and TIERS[i] < rec:
            down = TIERS[i]
            break
    for j in range(0 if idx == -1 else idx + 1, len(TIERS)):
        if TIERS[j] > rec:
            up = TIERS[j]
            break
    return {"rec": rec, "floor": floor, "persons": n, "down": down, "up": up,
            "low": down or rec, "high": up or rec}


# ============================================================================
# 로컬 HTTP 서버
# ============================================================================
class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def start_server():
    port = free_port()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), functools.partial(QuietHandler, directory=ROOT))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{port}"


class Tracker:
    def __init__(self, base):
        self.base = base
        self.console_errors = []
        self.page_errors = []
        self.failed_requests = []
        self.external_requests = []
        self.gc_requests = []
        self.requests = []

    def attach(self, page, label=""):
        page.on("console", lambda m: self.console_errors.append(f"{label}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: self.page_errors.append(f"{label}: {e}"))
        page.on("requestfailed", lambda r: None if ("goatcounter" in r.url or "gc.zgo.at" in r.url)
                else self.failed_requests.append(f"{label}: {r.url}"))

        def on_req(r):
            url = r.url
            self.requests.append(url)
            if "goatcounter" in url or "gc.zgo.at" in url:
                self.gc_requests.append(f"{label}: {url}")
                return
            if not (url.startswith(self.base) or url.startswith("data:") or url.startswith("blob:")):
                self.external_requests.append(f"{label}: {url}")
        page.on("request", on_req)


def txt(pg, sel):
    return pg.inner_text(sel).replace("\n", "").replace(" ", "").strip()


def pick(pg, sel):
    pg.click(sel)
    pg.wait_for_timeout(40)


def run():
    httpd, base = start_server()
    tracker = Tracker(base)
    try:
        # ================= 정적 검사 =================
        with io.open(os.path.join(ROOT, "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        with urllib.request.urlopen(base + "/index.html", timeout=10) as r:
            check("http_index", "로컬 index.html HTTP 200", r.status == 200 and len(html) > 25000, len(html))

        check("title", "title: 축의금·조의금 얼마? 경조사비 나침반 — 2026 조사 기준 적정액 계산기",
              "<title>축의금·조의금 얼마? 경조사비 나침반 — 2026 조사 기준 적정액 계산기</title>" in html)
        check("meta_desc_kw", "description·keywords에 핵심 키워드(축의금 계산기·조의금 계산기·축의금 적정 금액·경조사비 나침반)",
              all(k in html for k in ["축의금 계산기", "조의금 계산기", "축의금 적정 금액", "경조사비 나침반", "돌잔치 축의금"]))
        check("canonical", "canonical = 배포 URL (1개)", html.count('rel="canonical"') == 1
              and f'<link rel="canonical" href="{URL}">' in html)
        check("og_url", "og:url = 배포 URL", f'<meta property="og:url" content="{URL}">' in html)
        check("og_title_desc", "og:title·og:description·og:site_name·twitter 카드 존재",
              'property="og:title"' in html and 'property="og:description"' in html
              and 'property="og:site_name" content="경조사비 나침반"' in html and 'name="twitter:card"' in html)
        check("google_verify", "google-site-verification 메타 = GSC 실제 값",
              html.count('name="google-site-verification"') == 1 and f'content="{VERIFY_CODE}"' in html)
        check("robots_meta", "robots index,follow · lang=ko", '<meta name="robots" content="index, follow">' in html
              and '<html lang="ko">' in html)
        check("goatcounter_once", "GoatCounter 표준 태그 1회 (koreansumilim) · </body> 직전",
              html.count("data-goatcounter=") == 1
              and f'<script data-goatcounter="{GC_DATA}" async src="{GC_SRC}"></script>\n</body>' in html)
        check("no_placeholders", "placeholder 문구 0건 (광고 자리·TODO·상품 카드 자리·XXXXXX)",
              all(x not in html for x in ["광고 자리", "TODO", "상품 카드 자리", "XXXXXX", "seoullocallab.goatcounter", "Team 4"]))
        html_no_gc = html.replace(f'<script data-goatcounter="{GC_DATA}" async src="{GC_SRC}"></script>', '')
        html_no_gc = html_no_gc.replace(f'<link rel="canonical" href="{URL}">', '')
        check("no_external_resources", "외부 CSS/JS/폰트/이미지 요청 0 (GoatCounter 예외)",
              not re.search(r'<(?:link|script|img)[^>]+(?:href|src)="(?:https?:)?//', html_no_gc)
              and "fonts.googleapis" not in html and "cdn." not in html)
        anchors = re.findall(r'<a [^>]*href="(http[^"]*)"[^>]*>', html)
        check("only_finder_anchor", "본문 외부 링크는 AI 부수익 진단기 배너 1개 + 쿠팡 슬롯 1개", sorted(anchors) == sorted([FINDER, COUPANG_URL]), anchors)
        check("finder_banner", "AI 부수익 진단기 배너: #ai-kit-banner · target=_blank rel=noopener · 문구",
              'id="ai-kit-banner"' in html and f'href="{FINDER}" target="_blank" rel="noopener"' in html
              and "AI 부수익" in html and "1분 무료 진단 해보기" in html)
        check("adsense_removed", "AdSense placeholder 슬롯·data-ad-slot 0건", "data-ad-slot" not in html and "AdSense" not in html)
        check("coupang_slot_active", "쿠팡 파트너스 슬롯 활성: ?subid=webtool 링크 · rel(noopener sponsored) · GoatCounter 클릭 ID",
              'data-aff-slot="coupang-1" aria-label="쿠팡 파트너스 추천 상품">' in html
              and f'href="{COUPANG_URL}"' in html
              and 'target="_blank" rel="noopener sponsored" data-goatcounter-click="coupang:gyeongjosa-calc-bottom"' in html)
        check("disclosure_kept", "쿠팡 파트너스 공식 대가성 문구 유지", DISCLOSURE in html and html.count(DISCLOSURE) == 1)
        check("disclaimer", "면책 문구 유지 — 참고용 안내이며 공식 기준이 아님",
              "참고용 안내이며 공식 기준이 아닙니다." in html and "공식 정답은 없지만" in html)
        check("sources", "조사 출처 유지: NH농협은행·가연·조선일보·틸리언 프로·인크루트·한국소비자원·신한은행",
              all(k in html for k in ["NH농협은행", "가연", "틸리언 프로", "인크루트", "한국소비자원", "신한은행",
                                      "11.7만원", "13만원", "29만원", "9.53만원"]))
        check("verified_date", "기준 확인일 2026-12-27 표기", "기준 확인일 2026-12-27" in html)
        check("storage_key", "localStorage 키 kj_gift_compass_v1 유지", f"var KEY = '{STORAGE_KEY}';" in html)
        check("events_const", "기본값 상수 유지(wedding/funeral/dol · 6개 관계)",
              all(k in html for k in ["wedding:{", "funeral:{", "dol:{", "family:", "best:", "friend:", "work:", "acq:", "biz:"]))
        check("a2hs_markup", "a2hs 슬롯 · a2hs.js 로드 · manifest/apple-touch-link",
              'class="a2hs-slot" data-a2hs data-a2hs-lang="ko"' in html and '<script src="a2hs.js"></script>' in html
              and '<link rel="manifest" href="manifest.webmanifest">' in html
              and '<link rel="apple-touch-icon" href="icons/apple-touch-icon.png">' in html)
        check("a2hs_shared_bytes", "a2hs.js = projects/shared/a2hs.js 와 바이트 동일",
              open(os.path.join(ROOT, "a2hs.js"), "rb").read() == open("/workspace/projects/shared/a2hs.js", "rb").read())
        check("assets_exist", "favicon.svg · icons 3종 · manifest.webmanifest 존재",
              all(os.path.isfile(os.path.join(ROOT, p)) for p in
                  ["favicon.svg", "icons/icon-192.png", "icons/icon-512.png", "icons/apple-touch-icon.png", "manifest.webmanifest"]))
        with urllib.request.urlopen(base + "/manifest.webmanifest", timeout=10) as r:
            mf = json.loads(r.read().decode())
        check("manifest", "manifest: name·short_name 경조사비 · display standalone · icons 2종",
              "경조사비 나침반" in mf["name"] and mf["display"] == "standalone" and len(mf["icons"]) == 2 and mf["lang"] == "ko")

        with urllib.request.urlopen(base + "/robots.txt", timeout=10) as r:
            robots = r.read().decode()
        check("robots_txt", "robots.txt: Allow / + Sitemap URL",
              "User-agent: *" in robots and "Allow: /" in robots and f"Sitemap: {URL}sitemap.xml" in robots)
        sitemap = urllib.request.urlopen(base + "/sitemap.xml", timeout=10).read().decode()
        root = ET.fromstring(sitemap)
        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [u.find("sm:loc", ns).text for u in root.findall("sm:url", ns)]
        check("sitemap_xml", "sitemap.xml: URL 1개 = 배포 URL · lastmod 2026-12-27",
              locs == [URL] and "<lastmod>2026-12-27</lastmod>" in sitemap)
        check("nojekyll", ".nojekyll 존재", os.path.isfile(os.path.join(ROOT, ".nojekyll")))

        # 레퍼런스 자체 sanity (1팀 초안 회귀값)
        check("ref_default", "레퍼런스: 결혼식·친구·참석·1인·식대 6만 → 10만원", ref_compute()["rec"] == 10)
        check("ref_family", "레퍼런스: 가족·친척 → 20만원 · 불참 친구 → 5만원",
              ref_compute(rel="family")["rec"] == 20 and ref_compute(att="no")["rec"] == 5)
        check("ref_two", "레퍼런스: 2인·식대 6만(12만 기준선) → 15만원",
              ref_compute(persons="2")["rec"] == 15 and ref_compute(persons="2")["floor"] == 120000)
        check("ref_past", "레퍼런스: 과거 받은 30만원 → 30만원으로 상향",
              ref_compute(persons="2", past=30)["rec"] == 30)
        check("ref_work", "레퍼런스: 직장 동료·결혼식·참석 → 10만원 · 장례식 → 10만원",
              ref_compute(rel="work")["rec"] == 10 and ref_compute(ev="funeral", rel="work")["rec"] == 10)
        check("ref_dol", "레퍼런스: 돌잔치·친구·참석·식대 6만 → 10만원(식대 기준선)",
              ref_compute(ev="dol", rel="friend")["rec"] == 10)
        check("ref_range", "레퍼런스: 기본값 범위 low 7 · high 15",
              ref_compute()["low"] == 7 and ref_compute()["high"] == 15)

        with sync_playwright() as p:
            browser = p.chromium.launch()

            # ===================== Mobile 390 =====================
            ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                                      timezone_id="Asia/Seoul",
                                      permissions=["clipboard-read", "clipboard-write"])
            pg = ctx.new_page()
            tracker.attach(pg, "mobile")
            pg.goto(base + "/index.html", wait_until="networkidle")
            pg.wait_for_timeout(100)

            # 기본값: 결혼식·친구·참석·1인·식대 6만 → 10만원
            check("run_default", "기본값(결혼식·친구·참석·1인·식대 6만) → 10만원", txt(pg, "#rec-num") == "10", txt(pg, "#rec-num"))
            check("run_default_range", "기본값 범위: 7만원 ~ 15만원", txt(pg, "#rec-range") == "범위7만원~15만원", txt(pg, "#rec-range"))
            check("run_default_scenario", "시나리오 문구: 결혼식 · 친구·선후배 · 직접 참석",
                  "결혼식" in pg.inner_text("#result-scenario") and "친구·선후배" in pg.inner_text("#result-scenario"),
                  pg.inner_text("#result-scenario"))
            check("run_why", "근거에 11.7만원·13만원·29만원 포함",
                  all(x in pg.inner_text("#why") for x in ["11.7만원", "13만원", "29만원"]), pg.inner_text("#why")[:200])

            pick(pg, '#rel-chips .chip[data-rel="family"]')
            check("run_family", "가족·친척 → 20만원", txt(pg, "#rec-num") == "20", txt(pg, "#rec-num"))
            pick(pg, '#rel-chips .chip[data-rel="friend"]')
            pick(pg, '#att-seg button[data-att="no"]')
            check("run_absent", "친구·불참 → 5만원", txt(pg, "#rec-num") == "5", txt(pg, "#rec-num"))
            check("run_absent_rows", "불참 시 동행/식대 줄 숨김",
                  not pg.locator("#row-food").is_visible() and not pg.locator("#row-persons").is_visible())
            pick(pg, '#att-seg button[data-att="yes"]')
            pick(pg, '#person-seg button[data-persons="2"]')
            check("run_two", "2인·식대 6만(12만 기준선) → 15만원", txt(pg, "#rec-num") == "15", txt(pg, "#rec-num"))
            pg.fill("#past", "30"); pg.wait_for_timeout(60)
            check("run_past", "과거 받은 30만원 → 30만원으로 상향", txt(pg, "#rec-num") == "30", txt(pg, "#rec-num"))
            pick(pg, '#rel-chips .chip[data-rel="work"]')
            pg.fill("#past", ""); pg.wait_for_timeout(40)
            pick(pg, '#person-seg button[data-persons="1"]')
            check("run_work", "직장 동료·결혼식·참석 → 10만원", txt(pg, "#rec-num") == "10", txt(pg, "#rec-num"))
            pick(pg, '#ev-chips .chip[data-ev="funeral"]')
            check("run_funeral", "장례식·직장 동료 → 10만원", txt(pg, "#rec-num") == "10", txt(pg, "#rec-num"))
            check("run_funeral_rows", "장례식: 식대/동행 줄 숨김",
                  not pg.locator("#row-food").is_visible() and not pg.locator("#row-persons").is_visible())
            pick(pg, '#ev-chips .chip[data-ev="dol"]')
            pick(pg, '#rel-chips .chip[data-rel="friend"]')
            check("run_dol", "돌잔치·친구·참석·식대 6만 → 10만원(식대 기준선)", txt(pg, "#rec-num") == "10", txt(pg, "#rec-num"))
            pick(pg, '#ev-chips .chip[data-ev="wedding"]')
            pick(pg, '#rel-chips .chip[data-rel="friend"]')

            # 식대 직접 입력
            pg.select_option("#food-select", "custom"); pg.wait_for_timeout(60)
            pg.fill("#food-custom", "100000"); pg.wait_for_timeout(60)
            check("run_food_custom", "식대 직접 입력 10만원(1인·친구) → 10만 → 기준선 초과 아님 → 레퍼런스 일치",
                  txt(pg, "#rec-num") == str(ref_compute(food=100000)["rec"]), txt(pg, "#rec-num"))
            pg.select_option("#food-select", "60000"); pg.wait_for_timeout(60)

            # 내 기록장
            pg.click("#btn-save-record"); pg.wait_for_timeout(150)
            check("run_record_save", "내역 기록 1건 추가 · 올해 10만원",
                  pg.inner_text("#rec-count").strip() == "1건" and "10만원" in pg.inner_text("#rec-total"),
                  pg.inner_text("#rec-total"))
            pg.click("#btn-copy"); pg.wait_for_timeout(150)
            clip = pg.evaluate("navigator.clipboard.readText()")
            check("run_copy", "결과 복사: 클립보드에 '적정 금액: 10만원' · #경조사비나침반",
                  "적정 금액: 10만원" in clip and "#경조사비나침반" in clip, clip[:140])
            check("run_toast", "복사 후 토스트 표시", pg.locator("#toast.show").count() == 1)

            # localStorage 저장/복원
            saved = pg.evaluate(f"JSON.parse(localStorage.getItem('{STORAGE_KEY}'))")
            check("run_storage_saved", "localStorage 저장: ev wedding · rel friend · att yes · records 1건",
                  saved and saved.get("ev") == "wedding" and saved.get("rel") == "friend"
                  and saved.get("att") == "yes" and len(saved.get("records", [])) == 1, saved and list(saved.keys()))
            pg.reload(wait_until="networkidle"); pg.wait_for_timeout(100)
            check("run_storage_restore", "새로고침 후 복원: 기록 1건 · 결과 10만원",
                  pg.inner_text("#rec-count").strip() == "1건" and txt(pg, "#rec-num") == "10", txt(pg, "#rec-num"))

            # 레이아웃·슬롯·배너
            sw = pg.evaluate("document.documentElement.scrollWidth"); iw = pg.evaluate("window.innerWidth")
            check("run_mobile_hscroll", "모바일 390 가로 스크롤 0", sw <= iw, f"{sw}/{iw}")
            check("run_coupang_slot_ui", "쿠팡 슬롯 화면 노출 · ?subid=webtool 링크 · 대가성 문구",
                  pg.locator('[data-aff-slot="coupang-1"]').is_visible()
                  and pg.locator('[data-aff-slot="coupang-1"] a.aff-card').get_attribute("href") == COUPANG_URL
                  and pg.locator('[data-aff-slot="coupang-1"] a.aff-card').get_attribute("data-goatcounter-click") == "coupang:gyeongjosa-calc-bottom"
                  and DISCLOSURE in pg.inner_text('[data-aff-slot="coupang-1"]'))
            check("run_no_ad_visible", "화면에 '광고 자리'·TODO 텍스트 없음",
                  "광고 자리" not in pg.inner_text("body") and "TODO" not in pg.inner_text("body"))
            check("run_ai_banner_visible", "AI 부수익 진단기 배너 노출 · href/rel/target",
                  pg.locator("#ai-kit-banner").is_visible()
                  and pg.locator("#ai-kit-cta").get_attribute("href") == FINDER
                  and pg.locator("#ai-kit-cta").get_attribute("target") == "_blank"
                  and pg.locator("#ai-kit-cta").get_attribute("rel") == "noopener")
            check("run_a2hs_button", "a2hs '홈 화면에 추가' 버튼 노출 1개",
                  pg.locator(".a2hs-slot .a2hs-btn").count() == 1 and pg.locator(".a2hs-slot .a2hs-btn").is_visible()
                  and "홈 화면에 추가" in pg.locator(".a2hs-slot .a2hs-btn").inner_text())
            check("run_footer", "푸터 고지문·기준 확인일 2026-12-27 노출",
                  "참고용 안내이며 공식 기준이 아닙니다" in pg.inner_text("footer")
                  and "2026-12-27" in pg.inner_text("footer"))
            check("run_faq", "FAQ details 5문항 · 첫 항목 열림",
                  pg.locator("details").count() == 5 and pg.locator("details").first.get_attribute("open") is not None,
                  pg.locator("details").count())
            check("run_gc_script_dom", "GoatCounter 스크립트 DOM 1개 · window.goatcounter 초기화",
                  pg.locator(f'script[data-goatcounter="{GC_DATA}"]').count() == 1
                  and pg.evaluate("typeof window.goatcounter === 'object' && typeof window.goatcounter.count === 'function'"))
            pg.screenshot(path=os.path.join(HERE, "preview_mobile.png"), full_page=True)

            # 320px 최소 폭
            pg.set_viewport_size({"width": 320, "height": 700}); pg.wait_for_timeout(120)
            sw320 = pg.evaluate("document.documentElement.scrollWidth"); iw320 = pg.evaluate("window.innerWidth")
            check("run_mobile320_hscroll", "모바일 320 가로 스크롤 0", sw320 <= iw320, f"{sw320}/{iw320}")
            pg.set_viewport_size({"width": 390, "height": 844})
            ctx.close()

            # ===================== Desktop 1280 =====================
            ctx2 = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR", timezone_id="Asia/Seoul")
            pg2 = ctx2.new_page()
            tracker.attach(pg2, "desktop")
            pg2.goto(base + "/index.html", wait_until="networkidle")
            pg2.wait_for_timeout(100)
            sw = pg2.evaluate("document.documentElement.scrollWidth"); iw = pg2.evaluate("window.innerWidth")
            check("run_desktop_hscroll", "데스크톱 1280 가로 스크롤 0", sw <= iw, f"{sw}/{iw}")
            wrap_w = pg2.evaluate("Math.round(document.querySelector('main.wrap').getBoundingClientRect().width)")
            check("run_desktop_wrap", "데스크톱 본문 폭 720px 이내 중앙 정렬", wrap_w <= 720, wrap_w)
            check("run_desktop_default", "데스크톱 기본값 10만원", txt(pg2, "#rec-num") == "10", txt(pg2, "#rec-num"))
            pg2.screenshot(path=os.path.join(HERE, "preview_desktop.png"), full_page=True)
            ctx2.close()

            # ===================== 네트워크 위생 =====================
            check("net_console", "콘솔 에러 0", len(tracker.console_errors) == 0, tracker.console_errors[:3])
            check("net_pageerror", "페이지 예외 0", len(tracker.page_errors) == 0, tracker.page_errors[:3])
            check("net_failed", "실패 요청 0 (GoatCounter 제외)", len(tracker.failed_requests) == 0, tracker.failed_requests[:3])
            check("net_external", "외부 요청 GoatCounter 외 0건", len(tracker.external_requests) == 0, tracker.external_requests[:5])
            gc_hosts = {r.split(": ", 1)[1].split("?")[0] for r in tracker.gc_requests}
            check("net_goatcounter", "GoatCounter 요청 실제 발생(count.js 또는 count beacon)",
                  any("gc.zgo.at/count.js" in u for u in gc_hosts) or any("goatcounter.com/count" in u for u in gc_hosts),
                  sorted(gc_hosts))
            metrics["requests_total"] = len(tracker.requests)
            metrics["goatcounter_requests"] = len(tracker.gc_requests)

            browser.close()
    finally:
        try:
            httpd.shutdown(); httpd.server_close()
        except Exception:
            pass

    passed = sum(1 for r in results if r["ok"])
    failed = [r for r in results if not r["ok"]]
    report = {"total": len(results), "passed": passed, "failed": len(failed), "results": results,
              "metrics": metrics,
              "generated_at": datetime.now(timezone(timedelta(hours=9))).isoformat()}
    with io.open(REPORT_PATH, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(f"\n== {passed}/{len(results)} passed ==")
    for f in failed:
        print("FAILED:", f["id"], f["name"], "::", f["detail"])
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(run())
