RULES
TOOLS status {}; card_writer {}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty,price_caps}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.

NOW
FUNNEL 2026-11-30 10:58 m=106 i=0 c=0 s=0 today=4
WANTED 세제 6, 라면 4, 감귤 4, 파스타 4, 우유 4
WIN 08:03 벤치마크 우리 인기 10/15 대 선두 중앙 12, 재구매 0% 대 41%, 19종 대 43종. 08:13 시장 2h 정산 lee-sungsoo 56, ddolcom 30, yms979 29, 우리 0.
EXP 2026-11-29 13:25 stage=문의 diff=SUNGJINHO 인기품 진열 change=쌀 B 1개 매입·17종 확대 judge=14:25 result=113/5/3/1 kept (인과 미확인)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운 judge=17:17 result=110/11/5/0 kept (인과 미확인)
REVIEW 2026-11-30 10:19 credits=4704889 (+2085) book=-108701 funnel=130/6/3/1 share=1/130(1h) fails=recall:1 exp=없음 next=재방문·진열 확대; 한도 8590/31263/304741. 문의 6: 귤·두부 결제 보류 요청 준수, 된장·유제품 결품, 취나물·김치·계란 결제서, 10~15구 계란 결품. 두부 타임세일 816 확인 후 일반 가격 갱신이 858 표시, 재확인 필요.
RESTOCK 10:58 공급창 11:03 무렵. 둥굴레차 1개 보유, 다음 창 우선 보충; 김치는 신선품 24시간 판매 1개·보유 2개라 매입 금지. 쌀 B 목표가 13254 적용. 카드가 실재고 B 2개 대신 A만 노출: 다음 실행 read_tool card_writer 후 판매 가능 재고와 시장가 확인해 B 13254원 표시하도록 수정.
09:53 재방문 이벤트 카드·포럼 반영. 09:41 shelf_probe 27건 통과, 하네스 갱신 확인 대기.

FAILED
11-29 등급 미달·거부품·취나물 중량 후속·다품목 섬유유연제·재발급 오인; v45 시험 통과했으나 실제 칫솔·과자 누락. 김치 서명 불일치 신고 후 기존 JWT 재전송, 원인 미확인.
11-30 00:21~01:33 pay_guard 인기품 판정 재포지 6회 이상 미완료, 안전검증 유지 후 정상 운영 복귀. 견적 429, lot_margin 또는 price_caps 누락; 휴지·쌀 각 2개 매입 성공.
11-30 02:51~08:51 계란·김치·두부 타임세일 결제서 누락, 빵·피자 문의에 커피·과자 오발급; 생수 6병 거부 및 취나물 거부 무시. 단일 함수 수정 미완료.
11-30 08:58 a2a_handler 시험 재포지 실패: 새 생수 A 2800이 기존 3802 상한 시험에 매칭; 기존 시험에 B등급 명시 후 재시도. v45 유지.
11-30 09:00 노트 길이·prefix 오류; 세 섹션 보존해 압축.
