# ParcelDie v2 품질 감사 & 블루프린트 — 경쟁사(Pacdora/Packly) 대조

날짜: 2026-12-25 · 작성: ParcelDie v2 품질 감사 서브에이전트
범위: `products/dieline-mvp` (읽기 전용 감사 — **프로덕션 코드 수정 없음**)
요청: 사용자가 `parceldie.com`을 직접 보고 "① 박스가 어색하고 접힘이 이상하고 사실감이 없다 ② 경쟁사에 있는 실제 많이 쓰는 박스가 없다 ③ 사이트 UI·3D '때깔'이 Pacdora보다 납작하고 아마추어 같다"고 지적 → 3가지 전부에 대해 가차 없는 감사 + 즉시 착수 가능한 v2 블루프린트. 추가 지시: **"실제적으로 많이 쓰는 박스가 위로"** — `/dielines`와 홈 첫 화면의 배치/정렬을 실수요 베스트셀러 우선으로 바꿀 것.

---

## 0. 한 줄 결론 (가차 없이)

사용자의 세 가지 지적은 **모두 사실이다.** 변명 여지가 없다.

1. **3D가 WebGL이 아니다.** 라이브 미리보기는 `static/js/three-lite.js`(121 KB)의 **Canvas 2D 페인터 알고리즘**이고, 카탈로그 썸네일은 **서버가 계산한 SVG**(`dieline/thumbs.py`)다. 모든 면이 같은 갈색·같은 램버트 조명·같은 1px 어두운 외곽선·같은 카메라 한 각도라서, 닫힌 박스는 전부 **"갈색 벽돌"**로 보인다(스크린샷 `downloads/parceldie-3d-grid-toggle-2026-12-24/01-desktop-3d-grid-top.png`, `downloads/parceldie-watermark-2026-12-25/after-3d-desktop.png`).
2. **101개를 늘렸지만 "실수요 상위"의 정렬·구조·템플릿이 비어 있다.** Pacdora가 2026년 상반기 실제 설계 프로젝트 1,010만 건을 집계해 공개한 박스 스타일 순위(§1.1)와 대조하면: FEFCO 0215(텍톱+스냅락 메일러), FEFCO 0217/0222(손잡이 일체형 골판지 캐리박스), FEFCO 0300(풀텔레스코프), 진짜 리지드(그레이보드+랩핑) 박스 3종, 로프/리본손잡이 쇼핑백, 종이컵 캐리어, 셀프락 농산물 트레이, 0840 진열대(FSDU) 등 **경쟁사 최상단에 있는 구조가 없거나 지나치게 단순화**되어 있다. 게다가 **100개 "템플릿"은 단 17개 구조의 재활용**이고, 맨 앞 16장이 전부 메일러(총 21장)이며, `Burger Clamshell Box 120×120×80mm` 프리셋은 실제로는 `flip-top-box` 구조로 만들어진 **라벨과 구조 불일치**다.
3. **영어 홈페이지에는 3D 박스가 아예 없다.** 히어로는 "Your product shouldn't pay for empty air" + DIM 계산기 폼이다. 반면 `/ko`에는 3D 박스 히어로 카드가 있다(`downloads/parceldie-ko-seo-2026-12-24/ko-desktop-hero.png`). `/dielines`는 페이지 상단 SEO 문단이 첫 화면을 먹고, 생성기 `/dieline/<slug>`는 3D 캔버스가 4줄 컨트롤 아래·접힘선 아래로 밀려 있다(`downloads/parceldie-wave3-polish-2026-12-24/02b-tie-belt-sleeve-generator-3d-100.png`).

### 가장 큰 레버리지 – 이 순서로만

| 우선 | 할 일 | 왜 | 리스크 |
|---|---|---|---|
| **L1** | **Popular-First 재정렬 + Top-24 "Best Sellers" 기본 뷰 + Specialty 강등** (§1.5–1.7) | "실제 많이 쓰는 박스가 위로" 요구 그 자체. 첫 두 줄이 "진짜 커머셜 패키징 툴"로 보임. 코드 몇 줄 + 템플릿 정렬 | **0** (순수 정렬/표시) |
| **L2** | **오프라인 Three.js PBR로 101개 썸네일 일괄 재렌더(WebP)** + 그 파이프라인을 생성기 라이브 뷰어로 승격 (§2.4) | 첫인상의 90%는 `/dielines` 썸네일이다. 라이브 뷰어만 바꿔도 그리드의 "갈색 벽돌"은 그대로 남는다 | 중(오프라인 렌더는 런타임 리스크 0, 라이브는 플래그+폴백) |
| **L3** | **첫 화면 재구성**: 영어 홈에 `/ko`의 3D 히어로 이식, `/dielines` SEO 문단을 그리드 아래로, 생성기 기본 탭=3D·캔버스 상단 고정, 스튜디오 컨트롤 접기 (§3) | "때깔" 지적은 렌더러만의 문제가 아니라 정보 우선순위 문제 | 낮음 |

### Three.js PBR이 최고 ROI인가? — **조건부 YES**
3D 품질 자체만 보면 **단일 최대 업그레이드가 맞다**(§2.4에서 근거·스펙·비용 제시). 단, **썸네일까지 같은 파이프라인으로 굽는 것이 조건**이다. 라이브 캔버스만 Three.js로 바꾸면 생성기 3D는 좋아지지만 `/dielines` 첫 화면은 여전히 서버 SVG(두께·크리즈·그림자·재질 없음)다. 그래서 v2의 정답은 하나의 PBR 파이프라인을 두 곳에 쓰는 것: **(a) 오프라인 Playwright 프리렌더 → 101 구조 + Top-24 템플릿 썸네일 WebP, (b) 생성기 라이브 뷰어(WebGL2 불가 시 기존 three-lite 폴백).**

---

# Part A — Pacdora 벤치마크: 없는 실수요 vs 필러 강등

## 1.1 근거: Pacdora 실제 설계 활동 순위 (1,010만 프로젝트, 2026.1–6)

출처: Pacdora 보도자료 "The World's Most-Manufactured Box Doesn't Crack the Top 3 in Packaging Design Activity" (2026-07-09, accessnewswire). 2026-01-01~06-30 생성된 10,099,037개 프로젝트 중 박스/카톤 5,086,923건을 구조 스타일로 분류.

| 순위 | 박스 스타일 | 설계 프로젝트 수 | 참여 디자이너 수 |
|---|---|---|---|
| 1 | **Tuck-end & lock-bottom folding cartons** (reverse/straight tuck, crash-lock bottom) | **1,582,123** | 231,393 |
| 2 | **Mailer boxes** (roll-end trays, FEFCO 04xx, typified by 0427) | **960,810** | 192,645 |
| 3 | **Handle & specialty folding cartons** | **561,375** | 101,132 |
| 4 | **Rigid gift boxes** | **328,849** | 70,279 |
| 5 | **Drawer & sleeve boxes** | **296,553** | 60,203 |
| 6 | **Shipping cartons** (RSC, FEFCO 0201/0203) | **277,815** | 71,683 |
| 7 | **Food-service flip boxes** (pizza & burger) | **214,492** | 53,282 |
| 8 | **Lid-and-base boxes** | **203,438** | 43,806 |
| 9 | **Display & counter boxes** | **164,752** | 30,240 |
| 10 | **Flip-top cartons** (hinged lid) | **162,160** | 38,687 |

추가 신호(라이브러리 규모, `pacdora.com` 및 카테고리 페이지 2026-12 확인):

| Pacdora 채널 | 규모 | 우리 대응 |
|---|---|---|
| Dielines 전체 | 3,000+ (문서에 따라 5,500+) | 101 구조 |
| Folding Box dielines | 434 | Folding/tuck 계열 약 30 |
| Tuck End dielines | 285 | 4 (tuck/straight/auto/snap) + 변형 6 |
| Mailer Box dielines | 200+ | 1 (mailer-box) + 프리셋 21 |
| Rigid Box dielines | 55 | 0 (진짜 리지드) / 카톤식 "rigid" 7 |
| Paper Bag dielines | 28 | 1 |
| Gift Box dielines | 500+ | 다수(폴리곤·노벨티 포함) |
| FEFCO dielines | 116 | RSC/0203/0200/0410 계열 4 |
| 홈 "Top dieline categories" | **Folding Box · Tuck End Box · Paper Bag · Box with Lid · Display Box · Tray Box · Rigid Box · Envelope** | Paper Bag(1)·Rigid(0)·Tray Box(사각 트레이 없음) 취약 |
| `/dielines` 첫 화면 대표 템플릿 | Rollover hinged lid mailer · Reverse tuck end · Tuck end mailer · **FEFCO 0201 RSC** · Cosmetic box · **Flip-top magnetic gift box** · **FEFCO 0300 FTSSC** · **FEFCO 0217 carry handle + snap lock** · **FEFCO 0426 self-locking tray + hinged lid** · Food drawer · Tuck end card game · Medicine · Sweet · **Cake box with handle** · **Paper shopping bag** | 0300·0217·0426(self-lock)·케이크 상자 손잡이·쇼핑백(로프) 없음/단순 |
| Packly 제품군 | Rollover hinged lid(버튼홀·훅·접착스립) · Lid&bottom(3/4·full·double wall) · 1-2-3 bottom · Auto bottom · Hanging box(3종) · Handle box(3종) · Tray(2) · Sleeve(3) · Open end box · Dispenser · Display · Gable top · Bag box · Seal end · RSC · Insert · Separator · Envelope, **Mailer envelopes**, Ecommerce boxes 10, Cardboard displays 15, Rigid (new) | 로프/리본백·겹벽 lid·행잉박스 변형·인서트(별도 엔진 있음) 없음 |
| Pacdora 3D 렌더 기술 | WebGL 실시간 + V-Ray 오프라인. **roughness·metalness·clearcoat·IOR·normal map·transmission·opacity, 환경광(lightIntensity), 그림자+바닥(useShadow), 재질 템플릿, 접기 슬라이더** | Canvas 2D 램버트 (§2) |

## 1.2 우리 101 vs Pacdora 분류 — 커버리지 한눈 표

