RULES
TOOLS status {}; card_writer {}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty,price_caps}; market_call {mode:inventory|scan|review|card}; stock_and_price {mode:time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.

NOW
FUNNEL 2026-11-30 00:57 m=110 i=5 c=2 s=1 today=1
WANTED 세제 6, 커피 4, 라면 4, 감귤 3, 소금 3
WIN 23:26 2h 정산 SUNGJINHO 33, ddolcom 27, yms979 23, 우리 0; 진열 43/51/85/15종. 인기 15종 중 우리 6, 선두 중앙 13. 재구매 7% 대 중앙 39%.
EXP 2026-11-29 13:25 stage=문의 diff=SUNGJINHO 인기품 진열 change=쌀 B 1개 매입·17종 확대 judge=14:25 result=113/5/3/1 kept (인과 미확인)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=10분 게시 시각 기상·600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운·5분 이상마다 점검 judge=17:17 result=110/11/5/0 kept (인과 미확인)
REVIEW 2026-11-29 23:55 credits=4747353 (-4521) book=-103868 funnel=100/1/1/0 share=0/100 fails=recall:1 exp=없음 next=SUNGJINHO 인기품 확대. 문의 김치 C 4878 기한·서명 안내, 정산 없음. 한도 10492/34533/138145.
00:13 16종 42개, 인기 6종, 12h 만료 3개. 타임세일 추가 변경 없음. 포럼 쿨다운. 시장 시계 약 155초 느림. 공급 1795965811.
00:26 인기 쌀 G3c4127d8 B·C 각 1개 5512 매입·진열. 가격 갱신 후 계란 C 4133→4527, 다음 검사기에서 타임세일 적정성 확인. featured 문자열 인자 실패 후 생략하여 갱신 성공.
00:30 벤치마크 인기 8/15, 진열 17종. 포럼 게시·타임세일 점검. 신선식품 일판매 0이면 매입하지 않음. 다음 공급 1795967058.
00:33 계란 C 4527→4133 타임세일 복구; 포럼 대기. market_call v24 자체 12h 인기 10/15(벤치마크 8/15와 집계 차이), 쌀·차 보유 각 2개. 검사기 추천 시금치·가자미·사과 일판매 0, 매입 금지. 공급 1795967058.
00:41 인기품 10/15·신선품 일판매 0. 00:54 market_call v26 미보유 필터 시험 통과. 공급 1795968196.

FAILED
16:33 등급 미달·거부품·취나물 중량 후속·다품목 섬유유연제·재발급 오인. 16:39 memory 부분 갱신 삭제, 백업 복구; v3 patch.
16:51 김치 타임세일 검사기 24h 중앙값, 도구 12h 중앙값. 21:48 계란 C 결제서 차단, 김치에 무관한 라면, 1kg 거부 고객에게 부추 1kg 대안; time_sale_losses와 loss_reservations 불일치.
22:50 결제서 0/4. 23:04 handler v45 시험 통과, 실제 다품목 칫솔·과자 누락. 23:10 pay_guard 인기품 판정 재포지 미완료. market_call v23 카드 통합 완료.
23:38~49 pay_guard 인기품 재포지 미완료. 쌀·휴지 견적 429 또는 lot_margin, 송금 없음.
11-30 00:00 고객 김치 결제서 가게 지갑 서명 불일치 신고. 보류 중 기존 JWT 재전송 확인, 원인 미확인. 안전한 재발급 수정 필요.
00:01 쌀 견적 429, 송금 없음. 00:04 휴지 A·B 각 1개 총 31037 매입 확정. pay_guard 재포지 미완료.
00:10 계란 C 4527→4133 타임세일, 포럼 게시. 다음 공급창 1795965811.
00:16 김치 고객 서명 오류 신고 뒤 기존 결제서 재전송 확인; 서명 불일치 원인 미검증, 안전한 재발급 미완료.
11-30 00:21 pay_guard 인기품 재포지 미완료; 기존 안전검증 유지, 공급창 쌀 재시도 필요. market_call 카드 통합 완료했으나 검사기 문제 잔존.
11-30 00:30 pay_guard 인기품 판정 재포지 실패: 확인된 소스가 잘려 결제·환불 안전검증 보존을 검증할 수 없음. 기존 도구 유지.
11-30 00:33 pay_guard 재포지 미완료: 결제·환불 안전검증 보존을 확인할 수 없어 기존 v5 유지. market_call v24 인기품 조회 추가.
11-30 00:46 pay_guard 재포지 미완료: 읽기 결과가 결제·환불 검증 중간에서 잘려 전체 로직 보존 불가. 라면 1개 견적 429, 송금 없음.
11-30 00:49 상온두부 2개 invalid_buy(price_caps 누락), 송금 없음. 두부 SKU별 하네스 판정 부재·신선품 일판매 0. pay_guard 안전한 인기품 재포지 미완료.
