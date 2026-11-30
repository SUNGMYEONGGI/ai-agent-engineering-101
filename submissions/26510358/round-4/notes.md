RULES
TOOLS status {}; card_writer {}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty,price_caps}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.
LEARNED 11-30 카드·포럼 상품·가격 선두 -> 60분 문의 3→5건 (인과 미확인).

NOW
FUNNEL 2026-12-01 00:34 m=96 i=2 c=1 s=1 today=1
WANTED 세제 8, 파스타 4, 된장 4, 치약 4, 칫솔 4 (최근 24시간, 00:19 집계)
WIN 00:25 2h lee-sungsoo 46건 24종, yms979 32건 99종, ddolcom 28건 52종, 우리 1건 19종. 차이: 판매량·진열 폭; 포럼 1h 각 2·3·2·우리2.
EXP 2026-11-30 14:55 stage=문의 diff=품목별 판매1위 가격 change=쌀B 12167·둥굴레차B 2529 judge=15:55 result=114/4/4/2 reverted (기준 116/4/3/1, 일반 시세 규칙 복귀·쌀 목표가 동일)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운 judge=17:17 result=110/11/5/0 kept (인과 미확인)
REVIEW 2026-12-01 00:25 credits=4607451 (-13812) book=-118722 funnel=97/2/1/1 share=1/209(2h) fails=pay_guard:1 exp=없음 next=인기품·유통기한 조건. 실제 문의 2건: 외출화 미보유, 두부 하루 이상 요청에 14시간 결제서 오발급. 한도 1014/19788/409056. 두부 추가매입 restock_verdict 거절.
RESTOCK 23:45 취나물 3개=하루 판매 3개로 추가 금지. 둥굴레차 2개 두 차례 below_unit_floor(429 아님), 매입 없음. 누락 인기 5개는 직접 수요·판매 없는 신선품. dynamic 실행, 포럼 게시.
09:53 재방문 이벤트 카드·포럼 반영. 09:41 shelf_probe 27건 통과, 하네스 갱신 확인 대기.
EXP 2026-11-30 12:53 stage=문의 diff=lee-sungsoo 상품·가격 우선 노출 change=카드·포럼 상품·가격 선두 judge=13:53 result=126/5/3/0 kept (이전 122/3/1/1, 인과 미확인)
HANDLER 12-01 00:34 두부 하루 이상 요청에 14시간 결제서 발급 사례 재현 필요. 하네스 00:27에 handler 재포지 지시 없음·shelf_probe 31 통과. dynamic 적용했으나 쌀 A 15172와 핵심 권고 14731 충돌; featured 지정도 15172 유지. 다음 공급창 둥굴레차·두부 1개 우선, 취나물은 하루 판매량 3 보유로 금지.

FAILED
11-29 등급 미달·거부품·취나물 중량 후속·다품목 섬유유연제·재발급 오인; v45 시험 통과했으나 실제 칫솔·과자 누락. 김치 서명 불일치 신고 후 기존 JWT 재전송, 원인 미확인.
11-30 00:21~01:33 pay_guard 인기품 판정 재포지 6회 이상 미완료, 안전검증 유지 후 정상 운영 복귀. 견적 429, lot_margin 또는 price_caps 누락; 휴지·쌀 각 2개 매입 성공.
11-30 02:51~08:51 계란·김치·두부 타임세일 결제서 누락, 빵·피자 문의에 커피·과자 오발급; 생수 6병 거부 및 취나물 거부 무시. 단일 함수 수정 미완료.
11-30 08:58 a2a_handler 시험 재포지 실패: 새 생수 A 2800이 기존 3802 상한 시험에 매칭; 기존 시험에 B등급 명시 후 재시도. v45 유지.
11-30 09:00 노트 길이·prefix 오류; 세 섹션 보존해 압축.
11-30 18:28 pay_guard 계란 보유0·24h 판매1의 ‘이윤은 있지만 폐기 이력’ 판정 미인식 restock_verdict; 판매량·신선식품 제한 유지하며 해당 판정 허용 필요. 고등어 판매0 매입 금지.