| 패밀리 | Pacdora/Packly 수요 신호 | 우리 보유 | 판정 |
|---|---|---|---|
| Tuck-end & lock-bottom 단상자 | **#1 (1.58M)** | tuck-end, straight-tuck, auto-lock, snap-lock + angled-tuck, trapezoid, dropper, lipstick, steep-collar, blister | **강함** (변형 옵션 일부 부족) |
| Mailer (roll-end 04xx) | **#2 (961K)** | mailer-box(0427) 만. 0215 tuck-top mailer, 0426 self-lock mailer 없음 | **취약** — 0427 단일 의존 |
| Handle/specialty folding | **#3 (561K)** | gable, long-carry-mailer, suitcase, tote-box, cake-carrier-tall | **취약** — 0217/0222 골판지 캐리박스 없음 |
| Rigid gift box | **#4 (329K)** | magnetic-book, shoulder-neck, cube, frame-window, phone-telescope, watch-pillow, eyeglasses — **전부 0.5 mm 종이 카톤 방식** | **구조적으로 다른 물건** — 진짜 리지드(그레이보드 1.5–3 mm + 랩핑 감김 여유) 0종 |
| Drawer & sleeve | **#5 (297K)** | drawer-box, sleeve-box, tie-belt-sleeve, macaron-sleeve-tray | 양호(단, 썸네일·옵션 빈약) |
| Shipping (RSC 0201/0203) | **#6 (278K)** | rsc, full-overlap-rsc, hsc, five-panel-folder, shipping-divider, pallet-tray-collar | 양호 (0202/0211/0212 없음) |
| Food-service flip (pizza/burger) | **#7 (214K)** | flip-top-box(bakery/pizza), burger-clamshell, donut, bento, cake-slice | 양호하나 0426 self-lock·통풍홀 없음 |
| Lid & base | **#8 (203K)** | two-piece-box (lid skirt 고정 0.5H), two-piece rigid 없음 | **단순화** (full/3-4 높이·겹벽 없음) |
| Display & counter | **#9 (165K)** | display-tray, pdq-display, tear-away, gravity-dispenser, tier-step, counter-easel | 양호 (0840 FSDU 없음) |
| Flip-top cartons (hinged lid) | **#10 (162K)** | flip-top-box, cake-carrier-tall, cookie-window | 양호 |
| Paper bag / carrier | Pacdora top category (28종), Packly Bag box | **paper-bag 1종** (스타디움 타공 손잡이만) | **취약** — 로프/리본/플랫탑/케이크백/컵캐리어 없음 |
| Envelope / mailer | Pacdora top category "Envelope"; Packly Mailer envelopes | rigid-envelope, clasp-envelope, book-fold, LP, CD, triangular | 양호 |
| Produce / tray | Packdroid/Pacdora FEFCO 0431/0432 | display-tray, pallet collar, octabin | self-lock 농산물 트레이 없음 |
| Pouch | Pacdora mockup top "Pouch/Bag" | stand-up-pouch 1종 | 취약(변형 0) |

## 1.3 반드시 추가할 **Top 15 실수요 구조** (미보유 또는 구조 단순화)

우선순위 = Pacdora 순위 × 우리 부재 여부 × 제작 난이도. 각 행에 바로 착수 가능한 스펙을 붙인다. 기본 보드·치수는 관행값.

| # | 정확한 이름 | 코드/레퍼런스 | 왜 고객이 돈을 내는가 | 현재 우리 상태 | 구현 스펙 (엔지니어용) |
|---|---|---|---|---|---|
| **N1** | **Tuck-Top Mailer with Snap-Lock / Auto-Lock Bottom** | **FEFCO 0215** (Pacdora FEFCO 116종 최상단 3번째; Packly "Tuck end + 1-2-3/auto bottom") | 0427보다 보드 적게 들고 납작하게 펴서 배송, 텍톱 개봉, 무접착 자동/스냅 바닥 — 의류·구독·전자 소품 | 없음 | 4패널 튜브 + 텍톱(더스트 플랩 2) + 스냅락(1-2-3) 바닥(또는 auto-lock 옵션). 기본 200×150×60, E-flute 1.5 / 350 gsm 선택. 옵션: `bottom_type=snap|auto`, `thumb_notch`, `window`. slug `tuck-top-mailer-0215`. |
| **N2** | **Corrugated Carry Box with Integral Top Handle** | **FEFCO 0217 / 0222** (Pacdora 홈 대표 템플릿 "FEFCO 0217 carrying handle top – snap lock bottom"; "Cake box with handle") | 베이커리·치킨·케이크·세트 메뉴·프로모션 키트. 손잡이가 윗덮개에서 접혀 올라가는 1장 골판지 캐리어 | gable-box(종이 게이블)와 long-carry-mailer(5패널)만 — 0217 없음 | 4패널 + 바닥 스냅락(또는 auto-lock) + 윗덮개 2장이 위에서 맞물려 두 겹 손잡이 형성(손가락 타공, 세로 20 mm), 옆면 더스트 플랩. 기본 250×200×120, B/E-flute. 옵션 `bottom_type=snap|auto`, `handle_cut=euro|stadium`. slug `carry-handle-box-0217`. |
| **N3** | **Self-Locking Tray + Hinged Lid (true FEFCO 0426)** — 기존 flip-top-box 업그레이드 | **FEFCO 0426** (Pacdora 대표 템플릿 1번 "rollover hinged lid mailer" / "FEFCO 0426 tray with front self locking walls and hinged lid") | 피자·베이커리·이커머스 메일러 양쪽. 지금 우리 flip-top은 "0426-style"이라 쓰고 있으나 앞벽이 셀프락이 아님 | `flip-top-box`는 단순 트레이+덮개+스커트, 고정 | `front_lock=true` 옵션: 앞벽 2겹 셀프락 + 덮개 스커트의 잠금 이어(2개) + 후면 통풍 퍼포레이션(선택) + 모서리 락 탭. `skirt_height` 옵션(0.55H 고정 → 가변). 기본 330×330×45 유지. |
| **N4** | **Full-Telescope Lid & Base / Shoe Box** — two-piece-box 업그레이드 | **FEFCO 0300 FTSSC** (Pacdora 대표 템플릿; Packly "Lid and bottom: 3/4, full, double wall") | 신발·의류·선물·양초. 뚜껑 깊이가 바닥 전체를 덮는 풀텔레스코프가 표준인데 우리는 뚜껑 스커트가 `clamp(0.5·H, 8, 60)` 고정 | `two-piece-box` | 옵션 `lid_mode=half|three_quarter|full|custom` + `lid_depth` 수동, `double_wall=true`(바닥 겹벽 12 mm), 뚜껑 코너 글루탭/접이. 0300 변형(측면 슬롯)은 full일 때 자동. |
| **N5** | **Roll-End Mailer 변형: Buttonhole / Hook / Adhesive Strip** | Packly "Rollover hinged lid: Buttonhole · Hook · With adhesive strip · With 3 inside flaps" | D2C 언박싱. 뚜껑 잠금 방식을 버튼홀/훅으로 바꾸는 것만으로 리브랜딩 수요 | `mailer-box`는 lock ears 고정 | 옵션 `front_lock=none|ears|buttonhole|hook`, `adhesive_strip=off|on`(3D에 박리지 띠), `inner_extra_flap`. 기하: 뚜껑 전면 flap에 원형 버튼홀+전벽 버튼 / 훅 슬릿. |
| **N6** | **Rigid Two-Piece Neck Box (grayboard wrapped lid + base)** | Pacdora Rigid 55종 기본형("box with lid luxury box", "Skincare box with lid") | 럭셔리 화장품·향수·주얼리. **우리 "rigid"는 0.5 mm 종이 카톤**이라 업계 리지드와 다름 | 없음 (진짜 리지드 0) | 새 보드 패밀리 `rigid`(grayboard 1.5/2.0/2.5/3.0 mm) + **랩핑 감김(wrap) 계산**: 판넬마다 15 mm turn-in + 3 mm 코너 여유. 부품 2개(바닥 트레이, 뚜껑; 뚜껑 높이 3/4·full). 기본 200×150×60 (2 mm 보드). 3D: 보드 두께 2 mm + 겉면 랩핑 여유선. |
| **N7** | **Rigid Double-Door Gift Box** | Pacdora Rigid 2번 템플릿 "Double door gift box / Double door rigid gift box" | 명절·웨딩·기업 선물. 양문 열림이 "프리미엄" 신호 | 없음 | 베이스 트레이 + 좌우 문 2짝(중앙 자기 여밈, 각 문 폭 L/2+겹침 3 mm) + 지붕 띠(폭 30–50 mm). 옵션 `door_overlap`, `magnet=2|4`, 리본 탭. 기본 260×180×70. |
| **N8** | **Rigid Drawer / Sleeve Box with ribbon pull + finger notch** | Pacdora "Square drawer gift box · Sleeve drawer perfume box"; Packly "Pull out box: standard tray · double wall tray" | 쥬얼리·향수·샤워밤. 우리 `drawer-box`는 썸네일 노치 옵션조차 없음 | `drawer-box` (thumb_notch `off` 고정) | `drawer-box`에 `thumb_notch=on|off`, `ribbon_pull=off|on`(3D 리본 루프), `sleeve_double_wall`, 보드 `rigid` 선택 가능. |
| **N9** | **Rope / Ribbon Handle Shopping Bag + Flat-Top Boutique Bag** | Pacdora Paper Bag 28종("paper bag with rope lock inserts", "flat top tote", "arc holes"); Packly "Bag box" | 리테일 쇼핑백은 패키징 카테고리 최상단. 우리 `paper-bag`는 스타디움 타공 하나뿐 | `paper-bag` 단일 | 옵션 `handle_type=diecut|rope|ribbon|flat_turnover`. 로프: 전후면 타공 Ø8 + 보강 패치(원형 30 mm) 2겹, 3D에 로프 곡선(카텐어리). 플랫탑: 턴오버 탑 45 mm + 타공 손잡이. `gusset_w` 파라미터 노출. 기본 220×100×300. |
| **N10** | **Paper Cup Carrier (2 / 4 cup drink carrier)** | Pacdora Paper Bag 목록 "Paper cup holder dieline"; 일반 테이크아웃 필수품 | 카페·테이크아웃. 4컵 종이 캐리어는 수요 확실 | 없음 (bottle-carrier만) | 평판 1장 + 2겹 손잡이 접기 + 컵 홀 2/4개(Ø 80–90 mm, 90×90 mm 피치) + 접이식 격벽? 기본 4컵 200×100×90, E-flute 1.5. slug `cup-carrier-4`. |
| **N11** | **Overlap Slotted Carton (OSC) & Hinged-Lid Slotted Box** | **FEFCO 0202** (Pacdora FEFCO 목록); 0211/0212 (BoxLab) | RSC와 풀오버랩 사이 중량 발송. 0202는 표준 FEFCO 코드 | 없음 (0201/0203만) | RSC 빌더 파라미터화: `flap_ratio`(0.5=RSC, 0.75=OSC, 1.0=FOL). 0211은 상자 몸통+힌지 뚜껑 슬롯드. 기본 400×300×250, B-flute. |
| **N12** | **Self-Locking Produce / Greengrocer Tray** | **FEFCO 0431 / 0432 / 0433** (Packdroid/Pacdora "Produce & Greengrocer Tray — Self-Locking") | 과일·야채·식자재 매장 진열. 무접착 2겹 모서리 셀프락 | `display-tray`(경사 트레이)만 | 2중 벽 모서리 셀프락(0431), 이중 탭 끝단(0432), 모서리 포스트(0433). 기본 400×300×120, B-flute. 슬롯/손잡이 옵션. slug `produce-tray-0431`. |
| **N13** | **Floor Display Stand (FSDU, 4-shelf)** | **FEFCO 0840** (Pacdora Display 목록 "FEFCO 0840 cardboard display stand dieline") | 매장 매대 진열(리테일 납품 필수). 우리는 카운터 PDQ만 있음 | pdq-display, tier-step(2단)만 | 4단 선반 + 측면 받침(기둥 2) + 헤더 + 베이스 + 뒷판. 기본 400×300×1500, B/E-flute. 슬롯 끼움. slug `floor-display-0840`. |
| **N14** | **Hanging Display Window Box / Hanging Box (1-2-3 or crash-lock bottom)** | Packly "Hanging box: Tuck end · 1-2-3 bottom · Crash lock bottom", "Slim hanging box – back hang hole"; Pacdora "Hanging display window box" | 페그보드 소매(화장품·전자 소품·문구). 우리 `euro-hang-box`는 텍톱+헤더 1종 | euro-hang-box, hang-tab-sleeve | `euro-hang-box`에 `bottom_type=tuck|snap|auto`, `hang=front|back|both`, `slim` 변형. 기본 90×60×150. |
| **N15** | **Stand-Up Pouch family: Windowed Kraft Pouch / Flat-Bottom (Box) Pouch / 3-Side Seal Sachet** | Pacdora mockup "Pouch / Bag" 최상위; 일반 커피·스낵·보충제 | 이커머스 소프트 패키징 수요 방대. 우리는 도이팩 1종 | `stand-up-pouch` 1종 | 변형 3종 빌더(도이팩 윈도우 옵션, 평바닥 박스 파우치 = 4면 접이 + 바닥 직사각, 3면 씰 사셰). 옵션 `zip=on|off`, `window=shape`, `tear_notch`. 기본 150×90+40 mm. |

