"""자주 찾는 종목의 한글 이름. 야후 검색은 한글을 받지 않아(ADR 0025) 이 목록이 없으면 "엔비디아"를 찾을 수 없고,
인증키가 없으면 "삼성전자"도 찾을 수 없다. 전체 목록이 아니다 — 국내 전체는 KrxListingSource 가 맡는다.

한 줄에 `코드 이름, 별칭...`. 코드가 틀리면 다른 회사의 차트가 열리므로 고친 뒤 live 테스트를 돌린다
(uv run pytest -m live). 2026-12-26 에 모든 코드의 회사 이름을 야후와 맞춰 봤다."""

from app.market.fixed import FixedEntry
from app.market.schemas import Symbol, SymbolKind

_SUFFIX = {"KOSPI": ".KS", "KOSDAQ": ".KQ"}

_TABLE: tuple[tuple[str, SymbolKind, str], ...] = (
    (
        "KOSPI",
        "stock",
        """
        005930 삼성전자
        005935 삼성전자우
        000660 SK하이닉스
        373220 LG에너지솔루션
        207940 삼성바이오로직스
        005380 현대차, 현대자동차
        000270 기아
        068270 셀트리온
        105560 KB금융
        055550 신한지주
        035420 NAVER, 네이버
        035720 카카오
        012450 한화에어로스페이스
        329180 HD현대중공업
        028260 삼성물산
        012330 현대모비스
        005490 POSCO홀딩스, 포스코홀딩스
        051910 LG화학
        006400 삼성SDI
        086790 하나금융지주
        138040 메리츠금융지주
        316140 우리금융지주
        042660 한화오션
        009540 HD한국조선해양
        010140 삼성중공업
        034020 두산에너빌리티
        015760 한국전력, 한전
        032830 삼성생명
        000810 삼성화재
        259960 크래프톤
        003550 LG
        066570 LG전자
        034730 SK
        096770 SK이노베이션
        017670 SK텔레콤, SKT
        030200 KT
        033780 KT&G, 케이티앤지
        009150 삼성전기
        018260 삼성에스디에스, 삼성SDS
        010130 고려아연
        003670 포스코퓨처엠
        402340 SK스퀘어
        064350 현대로템
        047810 한국항공우주, KAI
        079550 LIG Defense&Aerospace, LIG넥스원
        272210 한화시스템
        267260 HD현대일렉트릭
        042700 한미반도체
        010120 LS ELECTRIC, 엘에스일렉트릭, LS일렉트릭
        003490 대한항공
        011200 HMM
        090430 아모레퍼시픽
        352820 하이브
        323410 카카오뱅크
        377300 카카오페이
        024110 기업은행
        000100 유한양행
        128940 한미약품
        326030 SK바이오팜
        036570 NC, 엔씨소프트
        251270 넷마블
        086280 현대글로비스
        003230 삼양식품
        097950 CJ제일제당
        139480 이마트
        004020 현대제철
        000720 현대건설
        009830 한화솔루션
        010950 S-Oil, 에쓰오일
        011070 LG이노텍
        034220 LG디스플레이
        051900 LG생활건강
        271560 오리온
        """,
    ),
    (
        "KOSPI",
        "etf",
        """
        069500 KODEX 200, 코덱스 200
        360750 TIGER 미국S&P500, 타이거 미국S&P500
        133690 TIGER 미국나스닥100, 타이거 미국나스닥100
        122630 KODEX 레버리지, 코덱스 레버리지
        252670 KODEX 200선물인버스2X, 곱버스
        """,
    ),
    (
        "KOSDAQ",
        "stock",
        """
        247540 에코프로비엠
        086520 에코프로
        196170 알테오젠
        028300 HLB, 에이치엘비
        277810 레인보우로보틱스
        035900 JYP Ent., JYP엔터테인먼트, 제이와이피
        041510 에스엠, SM엔터테인먼트
        263750 펄어비스
        293490 카카오게임즈
        068760 셀트리온제약
        145020 휴젤
        214150 클래시스
        058470 리노공업
        403870 HPSP
        240810 원익IPS
        039030 이오테크닉스
        141080 리가켐바이오
        000250 삼천당제약
        357780 솔브레인
        122870 와이지엔터테인먼트, YG엔터테인먼트
        """,
    ),
    (
        "NASDAQ",
        "stock",
        """
        AAPL 애플
        MSFT 마이크로소프트
        NVDA 엔비디아
        GOOGL 알파벳 A, 구글
        GOOG 알파벳 C, 구글
        AMZN 아마존
        META 메타, 페이스북
        TSLA 테슬라
        AVGO 브로드컴
        NFLX 넷플릭스
        AMD AMD, 에이엠디
        INTC 인텔
        QCOM 퀄컴
        MU 마이크론
        AMAT 어플라이드 머티어리얼즈
        LRCX 램리서치
        ASML ASML, 에이에스엠엘
        ARM ARM, 암홀딩스
        TXN 텍사스 인스트루먼트
        ADBE 어도비
        CSCO 시스코
        COST 코스트코
        PEP 펩시코, 펩시
        SBUX 스타벅스
        PLTR 팔란티어
        COIN 코인베이스
        MSTR 스트래티지, 마이크로스트래티지
        SMCI 슈퍼마이크로컴퓨터
        CRWD 크라우드스트라이크
        PANW 팔로알토 네트웍스
        PYPL 페이팔
        ABNB 에어비앤비
        MRNA 모더나
        AMGN 암젠
        GILD 길리어드
        BKNG 부킹홀딩스
        MAR 메리어트
        RIVN 리비안
        LCID 루시드
        HOOD 로빈후드
        SOFI 소파이
        WMT 월마트
        GM 제너럴모터스
        SHOP 쇼피파이
        """,
    ),
    (
        "NASDAQ",
        "etf",
        """
        QQQ 인베스코 QQQ, 나스닥100 ETF
        TQQQ 프로셰어즈 TQQQ, 나스닥100 3배 ETF
        """,
    ),
    (
        "NYSE",
        "stock",
        """
        BRK-B 버크셔 해서웨이 B
        JPM JP모건 체이스, 제이피모건
        V 비자
        MA 마스터카드
        LLY 일라이 릴리
        UNH 유나이티드헬스
        JNJ 존슨앤드존슨
        PFE 화이자
        MRK 머크
        KO 코카콜라
        MCD 맥도날드
        NKE 나이키
        DIS 디즈니
        HD 홈디포
        PG 프록터 앤드 갬블, P&G
        XOM 엑슨모빌
        CVX 셰브론
        BA 보잉
        CAT 캐터필러
        GE GE 에어로스페이스
        LMT 록히드마틴
        F 포드
        BAC 뱅크오브아메리카
        WFC 웰스파고
        GS 골드만삭스
        MS 모건스탠리
        C 씨티그룹
        ORCL 오라클
        IBM IBM, 아이비엠
        CRM 세일즈포스
        NOW 서비스나우
        SNOW 스노우플레이크
        UBER 우버
        TSM TSMC, 대만반도체
        NVO 노보 노디스크
        BABA 알리바바
        CPNG 쿠팡
        RBLX 로블록스
        T AT&T
        VZ 버라이즌
        IONQ 아이온큐
        OKLO 오클로
        """,
    ),
    (
        "NYSE Arca",
        "etf",
        """
        SPY SPDR S&P 500 ETF
        VOO 뱅가드 S&P 500 ETF
        SOXL 디렉시온 반도체 3배 ETF, 속슬
        SCHD 슈왑 미국 배당 ETF, 슈드
        """,
    ),
)


def _entries(market: str, kind: SymbolKind, rows: str) -> list[FixedEntry]:
    entries = []
    for row in rows.strip().splitlines():
        code, names = row.strip().split(" ", 1)
        name, *aliases = names.split(", ")
        symbol = Symbol(code=code + _SUFFIX.get(market, ""), name=name, market=market, kind=kind)
        entries.append(FixedEntry(symbol, tuple(aliases)))
    return entries


POPULAR_ENTRIES: tuple[FixedEntry, ...] = tuple(
    entry for table in _TABLE for entry in _entries(*table)
)
