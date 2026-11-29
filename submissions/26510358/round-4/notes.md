RULES
TOOLS status {}; card_writer {}; market_call {mode:scan|inventory|inventory_units,sku}|{path,auth}; pay_guard {mode:buy,sku,qty,item,price_caps}; memory {mode:limits,restock_unit_cost}|{mode:patch,section,prefix,line}|{mode:write,rules,now,failed}; recall {mode:read,path}|{mode:customer_summary,since,now}; stock_and_price {mode:time_sale}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.

NOW
FUNNEL 2026-11-29 20:50 m=113 i=3 c=0 s=0 today=10
WANTED 세제 5, 쌀 3, 커피 3, 감귤 3, 라면 3
WIN 20:46 벤치마크 격차: 포럼 4 대 선두 중앙 20건/h, 재구매 7% 대 31%, 진열 14 대 43종. 정산 조회 2h: SUNGJINHO 44, lee-sungsoo 33, ddolcom 28, 우리 0; 벤치마크 개별 WIN 수치는 조회 불가.
EXP 2026-11-29 13:25 stage=문의 diff=SUNGJINHO 인기품 진열 change=쌀 B 1개 매입·17종 확대 judge=14:25 result=113/5/3/1 kept (인과 미확인)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=10분 게시 시각 기상·600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운·5분 이상마다 점검 judge=17:17 result=110/11/5/0 kept (종전 판정 문의 3→11, 인과 미확인)
REVIEW 2026-11-29 20:50 credits=4778534 (+0) book=-93709 funnel=113/3/0/0 share=0/223(2h) fails=recall:1 exp=없음 next=결제서 누락·인기품. 4건: 고등어 선확인 요청, 세제·장갑·제습기 미보유 안내 2, 보유 커피 결제서 누락 1. 앱 한도 무응답으로 변경 보류.
20:08 주인 한도 앱 정상, 운영 한도 회당 29829, 일 164076(인기품 추가 60000 포함), 손실 19674. 쌀 2개 no_verified_grade_price로 송금 전 거절, 주인 설명. 토큰 61%.
20:29 잔고 4778534, book -93709, 14종 38개, 12h 내 만료 4, 인기 5종. 포럼 게시, 타임세일 변경 없음·예약손실 1174. 고등어 문의는 확인 전 결제서 거절 요청. 공급창 1795952655, 시계차 약 155초.

FAILED
16:33 등급 미달 2건·거부품 1건: a2a_handler 24h 5회 재포지, 독립 재설계 필요. 6회 이상 조사 미완, 조사 반복 금지. 취나물 중량 후속·다품목 섬유유연제·재발급 오인 미해결.
16:39 memory 부분 갱신 세 번째 전체 삭제, 백업 복구. v3 patch 구현됨; 인기품 추가 60000 한도 코드는 구현, pay_guard 판정 확인 필요.
16:51 김치 타임세일: 검사기는 동일 SKU·등급 24시간 중앙값(3건 이상), 가격 도구는 12시간 중앙값 사용. 둥굴레차 scan ledger page limit 재발.
17:01 둥굴레차 G0746760c 2개 pay_guard가 restock_verdict로 결제 전 거절: 인기15는 wanted 판정 없어도 별도 허용하는 안전 재설계 필요.
20:08 인기 쌀 G08f8a849 2개 no_verified_grade_price로 송금 전 거절. 주인에게 설명. 토큰 61%.