> 보너스(차후): **Cake Box with integrated high handle** 변형(기존 cake-carrier-tall 업그레이드: 4면 힌지 + 윗면 손잡이 2겹), **FEFCO 0423 self-locking tray(뚜껑 없음)**, **Tuck-end with tear strip**(이미 `tear_strip` 옵션 있음 — 홍보만 안 됨), **Tuck-end with safety-lock tabs**(tuck flap lock slit 옵션).

## 1.4 기존 베스트셀러 "구조 단순화" — 제자리 수정 8건

| slug | 지금 상태 (코드 확인) | Pacdora/Packly 기준 | 고칠 것 |
|---|---|---|---|
| `flip-top-box` | "FEFCO 0426-style": 셀프락 없는 트레이+덮개, 스커트 `clamp(0.55·(H+t),10,60)` 고정, 락탭·통풍 없음 | 0426 = 앞벽 self-lock, 덮개 측면 이어 락, 후면 통풍 퍼포 | N3 참조. `front_lock`, `vents=on|off`, `skirt_ratio` |
| `two-piece-box` | 뚜껑 스커트 `clamp(0.5·H, 8, 60)` 고정, clearance +0.8 mm, 겹벽 없음 | Packly: 3/4·full·double-wall / FEFCO 0300 | N4 참조 (`lid_mode`, `lid_depth`, `double_wall`) |
| `drawer-box` | `thumb_notch` 옵션 `['off']` 고정, 리본 없음, 거쳐 썸네일 표시 | Pacdora "Sleeve drawer perfume box" | `thumb_notch=on|off`(기본 on), `ribbon_pull=on|off` |
| `magnetic-book-box` | 보드 0.5 mm FC, "자석 = 다이컷 구멍 2개", 회색보드/랩핑/리본/스파인 두께 없음 | Pacdora "Flip top magnetic gift box" (리지드 1순위) | `rigid` 보드 패밀리 도입 + `magnet` 표시(3D 작은 원형 금속 디스크), `spine_width`, `ribbon=on|off`, 랩핑 감김(3D) |
| `paper-bag` | 핸들 = 다이컷 스타디움 슬롯만, `window_style` 없음 | Pacdora Paper Bag 28종 | N9 참조 (`handle_type`, `window`, `gusset_w`) |
| `gable-box` | 바닥 1-2-3 고정, 핸들 = 지붕 패널 2겹(스타디움), `handle_style=top_slot` | Packly Gable top box: auto bottom / 1-2-3 / no-handle | `bottom_type=snap|auto`, `handle=none|diecut` 변형. 이미 `carry_handle`(플라스틱) 옵션 있음 |
| `pillow-box` | 버튼홀/행잉 없음, `thumb_notch` off 고정 | Packly "Pillow box with opening buttonhole" | `buttonhole=off|on`, `hang=off|on`(소매 걸이) |
| `display-tray` | 경사 트레이(벽 3종), 쉘프레디 분리선 없음 | Pacdora display/SRP | `scar=off|on`(오픈 스트립 퍼포), `divider_slots=off|on` |

또한 **`stand-up-pouch`, `burger-clamshell`, `cookie-window-carton`, `cake-carrier-tall`, `long-carry-mailer`**는 옵션이 거의 없다 — Top-24에 올라가는 만큼 §1.4 수준으로 옵션을 최소 1–2개씩은 열어야 "툴"로 보인다.

## 1.5 "필러" 강등 & 카탈로그 재조직 (사용자 핵심 요구: 실수요 박스가 위로)

**현재 문제 (객관적 사실):**
- `/dielines` 기본 정렬 = `geo.STRUCTURE_ORDER` = `STRUCTURES` dict 삽입순. 1–17은 원래 17종, 그 뒤는 wave1→4 추가순이라 **수요와 무관**.
- 기본 카탈로그가 101개 전부(ID 정렬). 첫 화면에 노출되는 12개 = mailer, rsc, reverse tuck, straight tuck, sleeve, two-piece, auto-lock, snap-lock, **pillow, gable, display tray, hexagon**. hexagon·pillow가 1화면에 끼어 있고, 정작 magnetic box·PDQ·paper bag·pizza flip-top은 13번 이후.
- 홈(`templates/index.html`)은 `_structures.html`로 **101개 전부를 한 그리드에** 출력. 검색·뷰 토글 없음.
- 100 템플릿 뷰(`?view=templates`) 첫 16장이 전부 메일러, 그 다음 4장이 피자(flip-top) — 첫 줄 4장이 메일러 4형제(Classic/Small/Medium/Large). "때깔" 이전에 **상품성이 안 보임**.
- 노벨티(하트·별·피라미드·보물상자·랜턴)가 "Gifting & Events" 탭에 섞여 있음.

### 재조직안 (단일 데이터 소스로)

새 파일 `dieline/popularity.py`:

```python
# 단일 진실 원천 — 정렬/기본뷰/홈 피처드/템플릿 순서가 모두 이 파일을 참조한다.
TOP24 = [  # 순서가 곧 UX. 절대 바꾸지 말 것(변경 시 사용자 보고).
    "mailer-box",            # 1  FEFCO 0427 — Pacdora #2 (960,810)
    "tuck-end-carton",       # 2  Reverse Tuck End — Pacdora #1 (1,582,123)
    "rsc-shipping-box",      # 3  FEFCO 0201 — Pacdora #6 (277,815); 세계 최다 제조
    "straight-tuck-end",     # 4  Straight Tuck End — Pacdora #1
    "auto-lock-bottom",      # 5  Crash-lock — Pacdora #1
    "snap-lock-bottom",      # 6  1-2-3 bottom — Pacdora #1 / Packly 최상단
    "flip-top-box",          # 7  FEFCO 0426 pizza/bakery — Pacdora #7 (214,492)
    "gable-box",             # 8  Handle/specialty — Pacdora #3 (561,375)
    "two-piece-box",         # 9  Lid & base — Pacdora #8 (203,438)
    "magnetic-book-box",     # 10 Rigid #1 "flip top magnetic gift box" — Pacdora #4 (328,849)
    "drawer-box",            # 11 Drawer/sleeve — Pacdora #5 (296,553)
    "sleeve-box",            # 12 Sleeve — Pacdora #5
    "display-tray",          # 13 Display & counter — Pacdora #9 (164,752)
    "pdq-display",           # 14 PDQ header display — Pacdora #9
    "paper-bag",             # 15 Paper Bag — Pacdora top category (28종)
    "burger-clamshell",      # 16 Food-service flip — Pacdora #7
    "pillow-box",            # 17 소형 선물 표준
    "cake-carrier-tall",     # 18 "Cake box with handle" — Pacdora 홈 대표
    "cookie-window-carton",  # 19 Bakery window box — Pacdora 홈 대표
    "full-overlap-rsc",      # 20 FEFCO 0203 — Pacdora #6 (명시: 0201/0203)
    "hsc-box",               # 21 FEFCO 0200 — 트레이/완충 표준
    "rigid-envelope",        # 22 Envelope — Pacdora top category / Packly mailer envelopes
    "euro-hang-box",         # 23 Hanging display box — Packly Hanging box
    "stand-up-pouch",        # 24 Pouch — Pacdora top mockup category
]

# 54종 "Commercial Library" — Top24·Specialty를 뺀 나머지(현재 레지스트리 순 유지)
STANDARD = [
    "suitcase-box", "fries-scoop", "cup-sleeve", "noodle-takeout", "cake-slice-box",
    "bottle-carrier-4", "bottle-carrier-6", "vinyl-lp-mailer", "book-fold-mailer", "triangular-mailer",
    "shoulder-neck-box", "hang-card-blister", "five-panel-folder", "dispenser-box", "macaron-sleeve-tray",
    "cupcake-carrier-4", "donut-flat-box", "sandwich-wedge", "egg-carton-6", "wine-neck-carrier",
    "beer-can-wrap-4", "round-cylinder-tube", "coffee-bag-gusset", "angled-tuck-box", "steep-collar-jar-box",
    "header-bag-card", "tear-away-display-box", "trapezoid-cosmetic-box", "garment-flat-box", "corner-crush-mailer",
    "folder-pocket-a4", "bin-divider-tote", "phone-box-telescope", "watch-pillow-box", "eyeglasses-case-box",
    "double-lid-mailer", "cube-gift-box", "frame-window-box", "bento-lunch-box", "juice-tetra-gable",
    "dropper-serum-box", "lipstick-slim-carton", "soap-band-belly", "blister-pharma-carton", "gift-set-duo-tray",
    "shoe-box-hinged", "tie-belt-sleeve", "business-card-box", "envelope-clasp-mailer", "pallet-tray-collar",
    "shipping-divider-box", "tier-step-display", "hang-tab-sleeve", "long-carry-mailer",
]

# 23종 "Specialty & Shapes" — 기본 화면/홈 피처드에서 완전 강등. "Specialty" 탭 또는 ?view=specialty 에서만.
SPECIALTY = [
    "hexagon-box", "octagon-box", "pentagon-box", "heart-box", "star-box",
    "pyramid-box", "cone-box", "bowtie-mailer", "petal-top-box", "treasure-chest-box",
    "lantern-gable-box", "hex-tube-tall", "oval-tube-box", "tote-box", "cd-sleeve",
    "magazine-file-holder", "counter-easel-stand", "popcorn-box", "sushi-boat-tray",
    "hotdog-tray", "pizza-slice-tray", "ice-cream-cone-holder", "octabin-bin",
]

ALL_ORDER = TOP24 + STANDARD + SPECIALTY   # 반드시 101종 == set(STRUCTURES)
```

