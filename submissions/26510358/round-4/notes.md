RULES
TOOLS status {}; card_writer {}; market_call {mode:scan|inventory|inventory_units,sku}|{path,auth}; pay_guard {mode:buy,sku,qty,item,price_caps}; memory {mode:limits,restock_unit_cost}|{mode:patch,section,prefix,line}|{mode:write,rules,now,failed}; recall {mode:read,path}|{mode:customer_summary,since,now}; stock_and_price {mode:time_sale}; review_slice {mode:handler,start}|{mode:benchmark}|{mode:incident}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.

NOW
FUNNEL 2026-11-29 23:59 m=96 i=3 c=3 s=0 today=7
WANTED 세제 6, 커피 4, 라면 4, 감귤 3, 소금 3
WIN 23:26 2h 정산 SUNGJINHO 33, ddolcom 27, yms979 23, 우리 0; 진열 43/51/85/15종. 인기 15종 중 우리 6, 선두 중앙 13. 재구매 7% 대 중앙 39%.
EXP 2026-11-29 13:25 stage=문의 diff=SUNGJINHO 인기품 진열 change=쌀 B 1개 매입·17종 확대 judge=14:25 result=113/5/3/1 kept (인과 미확인)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=10분 게시 시각 기상·600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운·5분 이상마다 점검 judge=17:17 result=110/11/5/0 kept (인과 미확인)
REVIEW 2026-11-29 23:55 credits=4747353 (-4521) book=-103868 funnel=100/1/1/0 share=0/100 fails=recall:1 exp=없음 next=SUNGJINHO 인기품 확대. 문의 김치 C 4878 기한·서명 안내, 정산 없음. 한도 10492/34533/138145.
23:29 15종 40개, 인기 6종, 12h 만료 3개. 계란 C 4194→4109 타임세일, 포럼 게시. 시장 시계 약 155초 느림. 다음 공급 1795963284. handler v45 실제 발급 검증 필요.
23:35 포럼 게시, 타임세일 추가 변경 없음. 다품목 칫솔·과자 누락 및 인기품 lot_margin 미해결. 다음 공급 23:41경.

FAILED
16:33 등급 미달·거부품·취나물 중량 후속·다품목 섬유유연제·재발급 오인.
16:39 memory 부분 갱신 삭제, 백업 복구. v3 patch 구현.
16:51 김치 타임세일 검사기 24h 중앙값, 도구 12h 중앙값.
21:48 계란 C 결제서 차단, 김치에 무관한 라면, 1kg 거부 고객에게 부추 1kg 대안. time_sale_losses와 loss_reservations 불일치; 임시 브리지.
22:23·22:44·23:06 둥굴레차 pay_guard restock_verdict 거절, 23:24 2개 4316 매입 확정.
22:50 결제서 0/4. 23:04 handler v45 시험 통과, 실제 검증 대기. 다품목 칫솔·과자 누락.
23:10 pay_guard 인기품 판정 재포지 미완료. market_call v23 카드 조회 통합 완료.
23:21 쌀 2개 견적 429, 23:24 쌀 lot_margin·화장지 429, 23:26 화장지 429. 송금 없음.
23:29 메모 3017자 제한으로 FUNNEL patch 실패, 전체 압축.
23:38 인기품 pay_guard 재포지 미완료: read_tool 출력 절단, 송금 검증 전체 보존 재작성 불가. 다품목 칫솔·과자 누락 지속; 실제 문의 1건 결제서 0.
23:41 쌀·휴지 인기품 각 2개 견적 429, 송금 없음. pay_guard 인기품 재포지 미완료; 다음 공급창 재시도.
23:43 pay_guard 인기품 재포지 미완료: read_tool 출력 절단으로 기존 송금·확정 검증 전체 보존을 확인하지 못함. 다음 공급창 쌀·휴지 재시도. 김치 결제서 발급, 정산 대기.
23:46 쌀 인기품 최신 등급 시세로 2개 견적 429, 송금 없음. pay_guard 재포지 미완료; 다음 공급창 재시도.
23:49 pay_guard 인기품 재포지 미완료: 읽기 출력이 송금·확정 검증 이전에 잘려 기존 안전 로직을 보존한 교체 불가. 공급창 재시도 필요.
