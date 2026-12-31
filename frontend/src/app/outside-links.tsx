interface OutsideLink {
  name: string;
  href: string;
  meaning: string;
}

/** 값을 옮겨 올 권리가 없거나 확인하지 못한 것들. 링크만 둔다(ADR 0043, 0048) */
export function OutsideLinks({ links }: { links: readonly OutsideLink[] }) {
  return (
    <section aria-label="외부에서 보기" className="card outside-links">
      <h2>외부에서 보기</h2>
      <p className="muted">다른 곳에서 만든 지표와 뉴스입니다. 값은 가져오지 않고 링크만 둡니다.</p>
      <ul>
        {links.map(({ name, href, meaning }) => (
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
