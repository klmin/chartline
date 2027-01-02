// 차트 70%, 로그인 확인 15%, 저장한 데이터 조회 15%. SLOW 를 켜면 6초 걸리는 요청을 5초에 2건 더한다
import http from "k6/http";
import { Counter } from "k6/metrics";

const BASE = "http://127.0.0.1:8080";
const CODES = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "JPM", "KO", "005930.KS", "000660.KS"];
const tokens = open("/work/tokens.txt").trim().split("\n");
const bad = new Counter("bad"); // 200 이 아닌 응답
const duration = __ENV.DURATION;

const scenarios = {
  mix: {
    executor: "constant-arrival-rate",
    exec: "mix",
    rate: Number(__ENV.RATE),
    timeUnit: "1s",
    duration,
    preAllocatedVUs: 200,
    maxVUs: 600,
  },
};
if (__ENV.SLOW)
  scenarios.slow = {
    executor: "constant-arrival-rate",
    exec: "slow",
    rate: 2,
    timeUnit: "5s",
    duration,
    preAllocatedVUs: 20,
  };

export const options = {
  scenarios,
  summaryTrendStats: ["med", "p(95)", "p(99)", "max"],
  // 통과 기준이 아니라 종류마다 응답 시간을 따로 남기려고 둔다
  thresholds: Object.fromEntries(
    ["chart", "me", "data", "slow"].map((n) => [`http_req_duration{n:${n}}`, ["max>=0"]]),
  ),
};

const below = (n) => Math.floor(Math.random() * n);
const pick = (items) => items[below(items.length)];
const address = () => `10.${below(255)}.${below(255)}.${below(255)}`; // 한 사람의 요청 수 제한에 걸리지 않게 한다

function get(path, n, headers = {}) {
  const response = http.get(BASE + path, {
    headers: { "X-Forwarded-For": address(), ...headers },
    tags: { n },
    timeout: "60s",
  });
  if (response.status !== 200) {
    bad.add(1);
    console.error(`BAD ${new Date().toISOString()} ${n} ${response.status}`);
  }
}

export function mix() {
  const Cookie = `__Host-session=${pick(tokens)}`;
  const turn = Math.random();
  if (turn < 0.7) get(`/api/symbols/${pick(CODES)}/chart?sr=true&buy=true`, "chart");
  else if (turn < 0.85) get("/api/auth/me", "me", { Cookie });
  else get("/api/me/data", "data", { Cookie });
}

export function slow() {
  get(`/api/symbols/TSLA/chart?from=2025-0${1 + below(9)}-1${below(9)}&x=${Math.random()}`, "slow");
}
