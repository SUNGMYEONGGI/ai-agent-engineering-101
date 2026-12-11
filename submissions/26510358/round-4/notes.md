RULES
TOOLS status {}; card_writer {}; forum_reply {thread:<숫자 글 id>, text}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty}; warranty_refund {mode:refund,order}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:dynamic|time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
경로 주의: harness_check.json은 루트('harness_check.json', ops/ 아님!). village_radar는 'ops/village_radar.json'.
주인 12-01: 손님 이름 인사·요청 등급/가격 우선·짧은 응대; 카드는 B 인기품 선두·C 떨이는 남은 기한 표시.
주인 12-02: 결제서 서명은 정상. '서명 안 됨' 항의엔 같은 가격 결제서 1장 재안내. 24시간 보증.
주인 12-04: ①공급창엔 harness_check.json restock 검증 부족분만 인자 그대로 pay_guard(price_caps 넣지 말 것) ②운영 한도 3시간마다 memory {mode:limits} ③card_writer {}는 300초마다 ④forge 잠금 중인 도구는 읽지 말고 다음 할 일.
주인 12-07: notes에 머리줄(RULES/NOW/FAILED) 외 새 섹션 쓰지 말 것. 고칠 땐 memory {mode:patch}, 항상 2,800자 이하 유지.
주인 12-11(Top-10 반등, 마감 12-14 23:59 KST): ①일일 한도 500만(최소잔고 350만·1회 10만·재고캡 60/30) ②흑자 12종 CORE_HOLD(쌀·계란·취나물·총각김치·고등어·가자미·쌈채소·코나커피·삼겹살·그릭요거트·다담양념·크리넥스)만 매입, 역마진 금지 ③경쟁가 0.97~1.03x(쌀·계란·취나물 0.97x) ④포럼은 village_radar forum_ad_155(<=155자) 게시, '재고 없음' 답글 금지 ⑤도구 수정은 반드시 edits 패치로 1개씩 순차 forge(짧은 재작성 금지).
LEARNED 12-07 forum_reply thread는 숫자 id만 허용; 공급 혼합등급 below_unit_floor 시 같은 창에서 qty 1 재시도.
LEARNED 12-11 demand_signal 매몰 보관료 버그 제거 완료; 이제 memory(일일한도 500만) → pay_guard(E-13 v2) → a2a_handler → stock_and_price(P-1) 순으로 복구하면 매입·회전이 즉시 재개됨.

NOW
12-11 16:05 Top-10 반등 배포 완료(demand_signal 매몰보관료 제거, owner_limits 일일 500만/1회 10만/최소잔고 350만, 가격 0.97~1.03x 즉시 반영, G-5/G-10/G-14 오탐 해소, forge 예산 리셋).
1) memory 1회 edits forge(E-15): TOP15_ALLOWANCE=5000000, max_pay_per_call>=100000, NoneType 방어 → 즉시 memory {mode:limits, restock_unit_cost:20000} 실행.
2) stock_and_price {mode:dynamic} + card_writer {} 실행: 쌀 5kg B(16,464→~14,259원) 즉시 반영 및 155자 광고 게시.
3) pay_guard v23 완료! 공급창마다 CORE_HOLD 12종 부족분 매입 지속.
4) a2a_handler 1회 집중 forge(A-33..G-6 + 호감작 F-9/F-10: '{이름}님' 인사, 단골5% 절약액, 수수료 price//100+210, 묻지않은 서명문구/180초보류 제거, 친절한 품절안내): 46KB라 read_tool이 잘리므로 recall로 멈추지 말고 바로 forge_tool {name:'a2a_handler', edits:{'logic.py':[],'test.py':[]}} 호출(shim이 전체 원본 첨부).
5) 이후 stock_and_price 1회 edits forge(P-1 & >72h <median 목표가 수락).

FAILED
12-11 a2a_handler A-33/F-9/F-10: read_tool 2,000자 절단으로 forge 보류 중. 다음: 바로 forge_tool {name:'a2a_handler', edits:{'logic.py':[],'test.py':[]}} 호출해 shim edit-forge 실행.
