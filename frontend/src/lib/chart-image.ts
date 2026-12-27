import { CHART_FONT, type ChartColors } from "@/lib/chart-colors";

const HEADER = 52; // 제목과 범례를 적는 높이(CSS 픽셀)
const MARGIN = 12;

/** 차트 그림 위에 제목과 범례를 적는다. 화면의 범례는 캔버스 밖에 있어 그림에 없다. scale 은 캔버스 픽셀 ÷ CSS 픽셀 */
export function withHeader(
  chart: HTMLCanvasElement,
  title: string,
  legend: readonly { label?: string; color: string }[],
  colors: Pick<ChartColors, "background" | "text">,
  scale: number,
): HTMLCanvasElement {
  const image = document.createElement("canvas");
  image.width = chart.width;
  image.height = chart.height + HEADER * scale;
  const context = image.getContext("2d");
  if (!context) return chart;
  context.fillStyle = colors.background;
  context.fillRect(0, 0, image.width, image.height);
  context.drawImage(chart, 0, HEADER * scale);

  context.scale(scale, scale);
  context.fillStyle = colors.text;
  context.font = `600 14px ${CHART_FONT}`;
  context.fillText(title, MARGIN, 20, image.width / scale - MARGIN * 2);
  context.font = `12px ${CHART_FONT}`;
  let x = MARGIN;
  for (const { label, color } of legend) {
    if (!label) continue;
    context.fillStyle = color;
    context.fillText(label, x, 42);
    x += context.measureText(label).width + MARGIN;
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