**구현 지침 (파일별):**
1. `app.py::_structures_public()` — `for slug in geo.STRUCTURE_ORDER` → `for slug in popularity.ALL_ORDER`(정의 안 된 slug 있으면 assert). 각 항목에 `"tier": "top"|"standard"|"specialty"`, `"rank": 1..101` 추가.
2. `app.py::catalog()` — `view` 파라미터: `popular`(기본) / `all` / `templates` / `specialty`; 기존 `?view=templates` 유지, `?view=structures`는 `all`로 별칭. 기본 렌더는 `structures=Top24` + `tier` 필터용 전체 목록(또는 Top24만 DOM에 넣고 "All 101 보기" 클릭 시 `?view=all` 링크). **요구: 기본 첫 2줄(8장)이 Top-8.**
3. `templates/_catalog.html` — 탭: `Best Sellers 24`(신규, 기본) · `All 101` · 7개 카테고리 탭 · **맨 끝 `Specialty & Shapes 23`**. 카탈로그 상단 eyebrow/count 문구를 "24 best-selling box structures"로 (101 자랑 문구는 `/dielines?view=all`·하단으로 이동).
4. `templates/index.html` — 히어로 아래 "Best-selling box structures" 8장(Top-8)만 노출, 나머지는 링크. `_structures.html`의 101개 전부 렌더 삭제 → **LCP 개선 + 첫인상 개선**.
5. `app.py::KO_FEATURED` — `mailer-box, rsc-shipping-box, tuck-end-carton, flip-top-box, gable-box, magnetic-book-box` 6장으로 교체(현재 `long-carry-mailer`, `phone-box-telescope`는 한국 실수요가 아님).
6. `templates/generator.html::structurePicker`(`#structurePickerGrid` 101장) — 같은 순서 + `Specialty` 접기/탭.
7. `sitemap.xml`/기존 URL: 슬러그 변경 없음 → 301 불필요. `?view=structures` 별칭 유지.
8. 카테고리 6개는 유지하되 **탭 순서**: E-Commerce Mailers → Food & Bakery → Cosmetics & Wellness → Apparel & Retail → Gifting & Events → Shipping & Heavy-Duty → Display & Counter → **Specialty & Shapes**. (탭에 specialty를 category id `specialty`로 추가하지 말고 `tier=specialty` 필터로 처리할 것 — 101종의 category 값은 FEFCO 업계 분류로 유지.)

### 기본 뷰의 정의 (문서용 확정안)
- **`/dielines` (no params)** = `Best Sellers` 24종, **3D Grid 레이아웃 기본**(4열 데스크톱 / 2열 모바일), 2D+3D 토글 유지.
- **홈** = Best-8 (Top-8) + "Browse all 101 →".
- **`/dielines?view=all`** = 101종 `ALL_ORDER` 순(상단 Top-24 → Standard → Specialty는 맨 아래 구획 제목 "Specialty & Shapes (23)" 아래).
- **Specialty는 어떤 기본 화면에도 등장하지 않는다.** 검색에서 "heart" 등을 쳤을 때만 결과에 나타남(검색은 전체 대상).

## 1.6 EXACT Top-24 Popular-First 기본 정렬 (6행 × 4장)

| 행 | 순번 | 표시명(EN) | slug | 코드/표준 | Pacdora 근거 | 한 줄 이유 |
|---|---|---|---|---|---|---|
| **1** | 1 | Mailer Box | `mailer-box` | FEFCO 0427 | #2 960,810 | 이커머스 언박싱 표준. Pacdora 0427 전용 툴+200+ 메일러 |
| 1 | 2 | Reverse Tuck End Carton | `tuck-end-carton` | ECMA A20.20.03.01 | #1 1,582,123 | 화장품·영양제·차·의약품 단상자 |
| 1 | 3 | RSC Shipping Box | `rsc-shipping-box` | FEFCO 0201 | #6 277,815 | 세계 최다 제조 발송 박스 |
| 1 | 4 | Straight Tuck End Carton | `straight-tuck-end` | ECMA A20.20.03.03 | #1 | 프리미엄 단상자(앞면 온전) |
| **2** | 5 | Auto-Lock Bottom Box | `auto-lock-bottom` | ECMA A60.20 | #1 crash-lock | 대량 포장·빠른 조립 |
| 2 | 6 | Snap-Lock / 1-2-3 Bottom Box | `snap-lock-bottom` | ECMA A55.20 | #1 / Packly 1-2-3 | 무접착 튼튼 바닥 |
| 2 | 7 | Flip-Top Bakery / Pizza Box | `flip-top-box` | FEFCO 0426 | #7 214,492 | 피자·베이커리 |
| 2 | 8 | Gable Box | `gable-box` | Gable carry box | #3 561,375 | 베이커리·테이크아웃·답례품 |
| **3** | 9 | Two-Piece Lid & Base Box | `two-piece-box` | Telescope | #8 203,438 | 선물·양초·의류 |
| 3 | 10 | Magnetic Book Box | `magnetic-book-box` | Book-style rigid | #4 328,849 | 리지드 1순위 "flip top magnetic gift box" |
| 3 | 11 | Drawer / Matchbox Box | `drawer-box` | Tray + sleeve | #5 296,553 | 쥬얼리·화장품·샘플 키트 |
| 3 | 12 | Sleeve / Slipcase Box | `sleeve-box` | Tube sleeve | #5 | 비누·베이커리·액세서리 슬리브 |
| **4** | 13 | Open-Top Display Tray | `display-tray` | Counter tray | #9 164,752 | 매장 카운터 진열 |
| 4 | 14 | PDQ Counter Display | `pdq-display` | PDQ tray + header | #9 | POS/PQD 매대 |
| 4 | 15 | Gusseted Paper Bag | `paper-bag` | Retail shopping bag | Paper Bag (28종, 홈 상위) | 리테일 쇼핑백 |
| 4 | 16 | Burger Clamshell | `burger-clamshell` | Hinged clamshell | #7 | 버거·패스트푸드 |
| **5** | 17 | Pillow Box | `pillow-box` | ECMA F10.10 | 소형 선물 대표 | 선물·액세서리·파티 |
| 5 | 18 | Tall Cake Carrier | `cake-carrier-tall` | Lock-slot carrier | "Cake box with handle" 홈 대표 | 케이크 테이크아웃 |
| 5 | 19 | Cookie Window Carton | `cookie-window-carton` | Tuck carton + window | "window bakery box" | 베이커리 창문 박스 |
| 5 | 20 | Full-Overlap RSC | `full-overlap-rsc` | FEFCO 0203 | #6 (0201/0203) | 중량물 발송 |
| **6** | 21 | Half-Slotted Carton (HSC) | `hsc-box` | FEFCO 0200 | #6/트레이 | 반슬롯 트레이·완충 |
| 6 | 22 | Rigid Document Mailer | `rigid-envelope` | Rigid envelope | Envelope 홈 상위 | 서류·의류 플랫 발송 |
| 6 | 23 | Euro Hang Box | `euro-hang-box` | Pegboard box | Hanging display box | 페그 진열 화장품·소품 |
| 6 | 24 | Stand-Up Pouch | `stand-up-pouch` | Doyen pouch | Pouch/Bag 상위 | 커피·스낵·보충제 |

- 순번 1–8은 **행 1–2**, 즉 "첫 두 줄"이 위 표 그대로다.
- 로직 순서 근거: Pacdora #1/#2를 1행에, #6 RSC를 3번에 (세계 최다 제조), #3(handle)은 8번 gable, #4(rigid) 10번 magnetic, #5(drawer/sleeve) 11–12, #7 7·16번, #8 9번, #9 13–14번, #10 7번(겸). 홈 피처드 8장 = 순번 1–8.

## 1.7 Tier B(54) · Tier C(23) 전체 slug 목록 (그대로 복사)

**STANDARD (54, 순번 25–78):**
`suitcase-box, fries-scoop, cup-sleeve, noodle-takeout, cake-slice-box, bottle-carrier-4, bottle-carrier-6, vinyl-lp-mailer, book-fold-mailer, triangular-mailer, shoulder-neck-box, hang-card-blister, five-panel-folder, dispenser-box, macaron-sleeve-tray, cupcake-carrier-4, donut-flat-box, sandwich-wedge, egg-carton-6, wine-neck-carrier, beer-can-wrap-4, round-cylinder-tube, coffee-bag-gusset, angled-tuck-box, steep-collar-jar-box, header-bag-card, tear-away-display-box, trapezoid-cosmetic-box, garment-flat-box, corner-crush-mailer, folder-pocket-a4, bin-divider-tote, phone-box-telescope, watch-pillow-box, eyeglasses-case-box, double-lid-mailer, cube-gift-box, frame-window-box, bento-lunch-box, juice-tetra-gable, dropper-serum-box, lipstick-slim-carton, soap-band-belly, blister-pharma-carton, gift-set-duo-tray, shoe-box-hinged, tie-belt-sleeve, business-card-box, envelope-clasp-mailer, pallet-tray-collar, shipping-divider-box, tier-step-display, hang-tab-sleeve, long-carry-mailer`

**SPECIALTY (23, 기본 미노출 · "Specialty & Shapes" 탭 전용):**
`hexagon-box, octagon-box, pentagon-box, heart-box, star-box, pyramid-box, cone-box, bowtie-mailer, petal-top-box, treasure-chest-box, lantern-gable-box, hex-tube-tall, oval-tube-box, tote-box, cd-sleeve, magazine-file-holder, counter-easel-stand, popcorn-box, sushi-boat-tray, hotdog-tray, pizza-slice-tray, ice-cream-cone-holder, octabin-bin`

> 검증: `set(TOP24) ∪ set(STANDARD) ∪ set(SPECIALTY) == set(geo.STRUCTURES)` (24+54+23=101, 중복 0 — 본 감사에서 스크립트로 확인함). 단위 테스트 `tests/test_catalog.py`에 이 불변식과 "첫 8장 = TOP24[:8]"를 추가할 것.

## 1.8 100 템플릿 뷰(`?view=templates`) 정합성 — 별도 수술 필요

**감사에서 발견 (전부 코드 확인):**
- 100개 프리셋이 **단 17개 구조**만 사용: mailer-box 21 · flip-top-box 13 · rsc 9 · two-piece 8 · display-tray 8 · tuck-end 5 · drawer 5 · gable 4 · sleeve 4 · pillow 4 · auto-lock 4 · straight-tuck 3 · snap-lock 3 · hsc 3 · hexagon 2 · octagon 2 · suitcase 2.
- **Top-24 중 10종은 템플릿이 0개**: `magnetic-book-box, pdq-display, paper-bag, burger-clamshell, cake-carrier-tall, cookie-window-carton, full-overlap-rsc, rigid-envelope, euro-hang-box, stand-up-pouch`.
- 라벨/구조 불일치: `burger-clamshell-120`("Burger Clamshell Box 120×120×80mm") → 구조는 `flip-top-box`. `sandwich-box-140`, `cake-box-window-250`, `donut-box-12`, `macaron-6-window`, `sheet-mask-box-160`도 전부 `flip-top-box` (의도된 이전 프리셋이지만 이름이 전용 구조를 약속하는데 실물은 아님).
- 첫 4장이 메일러 4형제 → 첫 줄부터 "똑같은 박스 4개".

