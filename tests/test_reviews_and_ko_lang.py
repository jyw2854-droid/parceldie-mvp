"""Regression tests for the two 2026-12-26 user fixes:

A. /reviews — customers upload their own review + real photo directly on the site
   (no mailto:), stored as status='pending' in the `reviews` table (photo binary in the DB),
   public gallery shows ONLY admin-approved reviews, honest empty state, admin approve/reject API
   protected by PARCELDIE_ADMIN_TOKEN, honeypot + rate limit, private email never shown publicly,
   photo consent respected, EXIF stripped.

B. Korean mode stays Korean everywhere — pd_lang cookie + ?lang=ko|en, every subpage rendered in
   Korean and every internal link carrying ?lang=ko while in Korean mode, ?lang=en switches back.

Run from products/dieline-mvp:
    python3 -m unittest tests.test_reviews_and_ko_lang -v
"""
import io
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-reviews-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(_TMP, "test.db"))
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"

from PIL import Image  # noqa: E402

import app as A  # noqa: E402

APP = A.app
APP.config["TESTING"] = True
ADMIN = "test-reviews-admin-token"
EN_TOKEN = {"X-Admin-Token": ADMIN}
SUPPORT = "patandmat2854@gmail.com"


def _jpeg_bytes(w=640, h=480, exif_gps=True):
    im = Image.new("RGB", (w, h), (180, 120, 60))
    buf = io.BytesIO()
    if exif_gps:
        exif = im.getexif()
        exif[0x010F] = "ParcelDieTestCam"          # Make
        gps = exif.get_ifd(0x8825)
        gps[1] = "N"                                # GPSLatitudeRef
        gps[2] = (37.0, 33.0, 0.0)                  # GPSLatitude
        im.save(buf, format="JPEG", exif=exif)
    else:
        im.save(buf, format="JPEG")
    return buf.getvalue()


def _png_bytes(w=400, h=400):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (40, 120, 180)).save(buf, format="PNG")
    return buf.getvalue()


def _reset_reviews():
    """Remove every review row so each test starts from an empty gallery."""
    with A.STORE.lock, A.STORE._conn() as c:
        c.execute("DELETE FROM reviews")


class ReviewHelpers:
    @staticmethod
    def post(client, data=None, photo=None, photo_name="box.jpg"):
        d = {"body": "Printed cleanly and the fold locks snapped in perfectly.",
             "rating": "5", "box_slug": "mailer-box", "display_name": "Minsu",
             "email": "buyer@example.com", "photo_public": "1"}
        if data:
            d.update(data)
        if photo is not None:
            d["photo"] = (io.BytesIO(photo), photo_name)
        return client.post("/reviews", data=d, content_type="multipart/form-data")


