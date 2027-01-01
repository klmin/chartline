/** 브라우저의 내려받기로 저장한다 */
export function saveFile(content: Blob, name: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(content);
  link.download = name;
  link.click();
  // 바로 지우면 저장을 시작하기 전에 사라지는 브라우저가 있다
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
}

/** 아이폰의 홈 화면에 설치한 앱은 내려받기가 말없이 되지 않을 수 있어(WebKit 275288) 공유 창으로 건넨다 */
export async function handOver(file: File) {
  const installed = "standalone" in navigator && navigator.standalone === true;
  if (!installed || !navigator.canShare?.({ files: [file] })) return saveFile(file, file.name);
  try {
    await navigator.share({ files: [file] });
  } catch (error) {
    // 사용자가 창을 닫은 것은 실패가 아니다
    if (!(error instanceof DOMException && error.name === "AbortError")) saveFile(file, file.name);
  }
}