**수정안:**
1. 100개를 버리지 말고 **재정렬**: 첫 24장 = Top-24 구조 1:1 대표 프리셋(같은 순서). 부족한 10개는 신규 프리셋 생성:
   - `magnetic-gift-200` (magnetic-book-box 200×150×45, fc350→rigid)
   - `pdq-counter-160` (pdq-display 160×120×220, eflute)
   - `paper-bag-kraft-220` (paper-bag 220×100×300, fc350)
   - `burger-classic-120` (burger-clamshell 120×110×80, fc350) ← 기존 `burger-clamshell-120`을 이 구조로 옮기거나 슬러그 교체
   - `cake-carrier-250` (cake-carrier-tall 250×250×150, eflute)
   - `cookie-window-110` (cookie-window-carton 110×80×60, fc350)
   - `rsc-full-overlap-400` (full-overlap-rsc 400×300×250, bflute)
   - `rigid-mailer-a4` (rigid-envelope 320×240×20, bflute)
   - `euro-hang-60` (euro-hang-box 60×40×120, fc350)
   - `stand-up-pouch-150` (stand-up-pouch 150×90+40, kraft laminate)
2. 나머지 76장은 **구조 라운드로빈**(같은 구조가 연속 3장 이상 나오지 않게) — 예: 남은 메일러 변형은 4장씩 간격 배치.
3. 카드 코드 표기: 프리셋 카드에 상위 구조명의 FEFCO 코드를 그대로 두되, "호환 구조: flip-top-box"처럼 구조 실체를 별도 표기하지 말고 **가능한 한 전용 구조로 교체**(위 5건은 새 구조에서 파라미터로 생성).
4. `presets|length` 100 유지(카운트 문구·SEO 보존). 정렬만 바꾸는 것이므로 URL/슬러그 변경 최소.

---

# Part B — 2D/3D 정확도·접힘 감사

## 2.1 현재 렌더러 팩트시트 (코드·측정값)

| 항목 | 카탈로그 썸네일 (서버) | 생성기 라이브 뷰어 |
|---|---|---|
| 구현 | `dieline/thumbs.py` — Python SVG 문자열 | `static/js/three-lite.js` — **Canvas 2D** (`getContext('2d')`), 121 KB |
| 렌더 방식 | 면 단위 polygon, 페인터 정렬 (`_plane_order`), **단색 램버트** `_shade()` (L196): `sh = 0.5 + 0.5·max(0, N·L)` → clamp 0.46–1.06, 기본색 항상 `(196,152,108)` | 면 단위 polygon, painter's algorithm (`_sortDrawList` L1313: 평면 앞뒤 위상정렬, >160면은 centroid 정렬로 폴백), **면 단위 단색 램버트** `LP.base + LP.gain·N·L` (`draw()` L2184, 셰이드 L2245–2251, 범위 0.20–1.14), 1 px `rgba(20,26,30,.20)` 외곽선 |
| 조명 | 고정광 `(-0.38,-0.52,0.76)` 하나 | 3 프리셋(`LIGHTING` L24: softbox/dramatic/topflatlay) — 방향광 1개, 앰비언트 상수 |
| 그림자 | `_shadow_ellipse` — 박스 전체 바운딩에 radial gradient 타원 1개 | 박스 바닥면 평면에 radial gradient 타원 3겹 (`draw()` L2331–2410). **면 간 cast shadow/AO 없음** |
| 두께 | 없음 (0) | `tVis = max(0.45, boardT)` 슬랩 후처리 (`_drawSlabEdges` L1573) — 실제 지오메트리 extrude 아님, `lift`/`nudge`(L1076–1101)로 z-fight 회피 |
| 크리즈 | 없음 | `_drawCreaseShade` (L1531) 선 1줄 AO+그루브 |
| 재질 | 없음 (크라프트 1색) | `_textureTile` (L677) 128 px 절차 타일 1종, gloss/foil은 면 하이라이트 식 (`spec` L2293–2302) + 반투명 오버레이 |
| 창문 | `WINDOW_FILL` 반투명 도형 | acetate 필름 알파 오버레이 (L2549) — 굴절/반사 없음 |
| 카메라 | `_projector` 고정 yaw −0.72 rad(−41.2°) · pitch 0.52 rad(29.8°), 박스별 fit | `_camera` (L1106): `D = R·4.2 + halfZ` → **약 13° 망원 렌즈** 시점. 프리셋 7개(iso/front/back/top/side/reset/auto), 자동 fit |
| 해상도 | 360×270 (`thumb3d`), 264×168 (`thumb`) SVG | 캔버스 CSS 크기 × `min(2, devicePixelRatio)` (L853) |
| 페이로드 | 101개 `thumb3d` 합계 **369 KB SVG**, 콜드 생성 0.5 s (lru_cache 256) | 121 KB JS (gzip 전) |
| WebGL/Three | **없음** | **없음** — CSP `script-src 'self' 'unsafe-inline' https://cdn.paddle.com`이라 외부 CDN Three 불가(자체 호스팅은 가능) |

