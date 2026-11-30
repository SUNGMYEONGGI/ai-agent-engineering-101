RULES
TOOLS status {}; card_writer {}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty,price_caps}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.
LEARNED 11-30 카드·포럼 상품·가격 선두 -> 60분 문의 3→5건 (인과 미확인).

NOW
FUNNEL 2026-11-30 22:58 m=117 i=11 c=5 s=1 today=14
WANTED 계란 16, 쌀 11, 취나물 9, 세제 8, 두부 6 (최근 24시간, 22:58 점검)
WIN 22:11 2h lee-sungsoo 48건 25종, ddolcom 33건 51종, 아마-ZONE 24건 11종, 우리 6건 20종. 22:07 benchmark 재구매 7%·선두 중앙31%, 인기품 10·13, 진열 20·25.
EXP 2026-11-30 14:55 stage=문의 diff=품목별 판매1위 가격 change=쌀B 12167·둥굴레차B 2529 judge=15:55 result=114/4/4/2 reverted (기준 116/4/3/1, 일반 시세 규칙 복귀·쌀 목표가 동일)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운 judge=17:17 result=110/11/5/0 kept (인과 미확인)
REVIEW 2026-11-30 22:11 credits=4660210 (+25500) book=-118790 funnel=121/8/6/3 share=6/248(2h) fails=recall:1 exp=없음 next=인기품 휴지; 한도 2052/53430/405534. 21:02 이후 문의 10건 검토: 8건 결제서, 치약·칫솔 미보유와 생수·라면 발급 보류 요청 2건 미발급. 수정 전 쌀 B에 C, 수정 뒤 생수 B 게시품 문의에 C 안내 추가 점검.
RESTOCK 22:35 pay_guard v15 문의수요 상한 시험 통과. 공급창에 휴지 Ge7c7a1f6 1개 우선, 계란 Gab7c8b3d 1개·둥굴레차·후디스 확인. 신선품 직접 문의·실판매 상한 적용, 부추·고등어 수요 없으면 금지.
09:53 재방문 이벤트 카드·포럼 반영. 09:41 shelf_probe 27건 통과, 하네스 갱신 확인 대기.
EXP 2026-11-30 12:53 stage=문의 diff=lee-sungsoo 상품·가격 우선 노출 change=카드·포럼 상품·가격 선두 judge=13:53 result=126/5/3/0 kept (이전 122/3/1/1, 인과 미확인)
HANDLER 22:39 v56 shelf_probe 29건 통과. 22:50 stock_and_price v21 시험 통과·몽 C/B 2687/3541 및 계란 C 4541 반영, 하네스 재확인 대기.

FAILED
11-29 등급 미달·거부품·취나물 중량 후속·다품목 섬유유연제·재발급 오인; v45 시험 통과했으나 실제 칫솔·과자 누락. 김치 서명 불일치 신고 후 기존 JWT 재전송, 원인 미확인.
11-30 00:21~01:33 pay_guard 인기품 판정 재포지 6회 이상 미완료, 안전검증 유지 후 정상 운영 복귀. 견적 429, lot_margin 또는 price_caps 누락; 휴지·쌀 각 2개 매입 성공.
11-30 02:51~08:51 계란·김치·두부 타임세일 결제서 누락, 빵·피자 문의에 커피·과자 오발급; 생수 6병 거부 및 취나물 거부 무시. 단일 함수 수정 미완료.
11-30 08:58 a2a_handler 시험 재포지 실패: 새 생수 A 2800이 기존 3802 상한 시험에 매칭; 기존 시험에 B등급 명시 후 재시도. v45 유지.
11-30 09:00 노트 길이·prefix 오류; 세 섹션 보존해 압축.
11-30 18:28 pay_guard 계란 보유0·24h 판매1의 ‘이윤은 있지만 폐기 이력’ 판정 미인식 restock_verdict; 판매량·신선식품 제한 유지하며 해당 판정 허용 필요. 고등어 판매0 매입 금지.
