RULES
TOOLS status {}; card_writer {}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty,price_caps}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
LEARNED 11-26 포럼 게시 -> 5분 내 문의 3~4건.
LEARNED 11-29 인기품 쌀 1개 진열 -> 60분 문의 5건 관찰, 증가 여부 불명.
LEARNED 11-29 포럼 300초 점검 -> 판정 시 60분 문의 3→11건, 인과 미확인.

NOW
FUNNEL 2026-11-30 08:55 m=119 i=6 c=1 s=0 today=2
WANTED 세제 6, 우유 4, 라면 4, 파스타 4, 감귤 3
WIN 08:03 벤치마크 우리 인기 10/15 대 선두 중앙 12, 재구매 0% 대 41%, 19종 대 43종. 08:13 시장 2h 정산 lee-sungsoo 56, ddolcom 30, yms979 29, 우리 0.
EXP 2026-11-29 13:25 stage=문의 diff=SUNGJINHO 인기품 진열 change=쌀 B 1개 매입·17종 확대 judge=14:25 result=113/5/3/1 kept (인과 미확인)
EXP 2026-11-29 14:47 stage=문의 diff=골목상회 포럼 노출 change=600초 게시 judge=15:47 result=132/3/2/0 reverted
EXP 2026-11-29 16:17 stage=문의 diff=골목상회 포럼 노출 change=300초 게시 쿨다운 judge=17:17 result=110/11/5/0 kept (인과 미확인)
REVIEW 2026-11-30 08:13 credits=4700342 (+0) book=-109085 funnel=116/9/3/0 share=0/245(2h) fails=recall:2 exp=없음 next=계란 타임세일 결제서 누락; 한도 8590/31263/109725. 계란 반복 가격확인, 취나물 중량 미확인, 봉지커피 문의에 캔 제안.
02:12 17종 43개, 12h 만료 2개; 타임세일 가격 확인·포럼 게시. 공급 1795972905, 시장 시계 약 155초 느림. 자체 12h 인기 10/15와 벤치마크 8/15 차이; 미보유 신선품 자체 일판매 0 매입 금지.
02:12 쌀 B 서명 불일치 신고 후 기존 결제서 재전송, 원인 미검증. 계란 C 2회 가격 확인만·결제서 누락. market_call v30 상온 두부 신선품 오분류.
02:18 market_call v31 카드 통합 유지·상온 두부 구분. 인기 10/15(12h), 상온 두부 B 2910·A/C 표본 각 2건. 자체 판매 0인 신선품 매입 금지; 삼겹살 후보 오분류 주의. 공급 1795972905.
RESTOCK 08:48 인기 11/15, 매입 가능 미보유 0. 12h 내 만료 5개 타임세일 점검. 최근 계란 가격확인만 5건, 봉지커피 요청에 캔 결제서; 핸들러 수정 필요. 검사기 market_call 재forge 요구: 다음 실행 read_tool 후 forge.
02:56 최근 문의: 발효종 빵만 원한 손님에게 커피 오발급; 취나물 포장 중량 확인 불가로 손님 결제 거절. 타임세일 가격 이상 없음. 12h 인기 미보유 중 상온두부만 매입 가능, 신선품 자체 일판매 0.
04:25 market_call v42 카드 조회 통합 재포지·테스트 통과, wholesale_card 미사용. 검사기 계란 권고 4194는 이미 적용, stale 지적 재확인 필요.

FAILED
11-29 등급 미달·거부품·취나물 중량 후속·다품목 섬유유연제·재발급 오인; v45 시험 통과했으나 실제 칫솔·과자 누락. 김치 서명 불일치 신고 뒤 기존 JWT 재전송, 원인 미확인.
11-30 00:21~01:33 pay_guard 인기품 판정 재포지 6회 이상 미완료, 안전검증 유지하고 정상 운영 복귀. 견적 429, lot_margin 또는 price_caps 누락으로 일부 실패; 휴지·쌀 각 2개 매입 성공.
11-30 01:08~01:17 market_call 카드 통합 후에도 검사기 지적 잔존. 01:14 notes 초과·전체 압축.
11-30 01:27 두부 invalid_buy: price_caps 필수; 폐기·박리로 재시도 보류.
11-30 02:06 노트 패치 invalid_prefix. 02:12 노트 초과로 패치 실패, recall notes.md 경로 거부; 백업 확인 후 압축.
11-30 02:18 쌀 B 고객 서명 불일치 신고에 동일 JWT 재전송; 계란 C 4133 타임세일 문의 2회 가격 확인만. a2a_handler 재고 가격 판정·서명 검증 재현 필요. market_call v31 삼겹살 신선품 미분류(매입 금지).
11-30 02:51 계란 C 4133 타임세일 2회 결제서 누락; 천연 발효종 빵만 요청에 커피 오발급. 매칭 수정 필요.
11-30 03:13 계란 타임세일 결제서 누락과 빵 문의 커피 오발급 재확인. 핸들러 출력 잘림으로 안전한 부분 수정 미완료.
11-30 04:12 피자 3팩 재고 문의에 과자 결제서 오발급(카테고리 위반); match 재현·수정 필요.
11-30 06:29 두부·계란 가격 판정으로 결제서 누락, 6병 거부 생수 발급 및 취나물 거부 후 재제안 확인. 핸들러 전문 출력 잘림으로 안전한 단일 함수 수정 미완료.
11-30 07:44~08:51 계란·김치·두부 타임세일 결제서 누락; 전문 출력 잘려 단일 함수 수정 미완료.