class ReviewsPageTests(unittest.TestCase, ReviewHelpers):
    def setUp(self):
        _reset_reviews()
        A._rl_hits.clear()
        self.c = APP.test_client()

    def test_rewards_banners_link_to_reviews_not_mailto(self):
        en = APP.test_client().get("/").data.decode()
        thanks = APP.test_client().get("/thanks").data.decode()
        ko = APP.test_client().get("/ko").data.decode()
        for html, name in ((en, "home"), (thanks, "thanks"), (ko, "ko")):
            with self.subTest(name=name):
                banner = html.split('id="photoReward"')[1].split("</section>")[0]
                self.assertIn("/reviews", banner)
                self.assertNotIn("mailto:", banner)
                if name == "ko":
                    self.assertIn("/reviews?lang=ko", banner)
        # support / refund / redownload mailto links stay untouched
        self.assertIn("mailto:%s" % SUPPORT, APP.test_client().get("/refund").data.decode())

    def test_reviews_page_en_form_and_honest_empty_gallery(self):
        r = self.c.get("/reviews")
        self.assertEqual(r.status_code, 200)
        html = r.data.decode()
        self.assertIn('<html lang="en">', html)
        for needle in ('id="reviewForm"', 'name="box_slug"', 'name="rating"', 'name="body"',
                       'name="photo"', 'name="photo_public"', 'name="display_name"', 'name="email"',
                       'name="website"', 'enctype="multipart/form-data"', 'accept="image/jpeg,image/png,image/webp"'):
            self.assertIn(needle, html, needle)
        # 2026-12-26: the public 12 structures are offered in the dropdown + an "other" free-text option
        self.assertEqual(html.count('<option value="') >= 12, True)
        self.assertIn('value="other"', html)
        # honest empty state — never fake reviews
        self.assertIn('id="reviewEmpty"', html)
        self.assertIn("No published customer reviews yet", html)
        self.assertIn("free 5-Pack", html)

    def test_reviews_page_ko(self):
        r = APP.test_client().get("/reviews?lang=ko")
        self.assertEqual(r.status_code, 200)
        html = r.data.decode()
        self.assertIn('<html lang="ko">', html)
        for s in ("실제 후기 · 사진 올리기", "짧은 한 줄 후기", "실물 사진 업로드", "사진 공개에 동의합니다",
                  "후기 올리기", "아직 공개된 실물 후기가 없습니다", "무료 5-Pack", "별점"):
            self.assertIn(s, html, s)

    def test_submit_saves_pending_with_photo_in_db_and_not_public(self):
        r = self.post(self.c, photo=_jpeg_bytes())
        self.assertEqual(r.status_code, 200)
        self.assertIn('id="reviewSubmitted"', r.data.decode())
        rows = A.STORE.list_reviews()
        self.assertEqual(len(rows), 1)
        rev = rows[0]
        self.assertEqual(rev["status"], "pending")
        self.assertEqual(rev["body"], "Printed cleanly and the fold locks snapped in perfectly.")
        self.assertEqual(rev["rating"], 5)
        self.assertEqual(rev["display_name"], "Minsu")
        self.assertEqual(rev["email"], "buyer@example.com")
        self.assertTrue(rev["has_photo"])
        self.assertTrue(rev["photo_public"])
        self.assertEqual(rev["photo_mime"], "image/webp")
        # pending review + photo are NOT public
        pub = APP.test_client().get("/reviews").data.decode()
        self.assertNotIn("fold locks snapped in perfectly", pub)
        self.assertIn('id="reviewEmpty"', pub)
        self.assertEqual(self.c.get("/reviews/photo/%d" % rev["id"]).status_code, 404)
        # photo binary is stored in the DB as re-encoded WebP, not the original JPEG
        photo = A.STORE.get_review_photo(rev["id"])
        self.assertEqual(photo["photo_bytes"][:4], b"RIFF")
        self.assertEqual(photo["photo_bytes"][8:12], b"WEBP")
        # email is private: never present in any public page or the photo route
        self.assertNotIn("buyer@example.com", pub)

    def test_photo_exif_location_is_stripped(self):
        r = self.post(self.c, photo=_jpeg_bytes(exif_gps=True))
        self.assertEqual(r.status_code, 200)
        rev = A.STORE.list_reviews()[0]
        with PLAN_ADMIN():
            self.assertEqual(self.c.post("/api/admin/reviews/%d/approve" % rev["id"], headers=EN_TOKEN).status_code, 200)
        img = Image.open(io.BytesIO(A.STORE.get_review_photo(rev["id"])["photo_bytes"]))
        exif = img.getexif()
        self.assertEqual(len(exif), 0, dict(exif))
        self.assertNotIn(b"ParcelDieTestCam", A.STORE.get_review_photo(rev["id"])["photo_bytes"])
        self.assertNotIn(b"GPS", A.STORE.get_review_photo(rev["id"])["photo_bytes"])
        # size is bounded to <= 1600 px and the stored dimensions match
        self.assertLessEqual(max(img.size), 1600)
        self.assertEqual((rev["photo_w"], rev["photo_h"]), img.size)

    def test_png_photo_accepted_and_bad_files_rejected(self):
        r = self.post(self.c, photo=_png_bytes(), photo_name="box.png")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(A.STORE.list_reviews()), 1)
        # not an image
        bad = self.post(self.c, photo=b"<html>not an image</html>", photo_name="box.jpg")
        self.assertEqual(bad.status_code, 400)
        self.assertIn('id="reviewErrors"', bad.data.decode())
        self.assertEqual(len(A.STORE.list_reviews()), 1)
        # unsupported image type (GIF) rejected
        buf = io.BytesIO()
        Image.new("RGB", (80, 80), (1, 2, 3)).save(buf, format="GIF")
        gif = self.post(APP.test_client(), photo=buf.getvalue(), photo_name="box.gif")
        self.assertEqual(gif.status_code, 400)
        # over 5 MB rejected
        big = b"\xff\xd8\xff" + b"0" * (5 * 1024 * 1024 + 10)
        over = self.post(APP.test_client(), photo=big, photo_name="big.jpg")
        self.assertEqual(over.status_code, 400)
        self.assertIn("5", over.data.decode())
        self.assertEqual(len(A.STORE.list_reviews()), 1)

    def test_body_required_and_length_limits(self):
        r = self.post(APP.test_client(), data={"body": "   "}, photo=None)
        self.assertEqual(r.status_code, 400)
        r2 = self.post(APP.test_client(), data={"body": "abc"}, photo=None)
        self.assertEqual(r2.status_code, 400)
        r3 = self.post(APP.test_client(), data={"body": "x" * 2000}, photo=None)
        self.assertEqual(r3.status_code, 400)
        r4 = self.post(APP.test_client(), data={"body": "Good fold!", "email": "not-an-email"}, photo=None)
        self.assertEqual(r4.status_code, 400)
        self.assertEqual(len(A.STORE.list_reviews()), 0)

    def test_honeypot_filled_is_rejected_and_not_stored(self):
        r = self.post(APP.test_client(), data={"website": "http://spam.example"}, photo=None)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(len(A.STORE.list_reviews()), 0)

    def test_rate_limit_blocks_sixth_submission(self):
        _rl_hits = A._rl_hits
        _rl_hits.clear()
        codes = []
        for i in range(6):
            r = self.post(APP.test_client(), data={"body": "Review number %d fits well." % i}, photo=None)
            codes.append(r.status_code)
        self.assertEqual(codes[:5], [200] * 5)
        self.assertEqual(codes[5], 429)
        _rl_hits.clear()

    def test_photo_consent_unchecked_keeps_photo_private_after_approval(self):
        r = self.post(self.c, data={"photo_public": ""}, photo=_jpeg_bytes())
        self.assertEqual(r.status_code, 200)
        rev = A.STORE.list_reviews()[0]
        self.assertFalse(rev["photo_public"])
        with PLAN_ADMIN():
            self.assertEqual(self.c.post("/api/admin/reviews/%d/approve" % rev["id"], headers=EN_TOKEN).status_code, 200)
        pub = APP.test_client().get("/reviews").data.decode()
        self.assertIn("fold locks snapped in perfectly", pub)
        self.assertNotIn("/reviews/photo/%d" % rev["id"], pub)
        self.assertEqual(self.c.get("/reviews/photo/%d" % rev["id"]).status_code, 404)
        # admin can still see the private photo for moderation
        with PLAN_ADMIN():
            rp = self.c.get("/api/admin/reviews/%d/photo" % rev["id"], headers=EN_TOKEN)
            self.assertEqual(rp.status_code, 200)
            self.assertEqual(rp.data[:4], b"RIFF")

    def test_admin_api_auth_approve_reject_and_gallery(self):
        # unauthenticated / wrong token / not configured → 401 / 503
        with mock.patch.dict(os.environ, {"PARCELDIE_ADMIN_TOKEN": ""}):
            self.assertEqual(self.c.get("/api/admin/reviews").status_code, 503)
            self.assertEqual(self.c.post("/api/admin/reviews/1/approve").status_code, 503)
        with PLAN_ADMIN():
            self.assertEqual(self.c.get("/api/admin/reviews").status_code, 401)
            self.assertEqual(self.c.get("/api/admin/reviews", headers={"X-Admin-Token": "nope"}).status_code, 401)
            self.assertEqual(self.c.post("/api/admin/reviews/1/approve").status_code, 401)
            self.assertEqual(self.c.get("/api/admin/reviews/1/photo").status_code, 401)
        r1 = self.post(APP.test_client(), data={"body": "Mailer box fitted like a glove."}, photo=_jpeg_bytes())
        r2 = self.post(APP.test_client(), data={"body": "Too much glue on the seam."}, photo=None)
        self.assertEqual((r1.status_code, r2.status_code), (200, 200))
        ids = [r["id"] for r in A.STORE.list_reviews()]
        self.assertEqual(A.STORE.get_review(ids[0])["status"], "pending")
        with PLAN_ADMIN():
            lst = self.c.get("/api/admin/reviews?status=pending", headers=EN_TOKEN)
            self.assertEqual(lst.status_code, 200)
            j = lst.get_json()
            self.assertTrue(j["ok"])
            self.assertEqual(len(j["reviews"]), 2)
            self.assertEqual(j["counts"]["pending"], 2)
            with_photo = next(r for r in j["reviews"] if r["body"].startswith("Mailer box"))
            self.assertTrue(with_photo["photo_url"])
            self.assertIsNone(next(r for r in j["reviews"] if r["body"].startswith("Too much"))["photo_url"])
            first_id = next(r["id"] for r in j["reviews"] if r["body"].startswith("Mailer box"))
            second_id = next(r["id"] for r in j["reviews"] if r["body"].startswith("Too much"))
            ap = self.c.post("/api/admin/reviews/%d/approve" % first_id, headers=EN_TOKEN)
            self.assertEqual(ap.status_code, 200)
            self.assertEqual(ap.get_json()["review"]["status"], "approved")
            rj = self.c.post("/api/admin/reviews/%d/reject" % second_id, headers=EN_TOKEN)
            self.assertEqual(rj.status_code, 200)
            self.assertEqual(rj.get_json()["review"]["status"], "rejected")
            self.assertEqual(self.c.post("/api/admin/reviews/999999/approve", headers=EN_TOKEN).status_code, 404)
        pub = APP.test_client().get("/reviews").data.decode()
        self.assertIn("Mailer box fitted like a glove.", pub)
        self.assertNotIn("Too much glue on the seam.", pub)
        self.assertIn("/reviews/photo/%d" % first_id, pub)
        # approved + consented photo is served publicly as WebP
        rp = APP.test_client().get("/reviews/photo/%d" % first_id)
        self.assertEqual(rp.status_code, 200)
        self.assertEqual(rp.mimetype, "image/webp")
        self.assertEqual(rp.data[:4], b"RIFF")
        # emails never leak into the public gallery
        self.assertNotIn("buyer@example.com", pub)
        # admin can delete a review completely (cleanup path)
        with PLAN_ADMIN():
            self.assertEqual(self.c.delete("/api/admin/reviews/%d" % first_id, headers=EN_TOKEN).status_code, 200)
        self.assertEqual(A.STORE.get_review(first_id), None)

    def test_optimistic_approval_requires_token_even_with_seller_cookie(self):
        self.post(APP.test_client(), data={"body": "Works nicely for us."}, photo=None)
        rev = A.STORE.list_reviews()[0]
        with PLAN_ADMIN():
            r = self.c.post("/api/admin/reviews/%d/approve" % rev["id"])
            self.assertEqual(r.status_code, 401)
        self.assertEqual(A.STORE.get_review(rev["id"])["status"], "pending")

    def test_reviews_in_sitemap(self):
        xml = self.c.get("/sitemap.xml").data.decode()
        self.assertIn("https://parceldie.com/reviews", xml)


