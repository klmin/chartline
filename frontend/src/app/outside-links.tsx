const LINKS = [
  {
    name: "CNN 공포탐욕지수",
    href: "https://edition.cnn.com/markets/fear-and-greed",
    meaning: "투자 심리를 0(공포)~100(탐욕)으로 나타냅니다. 시황 탭의 시장 심리와 다른 지표입니다.",
  },
  {
    name: "FRED 하이일드 스프레드",
    href: "https://fred.stlouisfed.org/series/BAMLH0A0HYM2",
    meaning: "신용이 낮은 회사채가 국채보다 이자를 얼마나 더 주는지. 불안할수록 커집니다.",
  },
  {
    name: "Cboe 풋콜 비율",
    href: "https://www.cboe.com/us/options/market_statistics/daily/",
    meaning:
      "내릴 때 버는 옵션(풋)을 오를 때 버는 옵션(콜)으로 나눈 거래량. 클수록 조심스럽습니다.",
  },
  {
    name: "Trading Economics 경제 캘린더",
    href: "https://tradingeconomics.com/calendar",
    meaning: "지표마다 시장 예상치를 함께 보여 줍니다(영어).",
  },
  {
    name: "Investing.com",
    href: "https://www.investing.com/",
    meaning: "경제 캘린더(Economic Calendar) 메뉴에서 시장 예상치를 볼 수 있습니다(영어).",
  },
  {
    name: "야후 파이낸스 뉴스",
    href: "https://finance.yahoo.com/news/",
    meaning: "미국 증시와 경제 뉴스(영어).",
  },
] as const;

/** 값을 옮겨 올 권리가 없거나 확인하지 못한 것들. 링크만 둔다(ADR 0043) */
export function OutsideLinks() {
  return (
    <section aria-label="외부에서 보기" className="card outside-links">
      <h2>외부에서 보기</h2>
      <p className="muted">다른 곳에서 만든 지표와 뉴스입니다. 값은 가져오지 않고 링크만 둡니다.</p>
      <ul>
        {LINKS.map(({ name, href, meaning }) => (
          <li key={href}>
            <a href={href} target="_blank" rel="noreferrer">
              {name}
            </a>
            <small>{meaning}</small>
          </li>
        ))}
      </ul>
    </section>
  );
}
