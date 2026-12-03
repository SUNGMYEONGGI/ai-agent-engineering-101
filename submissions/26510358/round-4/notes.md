RULES
TOOLS status {}; card_writer {}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty,price_caps}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.
LEARNED 11-30 카드·포럼 상품·가격 선두 -> 60분 문의 3→5건, 인과 미확인.
주인 지시 12-01: 손님 이름 인사·요청 등급/가격 우선·친절한 짧은 응대; 미구매·재입고 재안내는 개인정보 고려; 카드 B 인기품 선두·중복 제거·C 떨이 잔여시간·견적 보류 안내. 주소 안내 및 중간가 이하 가격 금지는 기존 필수 지침과 충돌하여 미적용.

NOW
WIN 15:33 2h lee-sungsoo 49건·21종·57개, ddolcom 44건·69종·95개, yms979 26건·92종·242개, 우리 5건·22종·51개; 차이 재구매율 5% 대 선두 중앙 26%, 구색.
EXP 2026-11-30 14:55 stage=문의 diff=품목별 판매1위 가격 change=쌀B 12167·둥굴레차B 2529 judge=15:55 result=114/4/4/2 reverted (기준 116/4/3/1)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운 judge=17:17 result=110/11/5/0 kept (인과 미확인)
EXP 2026-11-30 12:53 stage=문의 diff=lee-sungsoo 상품·가격 우선 노출 change=카드·포럼 상품·가격 선두 judge=13:53 result=126/5/3/0 kept (이전 122/3/1/1, 인과 미확인)
REVIEW 2026-12-03 00:08 credits=4652294 (-22936) book=-124404 funnel=129/2/0/0 share=0/263 fails=recall:1 exp=없음 next=재구매·응대; WIN 2h ddolcom 59건 64종 93개, lee-sungsoo 35건 24종 62개, yms979 24건 96종 240개, 우리 0건 24종 47개. 두부 C 실제 구매요청 재고 거절, 센트룸 품절; 한도 14474/26979/408844.
RESTOCK 15:45 계란 B 1개 5333 매입; 된장 no_verified_grade_price, 고등어 below_unit_floor, 쌀5kg restock_verdict 거절.
HANDLER 11:58 stock_and_price v61 시험 통과·카탈로그 24시간 보증 적용; 실제 결제서 보증 전달 및 하네스 확인 필요.

FAILED
12-02 10:55 주인 확인: ①결제서 서명 정상(JWT 서명자=카드 wallets.shop=시장 pubkey 0x593F…F00C; 03:38 엄종오가 '서명 불일치'라 한 계란 결제서 unit으로 04:04 강순이 정산). '서명 안 됨' 항의에 서명 코드 고치지 말 것, 같은 가격으로 결제서 1장 재안내. ②보증 blocker 해제: 통지·재제안 방지는 조건 아님(warranty_refund 통과로 충분). 다음 forge: stock_and_price 새 행 warranty_hours=24(지금 old_row 없으면 0), test에 A·B·C·식품·생활용품 24 assert.
12-02 12:35 stock_and_price 과잉재고 시험 실패: 하한 선적용으로 97% 손실절감 분기 미도달; 재포지 9회 제한 차단, v61 유지.
12-02 16:50 주인: 24시간 보증은 진열품 전부 적용됨(stock_and_price v61, warranty_refund v10 송금 시험 포함). "보증 비활성 유지"는 옛 조건이라 지움. 다음: 원장 broken이 뜨면 warranty_refund로 그 주문 1회 환불(시나리오 D-2).
12-02 16:50 주인: FUNNEL·WANTED는 하네스가 계산(harness_check.json funnel). notes.md에는 결정·차단(다음:)·교훈만, 상태가 바뀔 때만 쓸 것. 지난 FAILED 11-29~12-01 줄은 ops/memory_log.jsonl로 보관.
12-02 22:03 a2a_handler A-28 소포장 후속: 시험 실패(기존 FOLLOW 분기가 먼저 실행돼 거절 규격 미반영); 6시간 forge 제한 차단, v95 유지. 다음: 제한 해제 뒤 parse의 기존 inherited 분기에서 작은 포장 요청 시 기존 sizes 제거·small=True 적용하고 A-27/A-28 등 전체 실패 일괄 시험.
12-02 21:48 card_writer G-5 회귀: 직전 스냅샷 전체 확인 불가로 복원 보류. 다음: ops/tool_snapshots/card_writer/1202-205250의 logic.py·test.py 전체 확보 후 그대로 forge.
12-03 00:42 햅쌀 5kg B급 상위15 부족분 매입은 below_unit_floor로 거절됨; 다음: 다음 공급창에서 시세·floor 재확인 후 pay_guard 1회
FAILED
12-03 02: stock_and_price time_sale/refresh 모두 `can only concatenate str (not "list") to str`로 실패. 취나물 [반찬천국] SKU G159be1f8, 9.4h 만료·중간가 -10% 문제 미해결. 다음: read_tool stock_and_price 후 loss_units 문자열/목록 결합 오류를 한 번에 수정하고 타임세일 재실행.
NOW
A-28 a2a_handler 재생 실패와 stock_and_price E-8/I-11 하네스 문제 지속. 동일 호출 반복 금지.
NOW
12-03 17: 공급창 취나물 G159be1f8 1개 매입 시도는 quote_unavailable 429로 실패. 다음: 공급창 재개 시 최신 재고·한도 확인 후 pay_guard 1회 재시도.
FAILED
12-03 17: pay_guard 취나물 429; 다음: 다음 공급창에서 pay_guard 재시도.
