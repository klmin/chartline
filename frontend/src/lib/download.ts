/** 브라우저의 내려받기로 저장한다 */
export function saveFile(content: Blob, name: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(content);
  link.download = name;
  link.click();
  // 바로 지우면 저장을 시작하기 전에 사라지는 브라우저가 있다
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
}
