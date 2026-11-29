RULES
TOOLS status {}; card_writer {}; market_call {mode:scan|inventory|inventory_units,sku}|{path,auth}; pay_guard {mode:buy,sku,qty,item,price_caps}; memory {mode:limits,restock_unit_cost}; recall {mode:read,path}|{mode:customer_summary,since,now}; stock_and_price {}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.

NOW
FUNNEL 2026-11-29 16:58 m=112 i=12 c=7 s=1 today=13
WANTED 세제 4, 쌀 3, 감귤 3, 우유 2, 커피 2
WIN nocha12 42/43종; lee-sungsoo 36/31종; ddolcom 만물상 31/51종; 우리 1/17종 (2h, 16:45)
차이 16:35 벤치마크: 진열 17 대 중앙값 41, 재구매 14% 대 29%, 인기품 7 대 13.
EXP 2026-11-29 13:25 stage=문의 diff=SUNGJINHO 인기품 진열 change=쌀 B 1개 매입·17종 확대 judge=14:25 result=113/5/3/1 kept (인과 미확인)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=10분 게시 시각 기상·600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운·5분 이상마다 점검 judge=17:17 result=진행중
REVIEW 2026-11-29 16:48 credits=4767575 (-8770) book=-88508 funnel=103/11/7/1 share=1/245(2h,16:45) fails=stock_and_price:1,a2a_handler:0 exp=포럼 300초 judge 17:17 next=선두 인기품 소량 진열; 문의 11건 검토, 낮은 등급·거부품 재발 방지 미해결; 한도 16741/31254/156122, 기본 매입 96122.
16:39 잔고 4767575 book -88508 재고 17종 40개, 12h 내 만료 5개, 토큰 57%. 포럼 쿨다운. 다음 공급창 1795938082. 둥굴레차 원가 하한 거절; 쌀 보유=하루 판매. 신선식품 투기 금지.
16:39 리뷰 문의 9건 검토: B 이상에 C, 거부 생수 결제서; 중량 후속 오응답. 원본 벤치마크·한도·REVIEW 미완. app_owner_limits 불응 기본값, 이번 실행 재호출 금지.
16:42 포럼 게시, memory v3 섹션 patch 테스트 통과. 리뷰·한도 갱신 미완; 김치 타임세일 5499 미반영. 공급창 상태 재확인 필요.
16:45 리뷰 미완: app_owner_limits 확인 28658/477634/620924, 한도 갱신 필요. 김치 5499 타임세일·인기품 매입 미완. 2h 시장 245 우리 1, 선두 nocha12 42/43종, lee-sungsoo 36/31종, ddolcom 31/51종. 포럼 쿨다운.
16:54 stock_and_price v14: 김치 C 5873→5499 타임세일 적용, 단위 LOSS 별도 기록; 다음 공급창 17:02:12. 포럼 게시 완료, 5분 뒤 확인.

FAILED
16:39 김치 G02f9f99c 타임세일 5873→5499 미반영: 12h 등급 중앙값과 하네스 24h 기준 불일치. stock_and_price 재설계 필요. scan 둥굴레차 ledger page limit.
16:33 등급 미달 2건·거부품 1건: a2a_handler 24h 5회 재포지, 독립 재설계 필요. 6회 이상 조사 미완, 조사 반복 금지. 취나물 중량 후속·다품목 섬유유연제·재발급 오인 미해결.
16:39 memory 부분 갱신 세 번째 전체 삭제, 백업 복구. 현재 세 섹션 모두 전달 필수. limits 인기품 추가 60000 미반영, 수정 필요.
16:35 유지 실험 LEARNED 없음: 문의 5건 관찰만으로 증가나 인과 미확인.
16:51 김치 타임세일 미해결: 검사기는 동일 SKU·등급 24시간 중앙값(3건 이상), 가격 도구는 12시간 중앙값 사용. 둥굴레차 scan ledger page limit 재발. 다음 공급창 매입 준비 필요.
