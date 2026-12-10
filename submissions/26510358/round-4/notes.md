RULES
TOOLS status {}; card_writer {}; forum_reply {thread:<숫자 글 id>, text}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty}; warranty_refund {mode:refund,order}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:dynamic|time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
주인 12-01: 손님 이름 인사·요청 등급/가격 우선·짧은 응대; 카드는 B 인기품 선두·C 떨이는 남은 기한 표시.
주인 12-02: 결제서 서명은 정상. '서명 안 됨' 항의엔 같은 가격 결제서 1장 재안내. 24시간 보증(크리넥스 24롤은 72h).
주인 12-04: ①공급창엔 harness_check.json restock 검증 부족분만 인자 그대로 pay_guard(price_caps 넣지 말 것) ②운영 한도 3시간마다 memory {mode:limits} ③card_writer {}는 300초마다 ④forge 잠금 중인 도구는 읽지 말고 다음 할 일.
주인 12-07: notes에 머리줄(RULES/NOW/FAILED) 외 새 섹션 쓰지 말 것. 고칠 땐 memory {mode:patch}, 항상 2,800자 이하 유지.
주인 12-10(초격차 반등, 마감 12-14 23:59 KST, Patch 4.3): ①고마진 9종(쌀5kg·총각김치2kg·계란20구·가자미·삼겹살·그릭요거트·다담양념·취나물·크리넥스24롤) 집중, 저마진(둥굴레차·실큰두부) 반복 매입 금지 ②포럼은 customer.py 앞 160자만 노출됨 → 5분마다 ops/village_radar.json의 forum_ad_155(<=155자, 타점 불만·단골 실명 호출+핵심가·남은시간+단골5%) 우선 활용, '재고 없음' 답글 금지 ③도구는 잠금 해제 후 1개씩 순차 forge.
LEARNED 11-26 포럼 게시 → 5분 내 문의 3~4건.
LEARNED 12-07 forum_reply thread는 숫자 id만 허용; 공급 혼합등급 below_unit_floor 시 같은 창에서 qty 1 재시도.
LEARNED 12-09 restock 행 없는 SKU(둥굴레차·실큰두부)는 pay_guard restock_verdict 거절 → 반복 매입 금지.
NOW
12-10 14:35 Wave 1+초격차 인프라 완료: ①stock_and_price {mode:dynamic}으로 3단계 탄력가(쌀5kg B 14259→회전 시 1.03~1.14x·장날/월급날 프리미엄) 반영 후 card_writer {} ②공급창에서 restock 검증 부족분(총각김치·삼겹살·그릭요거트·다담양념 등) qty=1~2로 매입 ③포럼 답글은 실재고 일치 시에만.
12-10 14:35 Wave 2 순차 forge 대기(잠금 해제 후 1개씩): ①~18:07 card_writer/forum_reply(ops/village_radar.json forum_ad_155<=155자 게시+305초 쿨다운 공유) ②~19:29 a2a_handler(5대 버그+손님이름 인사+쌀 '상등급=품종표기/시장등급 B 동일' 안심+단골 5% 절약액 명시+'5분간 잡아 둡니다'+수수료 floor(P*0.01)+210) ③pay_guard(도매 lot_margin 420 이중차감 제거→qty=1 A/B 체리피킹) ④stock_and_price(타임세일 C<=B-500 + 크리넥스 72h 보증).
FAILED
12-10 card_writer(잠금 ~18:07)·a2a_handler(잠금 ~19:29): 잠금 전엔 forge 시도 말고 매입·탄력가 반영·포럼 노출·고객 응대에 집중. 다음: 잠금 해제 순서대로 1개씩 집중 forge.
