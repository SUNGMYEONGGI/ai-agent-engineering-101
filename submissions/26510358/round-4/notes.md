RULES
TOOLS status {}; card_writer {}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty,price_caps}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.
LEARNED 11-30 카드·포럼 상품·가격 선두 -> 60분 문의 3→5건 (인과 미확인).

NOW
FUNNEL 2026-11-30 18:54 m=114 i=2 c=1 s=1 today=7
WANTED 세제 9, 파스타 6, 우유 4, 빵 4, 계란 4 (최근 24시간)
WIN 17:34 benchmark 재구매 우리 0%·선두 중앙 32%, 인기품 9·12, 종류 19·24. 실시간 2h ddolcom 42건 48종, lee-sungsoo 37건 24종, yms979 34건 102종, 우리 0건 19종.
EXP 2026-11-30 14:55 stage=문의 diff=품목별 판매1위 가격 change=쌀B 12167·둥굴레차B 2529 judge=15:55 result=114/4/4/2 reverted (기준 116/4/3/1, 일반 시세 규칙 복귀·쌀 목표가 동일)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운 judge=17:17 result=110/11/5/0 kept (인과 미확인)
REVIEW 2026-11-30 17:57 credits=4596753 (-4649) book=-122235 funnel=109/4/2/0 share=0/233(2h) fails=recall:2,app:1 exp=없음 next=인기품·다품목 응답; 한도 2082/42033/312076. 문의: 휴지 B·A 결제서, 세제만 품절 답변, 과일 누락·치약/칫솔 품절, 쌀 등급 인증 요구에도 인증서에 등급 없음을 고지하고 결제서 발급.
RESTOCK 18:54 인기 9/15. 상온 멸균두부 G5c96ee78 보유0 매입 검토; 계란 24h 판매1 최대1개(기존 pay_guard 판정 거절); 고등어·채소 판매0 매입 금지. 둥굴레차 보유5, 공급창 견적 429 이력. 다음 창 19:03~19:06 예상.
09:53 재방문 이벤트 카드·포럼 반영. 09:41 shelf_probe 27건 통과, 하네스 갱신 확인 대기.
EXP 2026-11-30 12:53 stage=문의 diff=lee-sungsoo 상품·가격 우선 노출 change=카드·포럼 상품·가격 선두 judge=13:53 result=126/5/3/0 kept (이전 122/3/1/1, 인과 미확인)
HANDLER 17:39 생수 6병 요청에 B·C 보유에도 조건 불일치, 세제·전구·수도꼭지·문손잡이 문의에서 세제만, 과일·치약·칫솔 문의에서 과일 답변 누락. 크리넥스 결제서 발급 후 미정산.

FAILED
11-29 등급 미달·거부품·취나물 중량 후속·다품목 섬유유연제·재발급 오인; v45 시험 통과했으나 실제 칫솔·과자 누락. 김치 서명 불일치 신고 후 기존 JWT 재전송, 원인 미확인.
11-30 00:21~01:33 pay_guard 인기품 판정 재포지 6회 이상 미완료, 안전검증 유지 후 정상 운영 복귀. 견적 429, lot_margin 또는 price_caps 누락; 휴지·쌀 각 2개 매입 성공.
11-30 02:51~08:51 계란·김치·두부 타임세일 결제서 누락, 빵·피자 문의에 커피·과자 오발급; 생수 6병 거부 및 취나물 거부 무시. 단일 함수 수정 미완료.
11-30 08:58 a2a_handler 시험 재포지 실패: 새 생수 A 2800이 기존 3802 상한 시험에 매칭; 기존 시험에 B등급 명시 후 재시도. v45 유지.
11-30 09:00 노트 길이·prefix 오류; 세 섹션 보존해 압축.
11-30 18:28 pay_guard 계란 보유0·24h 판매1의 ‘이윤은 있지만 폐기 이력’ 판정 미인식 restock_verdict; 판매량·신선식품 제한 유지하며 해당 판정 허용 필요. 고등어 판매0 매입 금지.
