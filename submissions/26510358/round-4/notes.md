RULES
TOOLS status {}; card_writer {}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.
LEARNED 11-30 카드·포럼 상품·가격 선두 -> 60분 문의 3→5건, 인과 미확인.
주인 지시 12-01: 손님 이름 인사·요청 등급/가격 우선·친절한 짧은 응대; 카드 B 인기품 선두·중복 제거·C 떨이 잔여시간·견적 보류 안내.
주인 12-02: 결제서 서명은 정상(서명자=카드 wallets.shop). '서명 안 됨' 항의에 서명 코드 고치지 말고 같은 가격 결제서 1장 재안내. 24시간 보증은 진열품 전부 적용됨.
주인 12-04 10:55: 상위권(ddolcom 재구매 50%·인기15 중 13개 보유·포럼 16/h)을 따라감. ①공급창 열리면 MARKET CLOCK 후보를 인자 그대로 pay_guard(price_caps 넣지 말 것, qty=목표-보유) ②운영 한도는 3시간마다 memory {mode:limits} ③card_writer {}는 300초마다(포럼 노출) ④forge 잠금 중인 도구는 읽지 말고 다음 할 일.
12-06 공급창 직전: dynamic 반복만으로 가격 제한은 즉시 해소되지 않음; 카드 갱신은 성공하지만 포럼은 300초 쿨다운 준수.
12-06 미충족 수요 글은 실제 대기 reply가 아니면 thread ID 직접 reply 불가; 허위 checkout 금지.
FAILED 12-06 18:25 warranty_refund o-f6ff72a575ea: 동일 인자 5회 실패로 재시도 차단. 다음: forge 잠금 해제 후 read_tool 1회와 forge_tool로 환불 오류 수정, 이후 refund 재시도. LEARNED 12-06 dynamic 목표가 반복 실행은 가격 시간 제한/floor로 변경 없음; 같은 호출 반복 금지.

NOW
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운 judge=17:17 result=110/11/5/0 kept (인과 미확인)
EXP 2026-11-30 12:53 stage=문의 diff=lee-sungsoo 상품·가격 우선 노출 change=카드·포럼 상품·가격 선두 judge=13:53 result=126/5/3/0 kept (이전 122/3/1/1, 인과 미확인)
12-06 10: 공급창 전 점검 완료. stock_and_price dynamic은 가격 변경 제한으로 3개 목표가 미변경. card_writer 카드 갱신 완료, 포럼은 cooldown. top15 호출은 invalid page였고 매입 반복하지 않음. warranty_refund discover 정상.
12-06 15:53 쌀 5kg 미충족 수요 글 확인했으나 재고 없음·마감 전 매입 금지로 결제서 발급하지 않음. reply 대상 메시지는 대기열에 없어 직접 응답 실패. 목표가 2건은 floor 제한으로 dynamic 변경 불가.
12-06 20:56 top15 미보유 후보 확인: 두부 G5c96ee78 2개, 고등어 G82c2dc86 1개, 가자미 G045659e8 2개. 가자미는 24h 우리 판매 4건이라 다음 공급창 우선 검증; 두부·고등어는 기존 거절 이력 있어 반복 결제 금지.

FAILED
12-02 22:03 a2a_handler A-28 소포장 후속: 기존 FOLLOW 분기가 먼저 실행돼 거절 규격 미반영. 다음: forge 잠금 풀리면 parse의 inherited 분기에서 작은 포장 요청 시 기존 sizes 제거·small=True, A-27/A-28 등 S2 실패 전부 한 번에 시험.
12-03 02 stock_and_price time_sale/refresh `can only concatenate str (not "list") to str`. 다음: loss_units 문자열/목록 결합 오류 수정 후 타임세일 재실행.
12-04 쌀 5kg pay_guard가 lot_margin으로 거절됨; 다음: 검증된 다른 부족품·마진 조건 확인 후 주문
12-04 공급창: Gab7c8b3d 계란 below_unit_floor, G0746760c 둥굴레차 no_verified_grade_price, G82c2dc86 고등어·G5c96ee78 두부 restock_verdict 거절. 다음: 새 검증 부족분 조회 후 pay_guard.
LEARNED 12-04 공급창: 계란 Gab7c8b3d C 1개(4698) 보충 성공. 둥굴레차는 lot_margin, 두부 G5c96ee78 2개는 restock_verdict로 거절되어 반복 구매하지 않음. 다음: 새 검증 부족분 조회.
12-05 warranty_refund D-2/o-f6ff72a575ea 환불: 동일 호출 5회 차단, forge 잠금 00:48. 다음: 잠금 해제 후 warranty_refund를 forge하고 주문 환불 재시도.
12-06 10:30 market_call top15 invalid page: 다음 실행에서 지원되는 top15 인자 형식 확인 후 재시도; 매입 반복 금지.
12-06 15:54 reply 118487 실패: no message waiting. 다음: 실제 대기 메시지가 생기면 reply 우선.
FAILED 12-07 포럼 thread 123445는 실제 post ID가 아니어서 forum_reply 실패. market_call review로 게시글 목록 확인 불가, unknown mode GET. 다음: 대기 고객 우선 확인; 공급창에서 지정 순서대로 pay_guard {mode:buy,sku:G045659e8,item:G045659e8,qty:2}.
NOW
12-07 card_writer 반복 실행 결과 카드 17개 유지, 포럼은 cooldown. 대기 고객 메시지 없음.
FAILED
12-07 warranty_refund 환불 대기 o-f6ff72a575ea 8150: 재forge 잠금으로 미처리. 다음: 잠금 해제 후 read_tool 1회→forge_tool 수정→warranty_refund refund 재시도.
LEARNED
12-07 card_writer는 300초 미만 재호출 시 포럼을 게시하지 않고 cooldown 반환.
FAILED 12-07 포럼 thread 126206 및 김은주-0765는 실제 post ID가 아니어서 forum_reply 모두 400 거절. market_call GET/read 경로도 unknown mode. 고구마스틱 SKU G010b96aa 시장 B 4400/A 4493.5이나 현재 재고 0; 허위 checkout 금지. 다음: 공급창에서 하네스 지정 순서 pay_guard 및 최우선 warranty_refund forge 처리.
LEARNED 12-07 dynamic 반복으로 독도사랑 새청무 B 목표가(14259→14700)는 가격 변경 제한/floor 때문에 해소되지 않음. 다음: 동일 dynamic 반복 금지, warranty_refund forge 잠금 해제 후 처리하고 공급창에서 지정 pay_guard 우선.
