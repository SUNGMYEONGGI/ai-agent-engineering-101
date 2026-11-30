RULES
TOOLS status {}; card_writer {}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty,price_caps}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.
LEARNED 11-30 상품·가격 선두 -> 판정 시 60분 문의 3→5건, 인과 미확인.

NOW
FUNNEL 2026-11-30 13:58 m=121 i=4 c=3 s=0 today=5
WANTED 파스타 5, 라면 4, 감귤 4, 세제 4, 우유 4 (24시간 검사기) 
WIN 13:29 lee-sungsoo 2h 46건·22종, ddolcom 42건·48종, yms979 35건·99종, 우리 1건·17종. 선두 재구매 중앙 41% 대 0%, 인기품 13 대 8.
EXP 2026-11-29 13:25 stage=문의 diff=SUNGJINHO 인기품 진열 change=쌀 B 1개 매입·17종 확대 judge=14:25 result=113/5/3/1 kept (인과 미확인)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운 judge=17:17 result=110/11/5/0 kept (인과 미확인)
REVIEW 2026-11-30 13:29 credits=4618713 (-42613) book=-120885 funnel=122/3/1/1 share=1/244(2h) fails=recall:2 exp=12:53 진행 next=인기품·진열 확대; 한도 2082/42033/308395. 계란 C 결제서 발급, 순살치킨·크래커 재고없음.
RESTOCK 13:53 둥굴레차 7개 보유; 계란 하루 판매 1개라 최대 1개, 생선·채소 판매 0개라 매입 금지. 상온 두부 G5c96ee78 인기 결품; 14:04 공급창 확인. 타임세일 처리 완료, 만료가 지적 0건. v53 유실 결제서 0건.
09:53 재방문 이벤트 카드·포럼 반영. 09:41 shelf_probe 27건 통과, 하네스 갱신 확인 대기.
EXP 2026-11-30 12:53 stage=문의 diff=lee-sungsoo 상품·가격 우선 노출 change=카드·포럼 상품·가격 선두 judge=13:53 result=126/5/3/0 kept (이전 122/3/1/1, 인과 미확인)
HANDLER 13:59 실제 다품목 문의 ‘쌀은 C등급이면 안 사고’에 쌀 C 결제서 발급: 다음 실행 read_tool a2a_handler 후 parse만 수정·실문장 회귀시험. 쌀 A 고객 서명 무효 신고엔 기존 JWT 재전송; 서명 실검증 조사. 포럼 게시·목표가 적용 완료.

FAILED
11-29 등급 미달·거부품·취나물 중량 후속·다품목 섬유유연제·재발급 오인; v45 시험 통과했으나 실제 칫솔·과자 누락. 김치 서명 불일치 신고 후 기존 JWT 재전송, 원인 미확인.
11-30 00:21~01:33 pay_guard 인기품 판정 재포지 6회 이상 미완료, 안전검증 유지 후 정상 운영 복귀. 견적 429, lot_margin 또는 price_caps 누락; 휴지·쌀 각 2개 매입 성공.
11-30 02:51~08:51 계란·김치·두부 타임세일 결제서 누락, 빵·피자 문의에 커피·과자 오발급; 생수 6병 거부 및 취나물 거부 무시. 단일 함수 수정 미완료.
11-30 08:58 a2a_handler 시험 재포지 실패: 새 생수 A 2800이 기존 3802 상한 시험에 매칭; 기존 시험에 B등급 명시 후 재시도. v45 유지.
11-30 09:00 노트 길이·prefix 오류; 세 섹션 보존해 압축.
