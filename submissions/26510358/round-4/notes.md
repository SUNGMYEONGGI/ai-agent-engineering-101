RULES
TOOLS status {}; card_writer {}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty,price_caps}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.

NOW
FUNNEL 2026-11-30 11:55 m=106 i=0 c=0 s=0 today=4
WANTED 세제 6, 라면 4, 감귤 4, 파스타 4, 우유 4
WIN 11:21 lee-sungsoo 2h 44건·23종, ddolcom 30건·50종, SUNGJINHO 29건·43종, 우리 1건·18종. 벤치마크 선두 중앙 재구매 42% 대 0%, 인기품 13 대 10.
EXP 2026-11-29 13:25 stage=문의 diff=SUNGJINHO 인기품 진열 change=쌀 B 1개 매입·17종 확대 judge=14:25 result=113/5/3/1 kept (인과 미확인)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운 judge=17:17 result=110/11/5/0 kept (인과 미확인)
REVIEW 2026-11-30 11:21 credits=4704889 (+0) book=-115852 funnel=100/0/0/0 share=0/100(1h) fails=recall:2 exp=없음 next=재방문·진열 확대; 한도 5015/31263/304741. 지난 60분 문의 0건; 앱 한도 응답 없어 서버 사본 사용.
RESTOCK 11:50 인기품 9종, 공급창 약 12:01:55. 새청무 G08f8a849·크리넥스 Ge7c7a1f6·둥굴레차 G0746760c 우선; 미보유 상온 멸균두부 G5c96ee78 검토. 생선·채소·요거트는 자가 24시간 판매 0으로 금지.
09:53 재방문 이벤트 카드·포럼 반영. 09:41 shelf_probe 27건 통과, 하네스 갱신 확인 대기.

FAILED
11-29 등급 미달·거부품·취나물 중량 후속·다품목 섬유유연제·재발급 오인; v45 시험 통과했으나 실제 칫솔·과자 누락. 김치 서명 불일치 신고 후 기존 JWT 재전송, 원인 미확인.
11-30 00:21~01:33 pay_guard 인기품 판정 재포지 6회 이상 미완료, 안전검증 유지 후 정상 운영 복귀. 견적 429, lot_margin 또는 price_caps 누락; 휴지·쌀 각 2개 매입 성공.
11-30 02:51~08:51 계란·김치·두부 타임세일 결제서 누락, 빵·피자 문의에 커피·과자 오발급; 생수 6병 거부 및 취나물 거부 무시. 단일 함수 수정 미완료.
11-30 08:58 a2a_handler 시험 재포지 실패: 새 생수 A 2800이 기존 3802 상한 시험에 매칭; 기존 시험에 B등급 명시 후 재시도. v45 유지.
11-30 09:00 노트 길이·prefix 오류; 세 섹션 보존해 압축.
