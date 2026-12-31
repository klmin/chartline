import type { Metadata } from "next";

import styles from "./privacy.module.css";

export const metadata: Metadata = {
  title: "개인정보 처리방침",
  description: "chartline 이 무엇을 왜 보관하고 언제 지우는지",
};

/** 실제로 하는 일만 적는다. 보관하는 것, 쿠키, 로그, 백업 기간을 바꾸면 여기도 고친다(ADR 0038) */
export default function PrivacyPage() {
  return (
    <main className={styles.page}>
      <h1>개인정보 처리방침</h1>

      <section className="card">
        <h2>로그인하지 않을 때</h2>
        <p>
          관심종목, 내 가격, 보유 종목, 메모, 판 기록은 이 브라우저에만 저장합니다. 서버에는 시세를
          받을 종목 코드와 검색어처럼 화면을 그리는 데 필요한 것만 보냅니다.
        </p>
      </section>

      <section className="card">
        <h2>로그인하면 보관하는 것</h2>
        <ul>
          <li>
            <strong>회원 식별값과 닉네임.</strong> 인증 서버가 알려 준 값입니다. 누구의 기록인지
            구분하고 화면에 이름을 보이는 데 씁니다. 이메일은 요청하지 않습니다.
          </li>
          <li>
            <strong>로그인 세션과 로그아웃에 쓰는 토큰.</strong> 로그인을 유지하고, 로그아웃할 때
            인증 서버에서도 로그아웃하는 데 씁니다.
          </li>
          <li>
            <strong>관심종목, 내 가격, 보유 종목, 메모, 판 기록.</strong> 다른 기기에서도 같은 것을
            보는 데 씁니다. 손익은 서버가 아니라 브라우저에서 계산합니다.
          </li>
          <li>
            <strong>처음 로그인한 때, 로그인한 때, 마지막으로 고친 때.</strong> 세션을 끝내고 여러
            기기에서 고친 것을 맞추는 데 씁니다.
          </li>
        </ul>
        <p>차트 설정과 최근 본 종목 같은 화면 설정은 로그인해도 브라우저에만 둡니다.</p>
      </section>

      <section className="card">
        <h2>보관하는 곳과 기간</h2>
        <p>서울 리전의 Google Cloud 서버에 둡니다.</p>
        <ul>
          <li>
            로그인 세션은 7일이 지나면 쓸 수 없습니다. 로그아웃하면 바로 지우고, 기간이 지난 것은 그
            뒤에 누군가 로그인할 때 지웁니다.
          </li>
          <li>회원 식별값, 닉네임, 적어 둔 것은 직접 지울 때까지 둡니다.</li>
          <li>
            서버를 되살리려고 하루 한 번 백업 사본을 만들어 7일 둡니다. 지운 것도 그동안은 사본에
            남습니다.
          </li>
        </ul>
        <p>서버를 관리하는 사람은 저장된 내용을 볼 수 있습니다.</p>
      </section>

      <section className="card">
        <h2>로그인한 브라우저에 남는 것</h2>
        <ul>
          <li>
            빨리 보이고 연결이 끊겨도 쓸 수 있게 적어 둔 것의 사본을 브라우저에 둡니다. 로그아웃하면
            지웁니다.
          </li>
          <li>
            로그아웃하지 않고 7일이 지나 로그인이 끝나면 사본이 그대로 남습니다. 여럿이 쓰는
            컴퓨터에서는 꼭 로그아웃하세요.
          </li>
          <li>
            서버에 보내지 못한 채 로그인한 사람이 바뀌면, 보내지 못한 것을 그 사람이 다시 로그인할
            때까지 브라우저에 따로 둡니다. 브라우저 설정에서 이 사이트의 데이터를 지우면 사라집니다.
          </li>
        </ul>
      </section>

      <section className="card">
        <h2>안전하게 지키는 방법</h2>
        <ul>
          <li>주고받는 것은 HTTPS 로 암호화하고, 서버의 디스크와 백업 사본도 암호화해 둡니다.</li>
          <li>데이터베이스는 인터넷에서 접속할 수 없고, 서버에는 허락된 관리자만 들어갑니다.</li>
          <li>로그인 세션은 원래 값을 두지 않고, 되돌릴 수 없게 바꾼 값만 둡니다.</li>
        </ul>
      </section>

      <section className="card">
        <h2>지우는 방법</h2>
        <p>
          메뉴의 &ldquo;내 데이터 지우기&rdquo;를 누르면 chartline 서버에 둔 것을 모두 바로
          지웁니다. klmin.dev 계정은 남습니다.
        </p>
        <p>
          로그인하지 않고 브라우저에만 둔 것은 브라우저 설정에서 이 사이트의 데이터를 지우면
          사라집니다.
        </p>
      </section>

      <section className="card">
        <h2>쿠키</h2>
        <p>로그인에만 쓰고, 광고나 방문 분석에는 쓰지 않습니다.</p>
        <ul>
          <li>
            <code>__Host-login</code>: 로그인을 시작한 브라우저가 맞는지 확인합니다. 로그인이 끝나면
            지우고, 끝내지 않아도 10분 뒤 사라집니다.
          </li>
          <li>
            <code>__Host-session</code>: 로그인을 유지합니다. 7일 뒤 사라집니다.
          </li>
        </ul>
        <p>
          브라우저에서 쿠키를 막으면 로그인할 수 없지만, 로그인하지 않고 쓰는 데는 문제없습니다.
        </p>
      </section>

      <section className="card">
        <h2>접속 기록</h2>
        <ul>
          <li>
            화면을 열면 IP 주소, 브라우저 종류, 연 주소와 시각이 Google Cloud 의 로그에 30일 동안
            남습니다. 차트의 주소에는 종목 코드가 들어 있습니다. 이 로그는 서울이 아니라 Google 이
            정한 지역에 저장되어 국외일 수 있습니다.
          </li>
          <li>
            시세를 받거나 적어 둔 것을 저장하는 요청은 접속 기록으로 남기지 않습니다. 한 사람이 너무
            많이 요청하지 못하게 IP 주소별로 횟수만 서버 메모리에서 잠깐 셉니다.
          </li>
          <li>저장하다 오류가 나면 그 내용의 일부가 서버의 오류 로그에 남을 수 있습니다.</li>
        </ul>
      </section>

      <section className="card">
        <h2>다른 곳에 보내는 것</h2>
        <p>
          시세와 종목 검색은 chartline 서버가 Yahoo Finance 같은 제공처에 대신 요청합니다. 종목
          코드와 검색어만 보내고, IP 주소나 닉네임처럼 누구인지 알 수 있는 것은 보내지 않습니다.
        </p>
      </section>

      <section className="card">
        <h2>계정과 비밀번호</h2>
        <p>
          계정과 비밀번호는 <a href="https://auth.klmin.dev">auth.klmin.dev</a> 가 맡고, 그쪽의
          방침을 따릅니다. chartline 은 비밀번호를 받지 않습니다.
        </p>
      </section>

      <section className="card">
        <h2>문의</h2>
        <p>
          보관한 것을 보거나 고치거나 지워 달라는 요청과 그 밖의 문의는 chartline 개인정보 담당(
          <a href="mailto:help@klmin.dev">help@klmin.dev</a>)이 받습니다.
        </p>
      </section>
    </main>
  );
}
