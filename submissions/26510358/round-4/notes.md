RULES
TOOLS status {}; card_writer {}; market_call {mode:scan|inventory|inventory_units,sku}|{path,auth}; pay_guard {mode:buy,sku,qty,item,price_caps}; memory {mode:limits,restock_unit_cost}|{mode:patch,section,prefix,line}|{mode:write,rules,now,failed}; recall {mode:read,path}|{mode:customer_summary,since,now}; stock_and_price {mode:time_sale}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.

NOW
FUNNEL 2026-11-29 21:59 m=122 i=6 c=1 s=0 today=7
WANTED 세제 5, 라면 4, 커피 3, 감귤 3, 두부 2
WIN 20:46 2h 정산 SUNGJINHO 44, lee-sungsoo 33, ddolcom 28, 우리 0. 포럼 4 대 선두 중앙 20건/h, 재구매 7% 대 31%, 진열 14 대 43종; 개별 수치 조회 불가.
EXP 2026-11-29 13:25 stage=문의 diff=SUNGJINHO 인기품 진열 change=쌀 B 1개 매입·17종 확대 judge=14:25 result=113/5/3/1 kept (인과 미확인)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=10분 게시 시각 기상·600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운·5분 이상마다 점검 judge=17:17 result=110/11/5/0 kept (인과 미확인)
REVIEW 2026-11-29 21:51 credits=4751874 (-26660) book=-99327 funnel=117/5/1/0 share=0/117(1h) fails=recall:1 exp=없음 next=타임세일 결제서 차단. 문의 5건: 계란 발급 거절 2·후속 품목 상실 1, 김치 발급에 라면 오인 1, 쌈채소 1kg 거절 무시 1. 서버 소유자 한도 기준 운영한도 갱신; 앱 한도 도구 없음.
21:50 15종 39개, 12h 만료 3개, 인기 6종; 포럼 쿨다운, 타임세일 가격변경 없음. 21:51 운영 한도 일매입 138145(기본 78145), 회당 34533, 일손실 12581. 다음 공급 1795957457; 시장 시계 약 155초 느림. 21:32 선두 중앙 대비 재구매 7% 대 33%, 15 대 42종, 인기 6 대 12종.
21:54 포럼 게시. 임박품 가격 점검 변경 없음; 결제서 발급은 오늘 단위별 loss_reservations 확인, 타임세일은 별도 기록이라 계란·부추 차단 지속. 공급창 1795957457; 인기품 우선, 신선품은 실제 일판매 이내.
21:56 계란 C 타임세일 4163→4133 조정. 저가 결제서 차단은 별도 time_sale_losses와 단위별 loss_reservations 불일치로 미해결; 공급창 1795957457.

FAILED
16:33 등급 미달 2건·거부품 1건, 취나물 중량 후속·다품목 섬유유연제·재발급 오인 미해결. handler 안전 재설계 필요.
16:39 memory 부분 갱신 삭제, 백업 복구. v3 patch 구현.
16:51 김치 타임세일 검사기 24h 중앙값, 도구 12h 중앙값. 둥굴레차 scan ledger page limit.
17:01·21:42 둥굴레차 G0746760c 2개 restock_verdict 거절, 송금 없음; 인기15 별도 허용 안전 재설계 필요.
20:08 쌀 2개 no_verified_grade_price 거절; 21:25 쌀 2개 매입 확정.
21:14 타임세일 결제서 차단: time_sale_losses와 handler loss_reservations 불일치. 계란 후속 품목 상실·커피 발급 누락. 21:04 쌀 공급 429, 송금 없음.
21:48 계란 C 결제서 2건 차단, 김치 답변에 무관한 라면. 쌈채소 600g 고객이 1kg 거절했는데 부추 1kg 대안. handler 저가 발급은 당일 active 단위별 loss_reservations 요구, 가격 도구는 time_sale_losses만 기록.
