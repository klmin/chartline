import Link from "next/link";

import { SymbolSearch } from "./symbol-search";

const COMMODITIES = [
  { code: "CL=F", name: "WTI 원유" },
  { code: "GC=F", name: "금" },
  { code: "SI=F", name: "은" },
];

export default function Home() {
  return (
    <main>
      <h1>chartline</h1>
      <SymbolSearch />
      <nav aria-label="원자재">
        <ul>
          {COMMODITIES.map((c) => (
            <li key={c.code}>
              <Link href={{ pathname: "/chart", query: { code: c.code } }}>
                {c.name} <small>{c.code}</small>
              </Link>
            </li>
          ))}
        </ul>
      </nav>
    </main>
  );
}
