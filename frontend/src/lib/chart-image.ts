import { CHART_FONT, type ChartColors } from "@/lib/chart-colors";

const MARGIN = 12;
const TITLE_HEIGHT = 32; // CSS 픽셀
const LINE_HEIGHT = 20;

/** 차트 그림 위에 제목과 범례를 적는다. 화면의 범례는 캔버스 밖에 있어 그림에 없다. scale 은 캔버스 픽셀 ÷ CSS 픽셀 */
export function withHeader(
  chart: HTMLCanvasElement,
  title: string,
  legend: readonly { label?: string; color: string }[],
  colors: Pick<ChartColors, "background" | "text">,
  scale: number,
): HTMLCanvasElement {
  const image = document.createElement("canvas");
  const context = image.getContext("2d");
  if (!context) return chart;
  const width = chart.width / scale - MARGIN * 2;
  const legendFont = `12px ${CHART_FONT}`;
  context.font = legendFont;
  let [x, row] = [0, 0];
  const labels = legend.flatMap(({ label, color }) => {
    if (!label) return [];
    const size = context.measureText(label).width;
    if (x > 0 && x + size > width) [x, row] = [0, row + 1];
    const placed = { label, color, x: MARGIN + x, y: TITLE_HEIGHT + row * LINE_HEIGHT + 10 };
    x += size + MARGIN;
    return [placed];
  });
  // 소수 픽셀 자리에 그리면 차트가 번진다
  const header = Math.round((TITLE_HEIGHT + (row + 1) * LINE_HEIGHT) * scale);

  image.width = chart.width; // 크기를 바꾸면 글꼴·배율이 처음으로 돌아간다
  image.height = chart.height + header;
  context.fillStyle = colors.background;
  context.fillRect(0, 0, image.width, image.height);
  context.drawImage(chart, 0, header);
  context.scale(scale, scale);
  context.fillStyle = colors.text;
  context.font = `600 14px ${CHART_FONT}`;
  context.fillText(title, MARGIN, 20, width);
  context.font = legendFont;
  for (const { label, color, x, y } of labels) {
    context.fillStyle = color;
    context.fillText(label, x, y);
  }
  return image;
}

export function download(image: HTMLCanvasElement, name: string) {
  image.toBlob((blob) => {
    if (!blob) return;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = name;
    link.click();
    // 바로 지우면 저장을 시작하기 전에 사라지는 브라우저가 있다
    setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
  }, "image/png");
}
