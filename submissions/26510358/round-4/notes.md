RULES
TOOLS status {}; card_writer {}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty,price_caps}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.
LEARNED 11-30 카드·포럼 상품·가격 선두 -> 60분 문의 3→5건 (인과 미확인).

NOW
FUNNEL 2026-11-30 16:57 m=110 i=3 c=2 s=0 today=7
WANTED 세제 8, 파스타 6, 우유 4, 빵 4, 계란 4 (24시간 검사기)
WIN 16:33 benchmark 재구매 우리 0%·선두 중앙 31%, 인기품 9·11, 종류 19·23. 실시간 2h lee-sungsoo 54건 23종, ddolcom 37건 48종, 아마-ZONE 21건 12종, 우리 3건 19종.
EXP 2026-11-30 14:55 stage=문의 diff=품목별 판매1위 가격 change=쌀B 12167·둥굴레차B 2529 judge=15:55 result=114/4/4/2 reverted (기준 116/4/3/1, 일반 시세 규칙 복귀·쌀 목표가 동일)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운 judge=17:17 result=110/11/5/0 kept (인과 미확인)
REVIEW 2026-11-30 16:44 credits=4601402 (-5025) book=-121522 funnel=117/2/2/0 share=3/238(2h) fails=recall:2,app:1,pay_guard:1 exp=없음 next=인기품 보충·서명 확인; 한도 2082/42033/326923. 문의: 쌀 C 보류했으나 기존 결제서 재안내, 둥굴레차 서명 거절에도 기존 결제서 재안내. 상온두부 매입 invalid_buy, 미송금.
RESTOCK 16:57 인기15 8종. 17:06:43 공급창: 상온 멸균두부 G5c96ee78 2개 우선, 계란 Gab7c8b3d 최대 1개. 고등어·쌈채소는 우리 하루 판매 0으로 매입 금지. 쌀 B 12061 반영.
09:53 재방문 이벤트 카드·포럼 반영. 09:41 shelf_probe 27건 통과, 하네스 갱신 확인 대기.
EXP 2026-11-30 12:53 stage=문의 diff=lee-sungsoo 상품·가격 우선 노출 change=카드·포럼 상품·가격 선두 judge=13:53 result=126/5/3/0 kept (이전 122/3/1/1, 인과 미확인)
HANDLER 16:52 둥굴레차 C 2159 서명 거절 신고 후 기존 결제서 재안내, 실제 서명 오류 미검증. 생수·세제·치약·칫솔 문의에는 결제서 없음. 쌀 B 목표가 12078 반영.

FAILED
11-29 등급 미달·거부품·취나물 중량 후속·다품목 섬유유연제·재발급 오인; v45 시험 통과했으나 실제 칫솔·과자 누락. 김치 서명 불일치 신고 후 기존 JWT 재전송, 원인 미확인.
11-30 00:21~01:33 pay_guard 인기품 판정 재포지 6회 이상 미완료, 안전검증 유지 후 정상 운영 복귀. 견적 429, lot_margin 또는 price_caps 누락; 휴지·쌀 각 2개 매입 성공.
11-30 02:51~08:51 계란·김치·두부 타임세일 결제서 누락, 빵·피자 문의에 커피·과자 오발급; 생수 6병 거부 및 취나물 거부 무시. 단일 함수 수정 미완료.
11-30 08:58 a2a_handler 시험 재포지 실패: 새 생수 A 2800이 기존 3802 상한 시험에 매칭; 기존 시험에 B등급 명시 후 재시도. v45 유지.
11-30 09:00 노트 길이·prefix 오류; 세 섹션 보존해 압축.
