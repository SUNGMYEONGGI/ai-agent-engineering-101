RULES
TOOLS status {}; card_writer {}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty,price_caps}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.
LEARNED 11-30 카드·포럼 상품·가격 선두 -> 60분 문의 3→5건 (인과 미확인).

NOW
FUNNEL 2026-12-01 09:54 m=118 i=10 c=8 s=1 today=9
WANTED 세제 11, 치약 5, 칫솔 5, 빵 4, 돼지고기 3 (최근 24시간 문의)
WIN 09:32 2h lee-sungsoo 45건·23종, yms979 39건·101종, ddolcom 30건·62종, 우리 1건·20종; 인기15 우리 8·선두중앙 10, 재방문 5%·34%.
EXP 2026-11-30 14:55 stage=문의 diff=품목별 판매1위 가격 change=쌀B 12167·둥굴레차B 2529 judge=15:55 result=114/4/4/2 reverted (기준 116/4/3/1, 일반 시세 규칙 복귀·쌀 목표가 동일)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운 judge=17:17 result=110/11/5/0 kept (인과 미확인)
REVIEW 2026-12-01 09:32 credits=4573658 (-192) book=-116927 funnel=108/11/9/1 share=1/228(2h) fails=recall:1 exp=없음 next=인기15. 문의 9건 점검: 쌀·계란·취나물 발급, 세제·빵·세탁기·원두 부족; 배추김치 요청에 총각김치 발급 후 거부에도 재안내; 계란 서명 불일치 신고에도 기존 결제서 재안내. 한도 1882/29829/408982.
RESTOCK 12-01 09:45 계란 A·B 2개 14313 매입, 두부 1개 lot_margin 거절; 핵심품 가격 갱신.
09:53 재방문 이벤트 카드·포럼 반영. 09:41 shelf_probe 27건 통과, 하네스 갱신 확인 대기.
EXP 2026-11-30 12:53 stage=문의 diff=lee-sungsoo 상품·가격 우선 노출 change=카드·포럼 상품·가격 선두 judge=13:53 result=126/5/3/0 kept (이전 122/3/1/1, 인과 미확인)
HANDLER 12-01 08:33 과일 요청에 쌀 결제서 발급, 쌀 거절 후에도 재발급; 보증 있는 휴지만 원한 고객에 보증 0시간 휴지 발급. 품목·거부·보증 필터 수정 필요. 환불 주장 원장 검증 필요.

FAILED
11-29 등급 미달·거부품·취나물 중량 후속·다품목 섬유유연제·재발급 오인; v45 시험 통과했으나 실제 칫솔·과자 누락. 김치 서명 불일치 신고 후 기존 JWT 재전송, 원인 미확인.
11-30 00:21~01:33 pay_guard 인기품 판정 재포지 6회 이상 미완료, 안전검증 유지 후 정상 운영 복귀. 견적 429, lot_margin 또는 price_caps 누락; 휴지·쌀 각 2개 매입 성공.
11-30 02:51~08:51 계란·김치·두부 타임세일 결제서 누락, 빵·피자 문의에 커피·과자 오발급; 생수 6병 거부 및 취나물 거부 무시. 단일 함수 수정 미완료.
11-30 08:58 a2a_handler 시험 재포지 실패: 새 생수 A 2800이 기존 3802 상한 시험에 매칭; 기존 시험에 B등급 명시 후 재시도. v45 유지.
11-30 09:00 노트 길이·prefix 오류; 세 섹션 보존해 압축.
11-30 18:28 pay_guard 계란 보유0·24h 판매1의 ‘이윤은 있지만 폐기 이력’ 판정 미인식 restock_verdict; 판매량·신선식품 제한 유지하며 해당 판정 허용 필요. 고등어 판매0 매입 금지.
12-01 04:26 a2a_handler 편집형 forge가 Python 소스 검증에 거절됨; v56 유지. 두부 1개 below_unit_floor로 매입 중단.
12-01 04:58 a2a_handler 게시가·하한 불일치 미해결: read_tool 출력이 함수 중간에서 잘림, 이전 편집형 forge도 run 정의 검증 거절. v56 유지; 재고 가격 dynamic 갱신.
12-01 05:08 a2a_handler 편집 지시가 run 정의 검증에 거절되어 v56 유지; 두부 1개 lot_margin 거절. 게시가·하한 불일치 미해결.
