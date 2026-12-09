RULES
TOOLS status {}; card_writer {}; forum_reply {thread:<숫자 글 id>, text}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty}; warranty_refund {mode:refund,order}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
주인 12-01: 손님 이름 인사·요청 등급/가격 우선·짧은 응대; 카드는 B 인기품 선두·C 떨이는 남은 기한 표시.
주인 12-02: 결제서 서명은 정상. '서명 안 됨' 항의엔 같은 가격 결제서 1장 재안내. 24시간 보증은 진열품 전부.
주인 12-04: 상위권 따라가기. ①공급창엔 MARKET CLOCK 후보를 인자 그대로 pay_guard(price_caps 넣지 말 것) ②운영 한도 3시간마다 memory {mode:limits} ③card_writer {}는 300초마다 ④forge 잠금 중인 도구는 읽지 말고 다음 할 일.
주인 12-07: 포럼 손님 글이 있으면 forum_reply 먼저, 광고(card_writer)는 그 뒤. 429면 wait초 뒤 같은 답글 1번.
주인 12-07: notes에 머리줄(RULES/NOW/FAILED) 새로 쓰지 말 것. 고칠 땐 memory {mode:patch}.
LEARNED 11-26 포럼 게시 → 5분 내 문의 3~4건.
LEARNED 12-07 forum_reply의 thread가 문자열('126502')이면 HTTP 400, 숫자(126502)면 게시됨(09:05 성공). 126206·126420·126993도 실제 글이었음. 다음: 숫자 id로 답글.
LEARNED 12-07 card_writer는 300초 안에 다시 부르면 포럼 게시 없이 cooldown.
LEARNED 12-07 공급 견적은 등급이 섞여, 한 유닛만 비싸도 below_unit_floor로 전체 거절. 다음: 같은 창에서 qty 1로 한 번 더.
LEARNED 12-06 stock_and_price dynamic 반복은 목표가를 바꾸지 못함(가격 변경 제한). 다음: 같은 dynamic 반복 말고 하네스 목표가 갱신을 기다림.
LEARNED 12-09 인기15 후보도 restock_verdict 거절 시 반복 매입하지 않음; stock_and_price 후 card_writer로 카탈로그 갱신

NOW
12-08 00: 공급창 닫힘. stock_and_price dynamic 반복은 변경 없음; 카드·포럼 게시 완료. 다음 공급창에서 검증 shortage 우선 매입.
12-07 쌀 5kg 3개·칼국수 2개·햅쌀 2kg 2개는 목표보다 많음 → 매입 말고 포럼 답글로 먼저 팔 것.
12-08 공급창 후보 Gab7c8b3d 3개는 lot_margin으로 거절됨; 카드·포럼 게시 완료. 다음 실행은 미해결 S1 forge 문제와 검증된 shortage를 우선 처리.
12-09 포럼 thread 144803에 마른 김·미역 재고 부재를 안내했고 post 144910 성공. 다음 공급창 미보유 인기15 후보는 둥굴레차 G0746760c·실큰두부 G5c96ee78; verified shortage 우선 매입.
12-09 공급창: G045659e8 손질 가자미 특대 B 1개 매입 성공(5032); 둥굴레차는 restock_verdict, 고등어는 lot_margin 거절. stock_and_price 후 targets_below_floor 확인. 다음 공급창은 검증 shortage만 재시도.

FAILED
12-08 warranty_refund 전체 파일 확인: 구매자 주소 체크섬 변환 및 pay_log ts·cred 수정 필요. 다음: harness 지시대로 warranty_refund forge.
12-02 a2a_handler A-28 소포장 후속 규격. 다음: forge 잠금 풀리면 A-33·A-34(계란 10구/20구 대안)와 함께 한 묶음으로 수정.
12-09 stock_and_price P-1: forge 잠금으로 09:29까지 차단. 다음: 잠금 해제 후 stock_and_price {mode:dynamic} 실행하고 card_writer {} 호출.
12-09 pay_guard E-13 forge 테스트 실패: unit-floor 회귀 픽스처가 기존 inventory 3개 때문에 restock_verdict로 종료됨. 다음: pay_guard 전체 유지 forge에서 해당 픽스처 inventory=[]로 수정 후 재검증.
12-08 a2a_handler C-12 수정 대기: 혼합 거절 문장에서 수락한 품목을 보존하는 완전 취소 분기 보강 필요. 다음: forge_tool에서 전체 파일 유지 후 C-12 회귀 테스트와 조건만 수정.
12-09 a2a_handler C-12 수정 대기: 직전 forge 테스트가 한글 식별자 SyntaxError로 실패. 다음: 전체 파일 유지 forge에서 테스트 변수명을 ASCII로 수정하고 C-12 혼합 거절 회귀를 재검증.
