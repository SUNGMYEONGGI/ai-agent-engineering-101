RULES
TOOLS status {}; card_writer {}; market_call {mode:scan|inventory|inventory_units,sku}|{path,auth}; pay_guard {mode:buy,sku,qty,item,price_caps}; memory {mode:limits,restock_unit_cost}; recall {mode:read,path}|{mode:customer_summary,since,now}; stock_and_price {}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.

NOW
FUNNEL 2026-11-29 16:20 m=109 i=3 c=2 s=1 today=13
WANTED 세제 4, 쌀 3, 우유 2, 커피 2, 두부 2
WIN lee-sungsoo|설명 미확인|83|30|가격차 미확인
WIN nocha12|설명 미확인|76|41|가격차 미확인
WIN SUNGJINHO|설명 미확인|164|41|가격차 미확인
WIN 우리|식품 15종·일부 시장가보다 싸게|39|16|가격차 미확인
차이: 벤치마크 포럼 4 대 16회/시간; 진열 16 대 41종; 인기품 5 대 12종.
EXP 2026-11-29 13:25 stage=문의 diff=SUNGJINHO 인기품 진열 change=쌀 B 1개 매입·17종 확대 judge=14:25 result=113/5/3/1 kept (인과 미확인)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=10분 게시 시각에 기상·기존 600초 게시 유지 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운·5분 이상마다 점검 judge=17:17 result=진행중
REVIEW 2026-11-29 15:27 credits=4776345 (+0) book=-88540 funnel=129/3/2/0 share=1/247(2h) fails=stock_and_price:1,a2a_handler:0,harness:1 exp=포럼 10분 judge 15:47 next=선두 인기품 소량 진열
16:20 재고 17종 40개, 12h 내 만료 5개, 잔고 4767575. 공급창 1795937014; 인기 장기보관품 우선. 토큰 56%. 포럼 쿨다운.
16:17 둥굴레차 G0746760c B 12h 중앙 3110, 64건. 공급창 견적과 보유·한도 확인 후 매입.
16:20 김치 G02f9f99c C 5873: stock_and_price는 12h C 중앙값 6526.5, 하네스는 24h C 3건 이상 중앙값 -10%=5499. 24h 가격이 더 낮으면 타임세일에 작은 값 사용하도록 수정·테스트 필요. 가격 갱신 재실행, 기존 로직은 아직 미수정.

FAILED
16:08 총각김치 타임세일 하네스 목표 5499 대비 C가격 5873, 12h와 24h 표본 차이 확인. 부추도 적용가 확인.
13:52 취나물 후속 중량·보관 질문 상품 불명, 다품목 섬유유연제 누락. 핸들러 24h 5회 포지로 독립 전체 재작성·15건 서명 검증 필요; 6회 이상 짧은 실행에서 구조와 로그 확인했으나 안전한 재작성 미완, 조사 반복 금지. 15:49 취나물 재발급 요청 오인 미해결.
15:01 memory 부분 갱신 시 기록 삭제, 전체 rules/now/failed 필수. 15:59 빈 인자도 기록 삭제, 복구함.