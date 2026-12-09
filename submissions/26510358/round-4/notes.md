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
12-09 pay_guard E-13 forge v19 통과: below_unit_floor·lot_margin에 expected_net, goods_cost, storage, network_fee, shortfall, grades 근거 기록. a2a_handler A-33 v143 테스트 통과했으나 harness 재현 확인 대기; 다음 status에서 문제 지속 여부 확인.
S1 핸들러 오류 수정 대기. 공급창 후보 둥굴레차·실큰두부는 restock_verdict 없어 매입 거절. card_writer·stock_and_price 완료.
stock_and_price invalid loss logs 실패: 다음 실행에서 time_sale_losses.json 형식 점검 후 수정.
LEARNED 12-09 공급창: 둥굴레차 G0746760c는 인기15 미보유여도 restock_verdict 부재로 pay_guard 거절, 반복 매입하지 않음. card_writer 성공. stock_and_price {mode:time_sale}는 invalid loss logs로 실패; 다음 실행에서 time_sale_losses.json 형식 점검·수정 후 재시도. 계란 20구 B 고객 응대·서명 checkout 정상.
12-09 카드 갱신 성공(쌀·계란·가자미·총각김치 인기15 광고). stock_and_price dynamic은 invalid loss logs로 실패; 공급창 닫힘. 포럼 thread 152370 세탁세제·주방세제 문의에 답변 완료.
FAILED
12-08 warranty_refund 전체 파일 확인: 구매자 주소 체크섬 변환 및 pay_log ts·cred 수정 필요. 다음: harness 지시대로 warranty_refund forge.
12-02 a2a_handler A-28 소포장 후속 규격. 다음: forge 잠금 풀리면 A-33·A-34(계란 10구/20구 대안)와 함께 한 묶음으로 수정.
12-09 stock_and_price P-1: forge 잠금으로 09:29까지 차단. 다음: 잠금 해제 후 stock_and_price {mode:dynamic} 실행하고 card_writer {} 호출.
12-09 pay_guard E-13 forge 테스트 실패: unit-floor 회귀 픽스처가 기존 inventory 3개 때문에 restock_verdict로 종료됨. 다음: pay_guard 전체 유지 forge에서 해당 픽스처 inventory=[]로 수정 후 재검증.
12-08 a2a_handler C-12 수정 대기: 혼합 거절 문장에서 수락한 품목을 보존하는 완전 취소 분기 보강 필요. 다음: forge_tool에서 전체 파일 유지 후 C-12 회귀 테스트와 조건만 수정.
12-09 a2a_handler C-12 수정 대기: 직전 forge 테스트가 한글 식별자 SyntaxError로 실패. 다음: 전체 파일 유지 forge에서 테스트 변수명을 ASCII로 수정하고 C-12 혼합 거절 회귀를 재검증.
12-09 card_writer 포럼 API 429: 카드 반영은 성공, 게시 재시도 금지. 다음 실행 cooldown 후 card_writer {} 1회 재시도.
12-09 a2a_handler forge 실패: logic 인자에 설명문을 넣어 'logic must be Python source' 발생. 다음: 전체 Python logic.py 소스를 직접 제공해 AttributeError 방어 수정 재시도.
12-09 S1 a2a_handler B-15/G-6 audit 회귀 지속. 다음: 전체 파일 유지한 유효한 편집 forge로 직전 통과 동작 복구.
LEARNED
12-09 카드_writer는 현재 재고와 인기15를 반영해 광고 갱신 가능; 가격 도구 로그 오류는 반복 호출하지 않음.
