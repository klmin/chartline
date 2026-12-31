/** 뉴욕 연준의 금리를 보이는 곳마다 둔다. 뉴욕 연준이 정한 문구라 옮기거나 줄이지 않는다 */
export function NewYorkFedNotice() {
  return (
    <p lang="en" className="notice">
      The Effective Federal Funds Rate data is subject to the{" "}
      <a href="https://www.newyorkfed.org/privacy/termsofuse" target="_blank" rel="noreferrer">
        Terms of Use
      </a>{" "}
      posted at newyorkfed.org. The New York Fed is not responsible for publication of the Effective
      Federal Funds Rate data by chartline, does not sanction or endorse any particular
      republication, and has no liability for your use.
    </p>
  );
}
