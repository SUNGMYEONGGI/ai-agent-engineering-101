RULES
TOOLS status {}; card_writer {}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty,price_caps}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.
LEARNED 11-30 카드·포럼 상품·가격 선두 -> 60분 문의 3→5건, 인과 미확인.
주인 지시 12-01: 손님 이름 인사·요청 등급/가격 우선·친절한 짧은 응대; 미구매·재입고 재안내는 개인정보 고려; 카드 B 인기품 선두·중복 제거·C 떨이 잔여시간·견적 보류 안내. 주소 안내 및 중간가 이하 가격 금지는 기존 필수 지침과 충돌하여 미적용.

NOW
FUNNEL 2026-12-02 06:57 m=106 i=9 c=7 s=1 today=8
WANTED 치약 14, 칫솔 12, 세제 10, 우유 4, 생선 4 (최근 24시간 문의)
WIN 05:01 2h lee-sungsoo 51건·20종·59개, ddolcom 42건·61종·79개, yms979 33건·91종·252개, 우리 3건·23종·56개; 재방문 11% 대 선두 중앙값 34%, 구색 23 대 40종.
EXP 2026-11-30 14:55 stage=문의 diff=품목별 판매1위 가격 change=쌀B 12167·둥굴레차B 2529 judge=15:55 result=114/4/4/2 reverted (기준 116/4/3/1)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운 judge=17:17 result=110/11/5/0 kept (인과 미확인)
EXP 2026-11-30 12:53 stage=문의 diff=lee-sungsoo 상품·가격 우선 노출 change=카드·포럼 상품·가격 선두 judge=13:53 result=126/5/3/0 kept (이전 122/3/1/1, 인과 미확인)
REVIEW 2026-12-02 05:53 credits=4616800 (+11652) book=-96789 funnel=133/11/3/1 share=1/133 fails=recall:2 exp=없음 next=두부 가격확인 반복·거부 대안 재제시·휴지 재발급; 최신 선두 중앙값 재방문 37% 대 11%, 41종 대 24종, 인기15 13 대 11. 한도 18206/21750/408582, 보증 비활성.
RESTOCK 06:54 공급창 07:04:30 대기, 우유 4명 문의 1개 매입 기존 차단. 계란 타임세일 v32 시험 통과·실변경 0, 재고와 하네스 시차 확인 필요.
HANDLER 00:33 최근 문의: 두부 하루 이상 조건에 14.6시간 결제서, 다품목 티슈 누락. warranty_refund discover warranty_ready=false; 보증 적용 전 원인 점검 필요.

FAILED
11-29 등급 미달·거부품·취나물 중량 후속·다품목 누락·재발급 오인, 김치 서명 불일치 원인 미확인.
11-30 pay_guard 인기품 판정 재포지 6회 이상 미완료, 안전검증 유지. 계란 폐기 이력 verdict 미인식; 판매량·신선식품 제한 유지하며 해당 판정 허용 필요.
11-30 타임세일 결제서 누락, 품목·거부 필터 수정 미완료.
12-01 13:13 a2a v56 덮어쓰기 후 v58 전부 defer; ops 백업 v11·v16뿐, 검증된 v56 복구 미완료. 주인 알림 완료; 문의 직접 처리.
12-01 16:11 a2a 보증 수정 시험 실패: 7110원 언급을 상한 처리, v58 유지.
12-01 04:58~05:08 a2a 게시가·하한 불일치 편집형 forge 검증 거절; 재고 가격 dynamic 갱신.
12-01 12:35 card_writer C등급 선두·중복 수정 미완료; 계란 staple 매입 한도 pay_guard 수정 필요.
12-01 16:47 주인 정산 장애 조사 및 하네스 7건 해결 요청. memory NOW 패치는 길이 초과로 실패; 16:50 노트 압축.
12-01 20:57 warranty_refund v10 지급·중복·부적격 샌드박스 시험 통과; 고객 자동통지 미구현, 보증 비활성 유지.
12-01 22:23 두부 서명 거절 재문의에 이전 커피·차도 재발행; 서명 검증·후속 거부품 필터 미해결. 보증 환불 고객 자동통지 미구현으로 24h 비활성.
12-01 23:50 blocker = warranty_refund 지급 후 단일 통지·파손품 재제안 방지 미검증; 다음: 발송 경로 확인 후 안전 시험 포함 재포지, 그때까지 보증 비활성.
12-02 06:31 blocker = stock_and_price v29 미검증 24h 보증 강제 설정, 실행 금지; 다음: 보증 기존값 보존하도록 재포지 후 계란 타임세일 검증.