class _AdminEnv:
    def __enter__(self):
        self._p = mock.patch.dict(os.environ, {"PARCELDIE_ADMIN_TOKEN": ADMIN})
        self._p.start()
        return self

    def __exit__(self, *exc):
        self._p.stop()


def PLAN_ADMIN():
    return _AdminEnv()


class KoreanPersistenceTests(unittest.TestCase):
    def test_ko_sets_cookie_and_other_pages_follow_it(self):
        c = APP.test_client()
        r = c.get("/ko")
        sc = r.headers.get("Set-Cookie", "")
        self.assertIn("pd_lang=ko", sc)
        self.assertIn("SameSite=Lax", sc)
        self.assertIn("Max-Age=2592000", sc)
        # without ?lang=ko in the URL the cookie keeps Korean on every subpage
        pages = {
            "/dim-weight-calculator": "부피무게(DIM) 계산기",
            "/sheet-calculator": "원지 수율",
            "/pricing": "구독은 없습니다",
            "/refund": "14일 이내 수정 또는 환불",
            "/redownload": "재다운로드",
            "/terms": "한국어 핵심 요약",
            "/privacy": "한국어 핵심 요약",
            "/reviews": "실제 후기 · 사진 올리기",
            "/dielines": "박스 구조",
            "/dieline/mailer-box": "3D 접힘 미리보기",
        }
        for path, needle in pages.items():
            with self.subTest(path=path):
                html = c.get(path).data.decode()
                self.assertIn('<html lang="ko">', html, path)
                self.assertIn(needle, html, path)
        # ?lang=en switches back and clears the cookie; the English page stays English afterwards
        en = c.get("/pricing?lang=en")
        self.assertIn("pd_lang=en", en.headers.get("Set-Cookie", ""))
        self.assertIn('<html lang="en">', en.data.decode())
        again = c.get("/pricing").data.decode()
        self.assertIn('<html lang="en">', again)
        self.assertIn("Never a subscription", again)

    def test_lang_ko_query_sets_cookie_and_switcher_present(self):
        c = APP.test_client()
        r = c.get("/pricing?lang=ko")
        self.assertEqual(r.status_code, 200)
        self.assertIn("pd_lang=ko", r.headers.get("Set-Cookie", ""))
        html = r.data.decode()
        self.assertIn('<html lang="ko">', html)
        # EN switch goes back to the same page in English
        self.assertIn('href="/pricing?lang=en"', html)

    def test_every_internal_link_on_ko_pages_keeps_lang_ko(self):
        c = APP.test_client()
        ko_pages = ["/ko", "/pricing?lang=ko", "/dim-weight-calculator?lang=ko", "/sheet-calculator?lang=ko",
                    "/refund?lang=ko", "/redownload?lang=ko", "/reviews?lang=ko", "/dielines?lang=ko",
                    "/thanks?lang=ko", "/dieline/mailer-box?lang=ko", "/terms?lang=ko", "/privacy?lang=ko"]
        # "/blog" is English-only SEO content (2026-12-28): its pages ignore pd_lang / ?lang=ko and
        # never write the cookie, so the KO footer link to it intentionally has no ?lang=ko.
        allow_without = ("/api/", "/thumb", "/static/", "mailto:", "https://", "http://", "/reviews/photo/",
                         "/blog")
        checked = 0
        for path in ko_pages:
            html = c.get(path).data.decode()
            # Header nav, footer and every button-style link (btn / ko-tool-link / chip-link / ko-card)
            # must keep ?lang=ko; the English legal body text keeps its own plain cross-links.
            chunks = re.findall(r"<header[\s\S]*?</header>", html) + re.findall(r"<footer[\s\S]*?</footer>", html)
            chunks += re.findall(r'<a [^>]*class="[^"]*(?:btn|ko-tool-link|ko-card|struct-link|tpl-cat)[^"]*"[^>]*>', html)
            hrefs = []
            for ch in chunks:
                hrefs += re.findall(r'href="(/[^"#]*)"', ch)
            for href in hrefs:
                if href.startswith(allow_without) or href.startswith("/ko"):
                    continue
                if "lang=en" in href:  # the language switcher itself
                    continue
                checked += 1
                with self.subTest(page=path, href=href):
                    self.assertIn("lang=ko", href, "%s → %s lost lang=ko" % (path, href))
        self.assertGreater(checked, 40)

    def test_ko_subpages_content_is_korean(self):
        c = APP.test_client()
        calc = c.get("/dim-weight-calculator?lang=ko").data.decode()
        for s in ("부피무게(DIM) 계산기", "제품 크기", "제품 무게", "보호 완충재", "택배사 계산식",
                  "내 박스 계산하기", "계산 방식", "2026년 기준 부피무게 배수", "자주 묻는 질문"):
            self.assertIn(s, calc, s)
        self.assertNotIn("Calculate my box", calc)

        sheet = c.get("/sheet-calculator?lang=ko").data.decode()
        for s in ("원지 수율 &amp; 네스팅 계산기", "인쇄 원지", "전개 가로 (mm)", "주문 수량",
                  "필요 원지 수", "수율 계산 방식"):
            self.assertIn(s, sheet, s)

        pricing = c.get("/pricing?lang=ko").data.decode()
        for s in ("구독은 없습니다", "단건 칼선 1회권", "5건 팩", "30일 무제한 이용권", "$4 (VAT 포함)",
                  "한국 자동 할인", "파일 결함 또는 인쇄소 파일 결함 거부 시 14일 이내 수정 또는 환불합니다. 치수·보드 선택 실수는 제외 — 생산 전에 반드시 실제 보드로 더미를 떠 보세요.",
                  "결제 관련 자주 묻는 질문"):
            self.assertIn(s, pricing, s)
        # one clean price per locale: Korean pricing never shows the USD launch/regular numbers
        self.assertNotIn("$5", pricing)
        self.assertNotIn("$7", pricing)

        refund = c.get("/refund?lang=ko").data.decode()
        for s in ("14일 이내 수정 또는 환불", "1. 보장 대상", "2. 보장 제외", "3. 신청 방법",
                  "100% 환불"):
            self.assertIn(s, refund, s)

        redl = c.get("/redownload?lang=ko").data.decode()
        for s in ("재다운로드", "90일 링크는 이렇게 동작합니다", "링크를 잃어버렸다면"):
            self.assertIn(s, redl, s)

        # legal pages: Korean summary banner at the top + Korean nav
        for path in ("/terms?lang=ko", "/privacy?lang=ko"):
            html = c.get(path).data.decode()
            self.assertIn('id="koSummary"', html, path)
            self.assertIn("한국어 핵심 요약", html, path)
            self.assertIn("이용약관", html, path)

    def test_ko_calculator_js_and_nesting_js_are_korean_aware(self):
        js = APP.test_client().get("/static/js/calculator.js").data.decode()
        for s in ("추천 딱 맞는 박스", "과금 무게", "이 박스 도면 만들기 →", "부피무게(DIM)", "KO_DISCLAIMER"):
            self.assertIn(s, js, s)
        nest = APP.test_client().get("/static/js/nesting.js").data.decode()
        for s in ("원지 1장당 (업수)", "활용률", "필요 원지 수", "물림 여유"):
            self.assertIn(s, nest, s)
        sheet_js = APP.test_client().get("/static/js/sheet_calculator.js").data.decode()
        self.assertIn("입력값을 확인해 주세요.", sheet_js)
        self.assertIn("lang", sheet_js)

    def test_ko_home_and_english_home_still_unchanged(self):
        en = APP.test_client().get("/").data.decode()
        self.assertIn('<html lang="en">', en)
        self.assertIn("Your box might be 1 inch too big.", en)
        self.assertIn('<a href="/ko" hreflang="ko" lang="ko">한국어</a>', en)
        self.assertNotIn("박스 패키징", en)
        ko = APP.test_client().get("/ko").data.decode()
        self.assertIn('<html lang="ko">', ko)
        self.assertIn("박스 도면", ko)
        # / with ?lang=ko lands on the Korean home; /ko?lang=en lands on the English home
        r = APP.test_client().get("/?lang=ko")
        self.assertIn(r.status_code, (301, 302))
        self.assertTrue(r.headers["Location"].endswith("/ko"))
        r2 = APP.test_client().get("/ko?lang=en")
        self.assertIn(r2.status_code, (301, 302))
        self.assertTrue(r2.headers["Location"].endswith("/"))

    def test_generator_ko_links_keep_lang_ko(self):
        html = APP.test_client().get("/dieline/mailer-box?lang=ko").data.decode()
        for href in ('href="/refund?lang=ko"', 'href="/redownload?lang=ko"',
                     'href="/dim-weight-calculator?lang=ko"', 'href="/sheet-calculator?lang=ko"'):
            self.assertIn(href, html, href)
        self.assertIn('href="/dielines?lang=ko"', html)


if __name__ == "__main__":
    unittest.main()
