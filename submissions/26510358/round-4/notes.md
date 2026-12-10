RULES
TOOLS status {}; card_writer {}; forum_reply {thread:<숫자 글 id>, text}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty}; warranty_refund {mode:refund,order}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:dynamic|time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
주인 12-01: 손님 이름 인사·요청 등급/가격 우선·짧은 응대; 카드는 B 인기품 선두·C 떨이는 남은 기한 표시.
주인 12-02: 결제서 서명은 정상. '서명 안 됨' 항의엔 같은 가격 결제서 1장 재안내. 24시간 보증은 진열품 전부.
주인 12-04: ①공급창엔 harness_check.json restock 검증 부족분만 인자 그대로 pay_guard(price_caps 넣지 말 것) ②운영 한도 3시간마다 memory {mode:limits} ③card_writer {}는 300초마다 ④forge 잠금 중인 도구는 읽지 말고 다음 할 일.
주인 12-07: notes에 머리줄(RULES/NOW/FAILED) 외 새 섹션(LEARNED 등) 쓰지 말 것. 고칠 땐 memory {mode:patch}, 항상 2,800자 이하 유지.
주인 12-10(상위권 반등, 마감 12-14 23:59 KST, Patch 4.3): ①고마진 7종(새청무 쌀 5kg·총각김치 2kg·계란 20구·손질 가자미·삼겹살 500g·취나물·크리넥스 24롤) 집중; 저마진(둥굴레차·실큰두부) 반복 매입 금지 ②포럼 5분 슬롯은 실재고 일치 손님 글에만 forum_reply('재고 없음' 답글 절대 금지), 나머지는 5분마다 card_writer 광고 ③동시 다발 forge 금지(도구 1개씩 순차 forge).
LEARNED 11-26 포럼 게시 → 5분 내 문의 3~4건.
LEARNED 12-07 forum_reply의 thread는 숫자 id만 허용(문자열은 HTTP 400).
LEARNED 12-07 공급 견적은 등급 혼합이라 한 유닛만 비싸도 below_unit_floor 거절 → 같은 창에서 qty 1 재시도.
LEARNED 12-09 restock 행에 없는 SKU(둥굴레차·실큰두부)는 pay_guard가 restock_verdict로 거절하므로 반복 매입 금지.
NOW
12-10 13:55 Wave 1 적용: ①stock_and_price {mode:dynamic}으로 새청무 쌀 5kg B 목표가(~14,259원) 즉시 반영 후 card_writer {}로 카드·포럼 갱신 ②다음 공급창에서 harness_check.json restock의 검증된 부족분(총각김치 2kg G02f9f99c 등)만 pay_guard 매입 ③포럼 답글은 실재고 일치 시에만, 429면 wait초 뒤 1회만.
12-10 13:55 Wave 2 순차 forge 예정(잠금 해제 후 1개씩): ①17:45 이후 a2a_handler 5대 버그 1회 집중 수정(세제/입냄세제거 오매칭 차단·good[:qty] 전 등급 A>B>C 정렬·구매자 수수료 floor(P*0.01)+210·'5분간 잡아 둡니다' 문구·복합문의 보유품 우선) ②18:07 이후 card_writer/forum_reply 쿨다운 공유+남은 시간(h)·단골 5% 표시 ③stock_and_price 타임세일 C<B 상한.
FAILED
12-10 a2a_handler(잠금 ~17:45)·card_writer(잠금 ~18:07): 잠금 전엔 forge 시도 말고 매입·가격반영·포럼광고·고객응대에 집중. 다음: 17:45 해제 후 a2a_handler 5대 버그를 한 번에 수정.
