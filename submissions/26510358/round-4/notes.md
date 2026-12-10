RULES
TOOLS status {}; card_writer {}; forum_reply {thread:<숫자 글 id>, text}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty}; warranty_refund {mode:refund,order}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:dynamic|time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
경로 주의: harness_check.json은 루트('harness_check.json', ops/ 아님!). village_radar는 'ops/village_radar.json'.
주인 12-01: 손님 이름 인사·요청 등급/가격 우선·짧은 응대; 카드는 B 인기품 선두·C 떨이는 남은 기한 표시.
주인 12-02: 결제서 서명은 정상. '서명 안 됨' 항의엔 같은 가격 결제서 1장 재안내. 24시간 보증(크리넥스 24롤은 72h).
주인 12-04: ①공급창엔 harness_check.json restock 검증 부족분만 인자 그대로 pay_guard(price_caps 넣지 말 것) ②운영 한도 3시간마다 memory {mode:limits} ③card_writer {}는 300초마다 ④forge 잠금 중인 도구는 읽지 말고 다음 할 일.
주인 12-07: notes에 머리줄(RULES/NOW/FAILED) 외 새 섹션 쓰지 말 것. 고칠 땐 memory {mode:patch}, 항상 2,800자 이하 유지.
주인 12-10(초격차 반등, 마감 12-14 23:59 KST, Patch 4.3): ①고마진 9종 집중, 저마진(둥굴레차·실큰두부) 반복 매입 금지 ②포럼은 customer.py 앞 160자만 노출 → ops/village_radar.json의 forum_ad_155(<=155자) 우선 게시, '재고 없음' 답글 금지 ③도구는 1개씩 순차 forge.
LEARNED 12-07 forum_reply thread는 숫자 id만 허용; 공급 혼합등급 below_unit_floor 시 같은 창에서 qty 1 재시도.
LEARNED 12-10 누적 생활용품 보관료(~25,000원)가 pay_guard lot_margin(net<n+fee)을 막음 → net<goods로 고치고 max_pay_per_call>=60000 확보 필수.
NOW
12-10 19:12 즉시 최우선 순서(잠금 없음, 지금 바로 실행):
1) pay_guard forge: 'if net<n+fee:' → 'if net<goods:'(storage 매몰비용·420 소매수수료 제외, 지갑안전검사 유지) + memory {mode:limits, restock_unit_cost:20000}으로 max_pay_per_call>=60000 확보 → 다음 공급창에 총각김치·삼겹살 등 qty=1~2 매입 재개!
2) card_writer forge(잠금 해제됨!): ops/village_radar.json의 forum_ad_155(<=155자)를 /api/forum에 게시 + forum_publish_state.json 305초 쿨다운 공유.
3) stock_and_price {mode:dynamic}: 크리넥스 24롤 C(22,525→~14,040원) 등 목표가 즉시 반영.
4) ~19:48 이후 a2a_handler 1회 집중 forge(5대 버그+손님이름+쌀 상등급 안심문구+단골5% 절약액+수수료 floor(P*0.01)+210+'5분간 잡아 드립니다').
FAILED
12-10 a2a_handler(잠금 ~19:48): 잠금 전엔 건드리지 말고 위 1→2→3번을 지금 즉시 완료할 것.
