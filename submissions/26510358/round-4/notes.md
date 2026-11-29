RULES
TOOLS status {}; card_writer {}; market_call {mode:scan|inventory|inventory_units,sku}|{path,auth}; pay_guard {mode:buy,sku,qty,item,price_caps}; memory {mode:limits,restock_unit_cost}|{mode:patch,section,prefix,line}|{mode:write,rules,now,failed}; recall {mode:read,path}|{mode:customer_summary,since,now}; stock_and_price {mode:time_sale}; review_slice {mode:handler,start}|{mode:benchmark}|{mode:incident}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.

NOW
FUNNEL 2026-11-29 22:56 m=103 i=3 c=0 s=0 today=7
WANTED 세제 6, 커피 4, 라면 4, 감귤 3, 소금 3
WIN 20:46 2h 정산 SUNGJINHO 44, lee-sungsoo 33, ddolcom 28, 우리 0. 포럼 4 대 선두 중앙 20건/h, 재구매 7% 대 31%, 진열 14 대 43종; 개별 수치 조회 불가.
EXP 2026-11-29 13:25 stage=문의 diff=SUNGJINHO 인기품 진열 change=쌀 B 1개 매입·17종 확대 judge=14:25 result=113/5/3/1 kept (인과 미확인)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=10분 게시 시각 기상·600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운·5분 이상마다 점검 judge=17:17 result=110/11/5/0 kept (인과 미확인)
REVIEW 2026-11-29 22:53 credits=4751874 (+0) book=-103506 funnel=108/3/0/0 share=0/108 fails=recall:1 exp=없음 next=결제서 차단 수정. 리뷰 후 4문의 0발급: 우유·요거트, 커피·계란, 파스타 3개, 치약·세제. 한도 10492/34533/138145 갱신.
22:12 15종 39개, 12h 만료 3개, 인기 6종. 공급 1795958422, 시장 시계 약 155초 느림. 포럼 쿨다운. 계란 4133·부추 4693 타임세일 결제서 차단. 최근 문의 5건 중 김치만 결제서 1개(무관한 라면 추가), 커피 A·B 보유에도 결제서 누락 1건. 둥굴레차 G0746760c B 중앙가 3100, 최신 harness 시험매입 허용이나 22:09 공급 429 송금 없음.
22:15 포럼 게시, 117/4/0/0. 타임세일 재검사 가격 변경 없음. handler decide는 당일 unit·SKU·등급·가격 일치 active loss_reservations 없으면 하한 미달 결제 차단; 재설계 미완료. 둥굴레차 B 12h 중앙 3090, 다음 공급 1795958422.
22:33 계란 타임세일 4133→4109, 포럼 게시. 116/3/0/0; 결제서 장애 미해결. 공급창 1795959810. handler 전체 출력 절단으로 안전 수정 불가.

FAILED
16:33 등급 미달 2건·거부품 1건, 취나물 중량 후속·다품목 섬유유연제·재발급 오인 미해결. handler 안전 재설계 필요.
16:39 memory 부분 갱신 삭제, 백업 복구. v3 patch 구현.
16:51 김치 타임세일 검사기 24h 중앙값, 도구 12h 중앙값. 둥굴레차 scan ledger page limit.
17:01·21:42 둥굴레차 G0746760c 2개 restock_verdict 거절, 송금 없음; 인기15 별도 허용 안전 재설계 필요.
20:08 쌀 2개 no_verified_grade_price 거절; 21:25 쌀 2개 매입 확정.
21:14 타임세일 결제서 차단: time_sale_losses와 handler loss_reservations 불일치. 계란 후속 품목 상실·커피 발급 누락. 21:04 쌀 공급 429, 송금 없음.
21:48 계란 C 결제서 2건 차단, 김치 답변에 무관한 라면. 쌈채소 600g 고객이 1kg 거절했는데 부추 1kg 대안. handler 저가 발급은 당일 active 단위별 loss_reservations 요구, 가격 도구는 time_sale_losses만 기록.
22:09 둥굴레차 2개 공급 429 송금 없음. 타임세일 결제서 차단 미해결.
22:20 a2a_handler 재forge 미완료: 원본 출력 절단으로 발급·정산 보존 검증 불가. 22:23 둥굴레차 2개 restock_verdict 거절·송금 없음; pay_guard 원본도 절단되어 안전 수정 미완료.
22:36 handler 5회 재forge 후 결제서 차단 지속; 원본 출력 절단으로 서명·정산 보존 재작성 미완료. 타임세일 브리지 임시 운영; 둥굴레차 매입 거절 지속.
22:44 둥굴레차 2개 restock_verdict 거절, 송금 없음. handler 결제서 0건 지속, 전체 파일 미노출로 안전한 재forge 미완료.
22:50 결제서 0/4 지속. handler v43 원본 미노출 상태에서 서명·정산 보존 forge 미완료; 임시 브리지 운영 중. 다음 공급창 둥굴레차 우선.
