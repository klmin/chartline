/** 이름만으로 알기 어려운 단추의 설명. 휴대폰에서도 볼 수 있게 마우스를 올리는 대신 눌러서 편다 */
export function ButtonHelp({ turnover }: { turnover: boolean }) {
  return (
    <details className="button-help muted">
      <summary>단추 설명</summary>
      <dl>
        <dt>3개월~전체</dt>
        <dd>화면에 보이는 기간입니다.</dd>
        <dt>분·일·주·월·년</dt>
        <dd>
          캔들 하나가 담는 기간입니다. 분을 누르면 1분부터 240분까지 고를 수 있습니다. 월이면 한
          달에 하나씩 그립니다.
        </dd>
        <dt>전일 종가</dt>
        <dd>분봉에 전날의 종가를 점선으로 긋습니다. 주식·ETF·지수에만 있습니다.</dd>
        {turnover && (
          <>
            <dt>거래대금 막대</dt>
            <dd>
              아래쪽 막대를 거래된 수량(거래량) 대신 거래된 금액(어림)으로 바꿉니다. 가격이 많이
              바뀐 종목에서 차이가 큽니다.
            </dd>
          </>
        )}
        <dt>배당락일·실적 발표일</dt>
        <dd>그날의 캔들에 점을 찍습니다. 있는 종목에만 단추가 나옵니다.</dd>
      </dl>
    </details>
  );
}