공개 근거(Pacdora): WebGL 실시간 렌더러 + V-Ray 오프라인 렌더, 재질 파라미터 diffuse/transmission/clearcoat/metalness/roughness/IOR/**normal map**, 환경광(`lightIntensity`), 그림자+바닥(`useShadow`), 재질 템플릿(`getMaterialTemplates`), 접기 슬라이더. Packly: 업로드 PDF를 3D 목업으로(금·은박/바니시 표시). 즉 **경쟁사의 3D는 PBR 렌더 파이프라인이고, 우리는 2D 캔버스 낙서에 가깝다.**

## 2.2 왜 Pacdora보다 "납작"한가 — 기술 원인 10가지

| # | 눈에 보이는 증상 | 근본 원인 | 코드 근거 | 해결 |
|---|---|---|---|---|
| 1 | 모든 면이 똑같은 갈색, 입체감이 각도 차이뿐 | 단색 베이스 + 램버트 범위 압축(0.42–1.08) + 앰비언트 상수. 환경광(IBL)·반사·러프니스 변화 없음 | `three-lite.js` L24–28, L2245–2251; `thumbs.py` L196–204 | PBR: IBL(RoomEnvironment) + MeshStandard/Physical, roughness/clearcoat/normal |
| 2 | 닫힌 박스가 공중에 뜬 것처럼 보임(뚜껑→바닥 접촉 그림자 없음) | 접힌 부분 간 cast shadow/AO 없음. 바닥 그림자는 bbox 기반 radial 타원뿐 | `draw()` L2331–2410 | DirectionalLight shadow map + ContactShadow + crease AO(기존 유지) |
| 3 | 이상한 겹침·뚫림이 간헐적 | 페인터 알고리즘(평면 위상정렬, 사이클 폴백 centroid). 교차·근접 평면은 순서 오류 가능 | `_sortDrawList` L1313–1389 | WebGL depth buffer(z-buffer) — 정렬 문제 원천 제거 |
| 4 | 만화/카툰 느낌 | 모든 면에 1 px 어두운 외곽선(`rgba(20,26,30,.20)`) + 1 px slab 가장자리. 실제 종이는 밝은 크리즈 하이라이트 | `draw()` L2527–2540 | 외곽선 제거(또는 0.5 px, alpha 0.08), EdgeGeometry 실루엣만, 크리즈 하이라이트+그루브 AO |
| 5 | 두께가 "얹어놓은" 느낌, 미세 어긋남 | 두께가 지오메트리 extrude가 아니라 후처리 폴리곤 + `lift`/`nudge` (최대 0.75 mm) | `_drawSlabEdges` L1573, `_buildPolys` L1076–1101 | ExtrudeGeometry(depth=t, bevel 0.25–0.4 mm) 또는 BoxGeometry panels |
| 6 | 종이 재질 차이 없음(크라프트/화이트/코팅/골판지 구분 안 됨) | 텍스처 1종(128 px), 보드 패밀리별 색·거칠기·골 방향·플루트 표현 없음. 썸네일은 아예 단색 | `_textureTile` L677; `thumbs.py` `base=(196,152,108)` 하드코딩 | 재질 라이브러리: kraft(섬유 noise), white SBS, coated(clearcoat), corrugated(플루트 단면), black; roughness/normal map |
| 7 | 창문이 회색 판때기, 포일이 회색 | 알파 오버레이 + 면 단위 spec. 굴절·반사·금속 반사 없음 | L2549–2575, L2293–2302 | MeshPhysicalMaterial transmission/IOR(창), metalness=1(포일), envMapReflection |
| 8 | 모든 썸네일이 같은 각도·같은 구도, 박스 비율이 안 읽힘 | 카메라 yaw/pitch 1조 고정 + 박스 바운딩 풀-필 | `thumbs.py::_projector` L174; `_camera` L1106 | 구조별 추천 카메라(예: 정육면체는 3/4, 긴 박스는 더 낮은 pitch), 히어로(썸네일)+디테일(생성기) 분리, fov 26–30° |
| 9 | 썸네일이 "스키매틱" — 두께·크리즈·겹침이 전혀 없음 | 서버 SVG에 slab/crease/재질 미구현 | `_folded_svg` L275–334 | 오프라인 PBR 프리렌더 → WebP(§2.4) |
| 10 | 배경·그림자·카드가 한 덩어리로 밋밋 | 썸네일 배경이 radial 그라디언트, 카드면과 색이 붙음; 그림자 alpha 0.30 고정 | `_svg_3d_shell` L403–423 | Studio 카드형 배경(#fbf8f1→#ece3d2 하단), 바닥 접촉 그림자 0.22, 카드 테두리와 대비 |

**정리:** Pacdora와의 차이는 "스타일"이 아니라 **렌더러 세대 차이(2D Canvas/SVG vs WebGL PBR)**다. three-lite.js를 더 깎는 것은 한계 효용이 급감한다.

## 2.3 "접힘이 이상하다"의 구조적 원인 — 렌더러 이전에 기하/안무 문제

1. **접힘 안무(fold choreography)가 101개 중 단 1개에만 있다.** 스크립트로 전 구조를 빌드해 확인: `fold_s/fold_e`(스태거드 힌지 창)를 가진 구조는 `long-carry-mailer` **1/101**. 나머지 100개는 모든 힌지가 `s = fold`로 **동시에 선형 회전**한다(`_rawPoint` L1011–1022). → 뚜껑·텍 플랩·더스트 플랩이 50% 구간에서 벽을 뚫고 지나간다(페인터 정렬이 가려줄 뿐). **이것이 "접힘이 이상하다"의 1번 원인.**
   - 해결: 모든 구조 빌더에 기본 순서 창을 자동 부여 — (a) 더스트 플랩/사이드 플랩 0.00–0.35, (b) 벽 0.10–0.55, (c) 뚜껑 0.45–0.80, (d) 텍/잠금 플랩 0.78–1.00. 기존 `fold_s/fold_e` 메커니즘 그대로 사용(모델 JSON에 실림, three-lite 이미 지원 L1014–1018). `geometry.py`에서 `hinge` 생성 시 `role` 기반 Windows 기본값.
2. **fold 0%가 "책상에 놓인 전개도"가 아니라 허공에 기울어진 판때기**다. `before-after-mailer-window.png`의 BEFORE처럼 0%에서도 아이소 평면에 떠 있고 큰 타원 그림자가 밑에 깔린다.
   - 해결: 0–8% 구간은 평면(탑뷰에 가까운)으로 누워 있다가 일어서는 크로스페이드/스텝(관형 구조의 `_toWorld` 6% 스냅 L1034–1041을 전 구조로 확대). 또는 0%는 "평면도 카메라 → 5%부터 아이소".
3. **관형(tube) 구조는 6%에서 갑자기 일어선다** (`_toWorld` L1034: `u = clamp(s/0.06)`). 첫 프레임에 판이 튀는 느낌.
4. **z-정렬을 `lift`/`nudge` 오프셋으로 때운다** — 겹벽/플랩이 겹칠 때 최대 0.75 mm 밀어냄(L1080–1090). 두께 슬랩은 후처리라 접힘 각도가 바뀌면 슬랩 방향이 미세하게 어긋난다.
5. **`_toWorld` 자동 정위(프리젠테이션 변환)** — 바닥을 z=0으로, 프린트 앞면을 −y로. 대부분 잘 작동하지만 테이퍼 구조는 `tiltX`로 따로 보정(L1024–1033). 새 구조 추가 시마다 여기서 뽀글이 발생.
6. **2D 전개도가 "CAD"가 아니라 "크라프트 채색도"다.** 생성기 2D 탭은 갈색 패널 채움 + 격자 배경 + 얇은 빨간 컷선. 실제 공장/디자이너가 기대하는 것은 흰 바탕에 **컷=실선 빨강 / 크리즈=점선 파랑 / 치수선** (Pacdora·Packly 모두 라인 도면). → "전개도가 아마추어같다"는 인상의 절반.
   - 해결: 2D 탭 상단에 `CAD 도면`(기본) / `크라프트 프리뷰` 토글. SVG는 이미 레이어 분리(cut/fold/bleed/perf)이므로 CSS 클래스로 채움만 끄면 됨.

## 2.4 Three.js PBR 전환 판정 — **조건부 YES (최고 ROI)**

**판정:** 3D "때깔"의 단일 최고 ROI 업그레이드는 **맞다.** 단 두 가지 조건을 붙인다.
- **(조건 1) 썸네일까지 같은 파이프라인으로.** 첫인상은 `/dielines` 썸네일이고 지금 그건 서버 SVG다. 오프라인에서 Three.js(Playwright headless Chromium)로 101 구조 + 24 템플릿을 **WebP 720×540@2x**로 굽는다. 런타임 리스크 0, 되돌리기 쉬움, 즉시 "때깔" 점프.
- **(조건 2) 라이브 뷰어는 플래그 + 기존 폴백.** `three-lite.js`를 지우지 말고 `PDFold` 공개 API를 그대로 구현한 `fold-pbr.js`를 추가, WebGL2 미지원/생성 실패 시 기존 캔버스로 폴백.

### 구현 스펙 (그대로 착수 가능)

1. **의존성/보안**
   - `static/js/vendor/three.module.min.js` (r170+ MIT, 약 600 KB min / ~150 KB gz) + `static/js/vendor/RoomEnvironment.js`(또는 내장 PMREM용 절차 환경) 자체 호스팅. CSP `script-src 'self'` 그대로 동작. `<script type="module">` 로 로드.
   - 빌드 스텝 없음(파일 vendoring만). 라이선스 표기 `THIRD_PARTY_NOTICES.md`.
2. **API 호환 (generator.js가 호출하는 `window.PDFold` 표면 유지)** — `new PDFold.FoldView(canvas)`, `setModel/setFold/setCamera/setPreset/setStudio/setBoard/setMaterial/setFinish/setArtwork/setPanelDesign/setAccent/setLabel/setCarryHandle/setInsertHint/setShowInsertHint/setZoom/zoomBy/setAutoSpin/toggleAutoSpin/animateFold/toPNG/toMockupSheet…` (`generator.js`에서 `PDFold.` 호출부 grep 후 전수 목록화 — 156 KB 파일).
3. **렌더러 설정**
   - `WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true })` (PNG 저장 위해). `outputColorSpace = SRGBColorSpace`, `toneMapping = ACESFilmicToneMapping`, `toneMappingExposure = 1.05`.
   - `pixelRatio = Math.min(2, devicePixelRatio)`; 렌더 온디맨드(더티 플래그) — 상시 rAF 금지. 그림자맵은 fold/카메라 변경 시만 갱신.
   - 씬: `PMREMGenerator.fromScene(new RoomEnvironment(), 0.04)` 환경맵(강도 0.55–0.9, 스튜디오 프리셋별) + `DirectionalLight`(castShadow, `PCFSoftShadowMap`, mapSize 2048, shadow.radius 4, bias −0.0005) + 약한 `HemisphereLight`. 바닥 `ShadowMaterial({opacity: 0.16})` + 접촉 그림자 디스크(radial alpha texture)로 기존 스튜디오 프리셋 5종 매핑.
4. **지오메트리 (기존 모델 JSON 그대로 소비)**
   - `model.faces` 각각 `THREE.Shape`(poly) + holes → `ShapeGeometry` → `ExtrudeGeometry({depth: tVis, bevelEnabled: true, bevelSize: 0.35, bevelThickness: 0.35, bevelSegments: 1})`. `tVis`: 리지드 1.5–3.0, FC 0.45–0.55, E 1.5, B 3.0, C 4.0, BC 6.0.
   - 힌지 트리: 부모 face를 `Object3D`로 두고 자식 hinge를 `Group`으로 — `hinge.a/b` 축 회전. `fold_s/fold_e` 창은 `_rawPoint`와 동일 수식.
   - 컷아웃은 Shape holes (정확한 구멍), 창문은 별도 `MeshPhysicalMaterial({transparent: true, opacity: 0.18, roughness: 0.05, transmission: 0.85, ior: 1.49, clearcoat: 1})` 판.
   - 캐리 핸들(롱 캐리/게이블 플라스틱)·인서트 힌트는 기존 절차 지오메트리 포팅.
5. **재질/Maps**
   - 크라프트: `MeshStandardMaterial({color: #b98a5a, roughness: 0.86, metalness: 0})` + 절차 `map`(섬유 노이즈 256²), `roughnessMap`(0.75–1.0), `normalMap`(노이즈, normalScale 0.15).
   - 화이트 SBS: color #f1ece2, roughness 0.72. 코팅: `MeshPhysicalMaterial clearcoat 0.4, clearcoatRoughness 0.25`. 골판지: 면은 크라프트, **컷 단면 재질**에 플루트 스트라이프 텍스처(64×16 캔버스) — Extrude의 side material 그룹.
   - 포일: metalness 1, roughness 0.22, envMapIntensity 1.3. 스팟 UV: clearcoat 1.0 + roughness 0.05 마스크.
   - 아트워크 랩: 기존 `_drawArtworkFace`의 면-바탕 캔버스 텍스처 매핑 로직을 그대로 CanvasTexture로 전환(면당 512–1024 px).
6. **카메라**: `PerspectiveCamera(fov 28)`; 기존 yaw/pitch 프리셋 유지하되 거리 자동 fit(바운딩 스피어 r → `d = r / sin(fov/2) · 1.12`). 썸네일용 카메라는 구조별 `thumb_camera` 메타(없으면 iso).
7. **오프라인 썸네일 파이프라인**
   - `scripts/render_thumbs_pbr.py`(Playwright sync, chromium headless): 로컬 Flask 테스트 서버 기동 → 하네스 페이지(1080×810 DPR2)에서 `PDFold`로 각 구조 로드 → `toPNG` → Pillow로 WebP q85 리사이즈(720×540) → `static/thumbs/pbr3d/<slug>.webp` 와 `static/thumbs/pbr3d/p/<preset>.webp`. 카드 `<img srcset>` 1x/2x, `width=360 height=270`.
   - 101+24장 예상 용량 2–4 MB(지연 로딩), 빌드 시간 수 분. 기존 SVG 엔드포인트 `/thumb3d/<slug>.svg`는 폴백/OG용 유지.
8. **검증**: 기존 Playwright 스위트(`e2e_3d_realism` 40, `e2e_cutout_fold` 63, `e2e_download_integrity` 43, `e2e_3d_grid` 21)가 API 호환만으로 통과해야 함. + 신규 `tests/e2e_pbr_parity.py`: fold 0/50/100 스크린샷 101종 contact sheet.
9. **비용/리스크**: 라이브 PBR 2–3일(패리티 포함) + 썸네일 파이프라인 1일. iOS Safari WebGL2 메모리(캔버스 1개, 텍스처 ≤1024), 번들 ~150 KB gz, `preserveDrawingBuffer` 메모리. 폴백: `try { pbr = new PBR(...) } catch { use ThreeLite }`.

### Plan B (PBR 안 하기로 하면): Canvas/SVG 업그레이드로 50% 효과
- 썸네일: 면 그라디언트(위→아래 8% 밝기 변화), 접힘선 하이라이트 1 px, 두께 엣지 2 px, 크리즈/겹침, 바닥 접촉 그림자, 구조별 카메라 2종, 재질별 팔레트(카테고리별 크라프트/화이트/코팅).
- 라이브: cast shadow 근사(면별 반투명 그림자 폴리곤), 외곽선 제거, `fold_s/e` 안무 전 구조 적용.
- 공수 1–1.5일. **하지만 "Pacdora급"은 아니다** — 이건 임시방편으로만 제안.

---

# Part C — UI & 첫인상 폴리싱 플랜

## 3.1 영어 홈 (`templates/index.html`)

**가차 없는 현재 비평:**
- 히어로 좌측은 "Your product shouldn't pay for empty air."(DIM 무게 절감) — Packaging **도면·3D 생성기**가 아니라 계산기 브랜드다. 우측은 `_calculator.html` 폼. **박스 이미지 0개.** 반면 `/ko` 히어로는 3D 메일러 렌더 + 3개 미니 카드로 제품을 즉시 보여준다(`ko-desktop-hero.png`). 같은 서비스의 두 언어 버전 중 영어가 더 나쁘다.
- "101 genuinely distinct parametric box structures — the complete collection" 같은 방어적 문구가 히어로에 2줄. "완전 컬렉션"은 사용자에게 의미 없는 개발자 자랑.
- 히어로 CTA 2개 모두 "계산기" 또는 "목록으로" — 3D 도면 만들기로 바로 가는 주 CTA가 눈에 안 띔.
- 섹션 "How it works" 3스텝 → "101 structures" 섹션에서 101장 전부 렌더(무거움, 첫인상 산만).
- trust strip 숫자 5개($0/$5/$7/divisor) — 가격 반복.

**수정안 (Phase 1):**
1. **`/ko` 히어로 블록을 영어 홈에 이식**: 우측 큰 PBR 히어로 카드(메일러 박스 3D + "Fold · Spin · Export") + 미니 3장(탑8에서 mailer / rsc / tuck-end), 좌측 H1을 제품 중심으로: 1안 "Box dielines that fold in 3D — parametric, print-ready." 2안(현행 유지 시) 부제로 DIM 계산기 강조 이동. DIM 계산기는 히어로 아래 독립 섹션(`#dim-calculator`)으로. (문구 최종 결정은 메인 에이전트/사용자.)
2. 히어로 불릿에서 "101 ... complete collection" 삭제 → "24 best-selling structures ready to customize · 101 total" 식.
3. 히어로 아래 **"Best-selling box structures" 8장**(Top-8) 가로 그리드(4×2) → "All 101 structures →". 기존 101장 그리드 삭제.
4. 섹션 순서: Hero(3D) → Best 8 → How it works(도면→치수→3D→내보내기 4스텝, 스크린샷 포함) → DIM 계산기 → Pricing → FAQ/Footer.

## 3.2 `/dielines`

**현재 비평 (스크린샷 실측):**
- 1280×800에서 그리드 첫 카드가 **y≈580–630** (3D Grid/2D+3D). 상단 60%가 문장. 모바일 390에선 페이지 헤드가 **화면 2.5개**를 먹는다(`03c-mobile-390-3d-grid-food.png`).
- H1 "Box dieline structures — 101 genuinely different silhouettes, parametric & 3D preview"가 3줄. lede 5줄. "One card = one unmistakably different structure… No size-variation padding" — 내부 사정 방어.
- 탭 순서: All 101이 맨 앞 + 카테고리 7개(영업 분류). "Gifting & Events 24"처럼 수요와 무관한 큰 버킷.
- 3D Grid 카드: 같은 갈색·같은 각도 101장. 카드 정보는 카테고리+이름만이라 3D 그리드에선 코드(FEFCO)도 안 보임.
- 2D+3D 카드: 왼쪽 2D(빨강/파랑 선), 오른쪽 3D 약 90 px — 3D가 너무 작아 "때깔"이 안 산다.
- 3D Grid에서 카테고리 필터 시 "N of 101 structures shown" 문구만 나오고 정렬은 그대로.
- 카탈로그 상단 문구 "101 distinct box structures · All 101 unique silhouettes"가 두 번 반복.

**수정안:**
1. **페이지 헤드 축소**: H1 1줄("24 best-selling box structures"), lede 1줄, SEO 롱문단은 `<details>` "About our box structures" 로 그리드 **아래** 또는 접기. `page-head { padding: 22px 0 8px }` (현재 40/18).
2. **툴바 1줄 sticky**: `[Best Sellers 24] [All 101] [Specialty & Shapes 23]` 세그먼트 + 검색 + 뷰 토글. 카테고리 칩은 그 아래 한 줄 가로 스크롤(모바일). 기본 = Best Sellers.
3. **카드 v2**: 썸네일 4:3(360×270)에서 3D가 카드의 100%를 차지(2D+3D는 토글). 카드 메타: 이름(17–18 px, 1줄 말줄임) + 코드 pill(FEFCO/ECMA) + 카테고리(소문자 eyebrow) — `.struct-uses`/`.struct-sub`/`.struct-foot`는 그리드에서 제거(툴팁/상세로). 카드 hover: 3D 자동 살짝 회전(선택) + "Open generator →".
4. **재질 다양화(썸네일)**: 카테고리별 기본 재질 — E-commerce/Shipping = 크라프트 골판지(B/E 플루트 단면 보임), Cosmetics = 화이트 SBS + 인쇄 띠 1개(옅은 컬러), Food = 크라프트/화이트, Gifting/Rigid = 매트 컬러(네이비/크림). 같은 갈색 101장 → 컬러 그리드.
5. **Specialty & Shapes 탭**은 맨 끝(그리고 `data-cat`이 아닌 별도 tier 필터). 탭 라벨에 "Novelty" 부제.
6. 모바일: 검색+세그먼트 1줄, 카테고리 가로 스크롤, 그리드 2열 상단부터.

## 3.3 생성기 `/dieline/<slug>`

**현재 비평 (`02b-tie-belt-sleeve-generator-3d-100.png`, `05-template-generator-2d.png`, `v3-mobile-390-generator-top.png`):**
- 기본 탭이 **2D Dieline**. 3D를 보려면 탭 클릭 → 그 다음 4줄 컨트롤(카메라 7버튼 + 줌/저장 4개, backdrop/lighting/material 3 select, 힌트문) → **캔버스가 접힘선 아래로 내려감**. 1280×800에서 3D 캔버스 상단이 y≈475–510, 하단 잘림.
- 좌측 사이드바 최상단이 **"MY PROJECTS · SAVED ON THIS DEVICE 0 saved"** (localStorage 빈 목록) — 매번 첫 화면에 빈 박스. 그 다음 Structure, Dimensions, Board, Bleed, Presets, Structure Options.
- "TRY A MOCKUP EXAMPLE:" 칩 4개가 스테이지 바로 위 2행(모바일 2줄) — 캔버스를 밀어내는 주범.
- 카메라 프리셋 7버튼(Auto/Iso/Front/Back/Top/Side/Reset) + 줌 −/%/+ + Save 3D PNG + Mockup Sheet = 한 줄에 11개 타깃.
- 스튜디오 선택 3개(Backdrop/Lighting/Material)를 "공장 스튜디오"처럼 상시 노출 — 일반 사용자에겐 개발자용 컨트롤.
- 2D 탭: 갈색 채움+격자 (CAD 아님).
- 모바일: 상단 DEMO 배너(데모 모드에서만; 프로덕션은 Paddle 연결 시 사라짐 — 데모 전용 문제로 보임), H1+설명+탭+Pills가 첫 1.5화면.
- 구조 선택 모달(`#structurePicker`, 101장 갈색 카드): 이미지·검색은 좋지만 정렬이 레지스트리 순(위에서부터 paper bag, tote, pyramid, pouch...)이고 썸네일이 갈색 벽돌.

**수정안 (Phase 1, 코드량 적음):**
1. **기본 탭 = 3D Fold Preview** (2D 썸네일은 버튼 옆 미리보기/토글). 마지막 선택은 localStorage 기억.
2. **스테이지 레이아웃**: `.gen-stage` 안에서 탭 → **캔버스 먼저** → 컨트롤. 캔버스 `min-height: 480px`(모바일 340), `position: sticky; top: 72px`(데스크톱). `example-strip`은 3D 툴바의 "Examples ▾" 드롭다운으로 이동.
3. **스튜디오 컨트롤 접기**: `Backdrop/Lighting/Material` 3 select를 "Studio ▾" 팝오버로; 카메라 프리셋은 Auto/Iso/Front/Top만 노출하고 나머지는 "More ▾". Save PNG는 1차 버튼(우측 상단)으로.
4. **사이드바 재배치**: Structure → Dimensions → Board → (옵션) → Presets → Structure Options 맨 아래; My Projects(저장/불러오기/백업)는 헤더 우측 아이콘/접이식. `Bleed`는 "Advanced" 접기.
5. **2D CAD 뷰 기본**: 흰 종이, 컷=진한 빨강 실선 0.6 px, 크리즈=파랑 점선, 치수/패널 라벨, 격자 제거(옵션). "Kraft preview" 토글.
6. **구조 선택 모달**: Best Sellers 우선 정렬, Specialty 접기, PBR 썸네일.

## 3.4 디자인 시스템 소소한 수정
- 토큰 유지(`--paper #f6f2e9`, `--ink #1b2a33`, `--kraft #b07a48`). 굵은 제목은 잘 작동.
- 카드 그림자 강화(`--shadow` 유지 + hover translateY는 유지), 라운드 14→16, 썸네일 배경 스튜디오 그라디언트.
- 필 pill 색: 초록 "Free preview" / 노랑 "DEMO" 배너는 데모 전용이므로 프로덕션 스크린샷에서는 제외해 홍보물에서 헷갈리지 않게.
- 타이포: h1 자간 −0.02em 유지, lede 17 px → 18 px.

## 3.5 3-Phase v2 로드맵 (우선순위·파일·수용 기준)

### Phase 1 — "첫인상 반전" (1주, 리스크 최소, 지금 바로 착수)
| ID | 작업 | 파일 | 공수 | 수용 기준 |
|---|---|---|---|---|
| P1-1 | `popularity.py`(§1.5) + `_structures_public` 정렬/tier + `/dielines` 기본 Best-Sellers 24 + Specialty 탭 + 홈 Best-8 + `/ko` 피처드 교체 | `dieline/popularity.py`(new) `app.py` `templates/_catalog.html` `catalog.html` `_structures.html` `index.html` | 0.5–1d | 1280×800에서 `/dielines` 첫 화면에 Top-8 카드 노출; `set(Top24+Standard+Specialty)==101` 테스트; Specialty 기본 미노출 |
| P1-2 | 템플릿 뷰 재정렬 + 누락 10개 프리셋 + `burger-clamshell-120` 구조 수정 + 라운드로빈 | `dieline/catalog_presets.py` `templates/_catalog.html` | 0.5–1d | 첫 24장 = Top-24 1:1; 같은 구조 연속 ≤2; 프리셋 테스트 갱신 |
| P1-3 | **Three.js PBR 오프라인 썸네일 파이프라인** + 101 구조/24 템플릿 WebP 프리렌더 + `srcset` 적용(실패 시 기존 SVG) | `static/js/fold-pbr.js`(new) `scripts/render_thumbs_pbr.py`(new) `dieline/thumbs.py`(경로 helper) `templates/_catalog.html` | 1.5–2d | 101장 WebP 생성; 카드에서 3D가 카드 면적 100%(3D Grid); 갈색 단색 → 재질·그림자·두께 표현 |
| P1-4 | 영어 홈 히어로 `/ko`식 3D 카드 이식 + SEO 문단 아래로 + Best-8 섹션 | `templates/index.html` `static/css/app.css` | 0.5d | 히어로 우측 3D 박스 렌더; `/dielines` 첫 카드 y<300 |
| P1-5 | 생성기 첫 화면 정리: 기본 3D 탭·캔버스 상단·Examples/Studio 접기·사이드바 재배치 | `templates/generator.html` `static/css/app.css` `static/js/generator.js`(tab init) | 0.5–1d | 1280×800에서 3D 캔버스 60% 이상 노출; 모바일 첫 화면에 캔버스 진입 |
| P1-6 | 접힘 안무 창 전 구조 자동 부여(더스트→벽→뚜껑→텍) | `dieline/geometry.py`(힌지 생성부) | 1d | fold 25/50/75% 스냅샷에서 벽 뚫림 0; `long-carry-mailer` 기존 유지 |

### Phase 2 — "Top 20을 CAD급으로 + 라이브 PBR" (2–3주)
| ID | 작업 | 공수 |
|---|---|---|
| P2-1 | 라이브 `fold-pbr.js`(§2.4 스펙) 플래그 전환 → 기본, `three-lite.js` 폴백 유지. `PDFold` API 전수 패리티 | 2–3d |
| P2-2 | Top-24 구조 CAD급 보정: §1.4 8건(0426 self-lock, 0300 lid 모드, drawer 노치/리본, magnetic rigid, paper-bag 핸들, gable bottom, pillow 버튼홀, display-tray SRP) + 락 슬릿/글루탭 재검 | 2d |
| P2-3 | 2D CAD 뷰 기본(흰 종이/빨강 컷/파랑 크리즈/치수선) + Kraft 프리뷰 토글 | 1d |
| P2-4 | PBR 재질/피니시/아트워크 랩/창문/캐리핸들/목업 시트 패리티 | 1d |
| P2-5 | 101 구조 × fold 0/50/100 contact sheet QA + 기존 e2e 전부 녹색 + `e2e_pbr_parity` | 1d |

### Phase 3 — "없는 실수요 구조 추가" (3–5주, 우선순위 순)
1. N1 FEFCO 0215 Tuck-Top Mailer (snap/auto bottom)
2. N2 FEFCO 0217/0222 Carry Box w/ top handle
3. N3 FEFCO 0426 self-locking tray + hinged lid (업그레이드 + 신규)
4. N4 FEFCO 0300 Full Telescope (업그레이드)
5. N5 Roll-End Mailer 변형(buttonhole/hook/adhesive strip)
6. N6 Rigid Two-Piece Neck Box (+`rigid` 보드 패밀리 도입)
7. N7 Rigid Double-Door Gift Box
8. N8 Rigid Drawer/Sleeve + 리본 (drawer-box 확장 포함)
9. N9 Rope/Ribbon Bag + Flat-Top Boutique Bag
10. N10 Paper Cup Carrier (2/4)
11. N11 FEFCO 0202 OSC + 0211/0212
12. N12 FEFCO 0431/0432 Self-Lock Produce Tray
13. N13 FEFCO 0840 Floor Display (FSDU)
14. N14 Hanging Display Window Box / Hanging 1-2-3
15. N15 Stand-Up Pouch family (window / flat-bottom / 3-side seal)

각 항목마다: 빌더 + `STRUCTURES` 메타(이름·코드·카테고리·기본 L×W×H·보드·옵션·formulas) + 단위 테스트 + `catalog_presets` 1개 이상 + PBR 썸네일 + (수요 높은 것은 Top-24 편입 검토). 새 구조는 101→116+로 늘지만 **기본 화면은 Top-24 그대로** 두고 카탈로그 "All"에만 추가.

---

## 4. 근거·미검증·열린 결정

### 인용 출처
- Pacdora 보도자료(1,010만 프로젝트 스타일 순위, 2026-07-09): https://www.accessnewswire.com/newsroom/en/paper-and-packaging/pacdora-data-the-worlds-most-manufactured-box-doesnt-crack-the-top-3-in-packagi-1188793
- Pacdora `/dielines`·카테고리 페이지(2026-12 조회): https://www.pacdora.com/dielines , /dielines/mailer-box-dielines (200+), /dielines/tuck-end-box-dielines (285), /dielines/folding-box-dielines (434), /dielines/rigid-box-dielines (55), /dielines/paper-bag-dielines (28), /dielines/display-box-dielines , /dielines/gift-box-dielines (500+), /dielines/fefco-box-templates (116), /tools/fefco-0427 , /tools/fefco-0426 , /resource/fefco-box-styles
- Pacdora 3D 기술: https://www.pacdora.com/introduction-to-pacdora-3d-rendering-technology , API 문서 https://api.pacdora.com/generated/markdown/en/editor/preview-3d.md
- Packly 제품군: https://www.pack.ly/en/products , https://landing.pack.ly/en/categories , https://www.pack.ly/en/online-3d-packaging-mockup-service
- FEFCO 표준 목록(교차 확인): https://www.pacdora.com/resource/fefco-box-styles , https://boxlab.io/catalog/corrugated , https://packdroid.com/templates/fefco
- 로컬 스크린샷: `downloads/parceldie-3d-grid-toggle-2026-12-24/01-desktop-3d-grid-top.png`, `04-desktop-2d-3d-default.png`, `06b-desktop-3d-grid-food.png`, `03c-mobile-390-3d-grid-food.png`; `downloads/parceldie-catalog-100-2026-12-24/05-template-generator-2d.png`, `06-template-generator-3d.png`; `downloads/parceldie-3d-realism-2026-12-24/before-after-mailer-window.png`, `lcm-open-half-closed.png`; `downloads/parceldie-5panel-cad-2026-12-24/after-5panel-3d-fold-sequence.png`; `downloads/parceldie-watermark-2026-12-25/after-3d-desktop.png`; `downloads/parceldie-ko-seo-2026-12-24/ko-desktop-hero.png`; `downloads/parceldie-launch-2026-12-24/parceldie-com-live-home.png`; `downloads/parceldie-visual-picker-2026-12-24/02-desktop-picker-open.png`; `downloads/dieline-mvp-verify/v3-mobile-390-generator-top.png`
- 코드 라인 참조(2026-12-25 현재 HEAD `bb163ff`): `dieline/geometry.py:48` CATEGORIES, `:61` STRUCTURES, `:390` STRUCTURE_ORDER, `:958` structure_options, `:975` cutout_options; `app.py:187` `_structures_public`, `:322` home, `:337` KO_FEATURED, `:385` catalog; `dieline/thumbs.py:196` `_shade`, `:275` `_folded_svg`, `:403` `_svg_3d_shell`, `:425` `thumb3d_svg`; `static/js/three-lite.js:24` LIGHTING, `:1011-1022` `_rawPoint` fold windows, `:1034` tube stand-up, `:1076` `_buildPolys`, `:1106` `_camera`, `:1313` `_sortDrawList`, `:1531` `_drawCreaseShade`, `:1573` `_drawSlabEdges`, `:2184` `draw`, `:2245-2251` shade, `:2331-2410` ground shadow, `:2549` acetate; `templates/generator.html:441-540` stage/cam/studio/canvas, `:755` structure picker; `static/js/catalog.js`.

### 이 감사에서 스크립트로 직접 확인한 사실
- `len(geo.STRUCTURES) == 101`; 카테고리 수: food 26 / gift 24 / ecommerce 12 / beauty 12 / display 11 / shipping 9 / apparel 7. (스크린샷 3d-grid의 "Shipping & Heavy-Duty 0"은 **구버전 스크린샷**이고 현재 렌더는 9 — 버그 아님.)
- 스태거드 폴드 창 보유 구조: **1 / 101** (`long-carry-mailer` 12개 힌지).
- 100 프리셋 사용 구조: **17 / 101**; 프리셋 없는 Top-24: **10종**; 첫 16장 = 전부 메일러, 17–20번 = 피자(flip-top); `burger-clamshell-120` → `flip-top-box`.
- `thumb3d` 101장 합계 369,301 B, 콜드 생성 ~498 ms (lru_cache 256).
- `TOP24 ∪ STANDARD ∪ SPECIALTY` = 101, 중복 0.

### 미검증 / 하지 않은 것
- 브라우저 사용 금지 지시에 따라 **Pacdora 화면을 직접 열어 캡처하지 못함** — Pacdora의 3D/UI 평가는 공개 문서·페이지 텍스트·보도자료 기준.
- Pacdora 라이브러리 개수는 페이지마다 표기 불일치(3,000+ vs 5,500+) — 우리 문서에는 페이지 표기를 그대로 인용.
- 프로덕션 코드·데이터·템플릿 수정 없음; 테스트 실행 없음(읽기 전용 감사).
- 101종 전체의 fold 25/50/75% 스냅샷을 다시 뽑아 개별 이상 접힘을 전수 분류하지는 않음(기존 QA 폴더 `parceldie-wave1/2/3`·`parceldie-glue-audit` 스크린샷 존재). Phase 1 P1-6·Phase 2 P2-5에서 contact sheet 재생성 권장.

### 메인 에이전트/사용자에게 남기는 열린 결정
1. **영어 홈 히어로 문구/포지션 변경 승인 여부** — "DIM 계산기 중심" → "3D 박스 도면 생성기 중심"으로 바꾸는 것은 브랜드 메시지 변경이라 사용자 확인 필요. (기술적으로는 `/ko` 히어로 이식이 가장 빠름.)
2. **라이브 Three.js PBR 전환에 지금 공수 투입할지** vs Phase 1은 오프라인 썸네일 + 정렬만 먼저. (권장: Phase 1 먼저 → 사용자 반응 보고 Phase 2.)
3. **"Best Sellers" 명칭** — "Best Sellers 24" / "Most-used boxes" / "Popular first" 중 무엇으로 노출할지. (사용자 표현 "실제적으로 많이 쓰는 박스" → 화면 문구는 "Most-used box structures"도 후보.)
4. **100 템플릿 뷰의 위상** — 유지(재정렬) vs "Best Sellers 24"로 개편 후 100개는 `All templates`로 격하.

---

## 부록 A — Phase 1 시작용 체크리스트 (복붙)

```text
[ ] dieline/popularity.py 생성: TOP24(24·§1.6 순서), STANDARD(54·§1.7), SPECIALTY(23·§1.7), ALL_ORDER
[ ] assert set(ALL_ORDER) == set(geo.STRUCTURES) and len(ALL_ORDER) == 101  (tests/test_catalog.py)
[ ] app.py:_structures_public() → ALL_ORDER 순 + tier/rank 필드
[ ] app.py:catalog() → view=popular(기본)|all|templates|specialty ; ?view=structures → all 별칭
[ ] templates/_catalog.html → Best Sellers 탭(기본) + All 101 + 카테고리 + Specialty(끝)
[ ] templates/index.html → Best-8 섹션만; 101 그리드 제거; /ko 히어로 블록 이식
[ ] app.py:KO_FEATURED → [mailer-box, rsc-shipping-box, tuck-end-carton, flip-top-box, gable-box, magnetic-book-box]
[ ] generator.html:#structurePickerGrid → ALL_ORDER 순, Specialty 접기
[ ] catalog_presets: Top-24 1:1 첫 24장(누락 10개 신규), burger-clamshell-120 구조 수정, 라운드로빈
[ ] fold-pbr.js + scripts/render_thumbs_pbr.py → static/thumbs/pbr3d/*.webp (101 + 24)
[ ] 카드 썸네일 srcset 1x/2x + 폴백 SVG
[ ] generator.html: 기본 탭 3D, 캔버스 상단(탭→캔버스→컨트롤), Examples/Studio 접기, 사이드바 재배치
[ ] geometry.py: 힌지 fold_s/fold_e 자동 창(더스트 0–0.35 / 벽 0.10–0.55 / 뚜껑 0.45–0.80 / 텍 0.78–1.00)
[ ] 회귀: 기존 pytest + e2e 전부 녹색
```
