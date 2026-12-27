import { CHART_FONT, type ChartColors } from "@/lib/chart-colors";

const MARGIN = 12;
const TITLE_HEIGHT = 32; // CSS 픽셀
const LINE_HEIGHT = 20;

type Piece = { text: string; color: string };

/** 왼쪽부터 놓고 폭을 넘으면 줄을 바꾼다. 자리는 CSS 픽셀 */
function flow(context: CanvasRenderingContext2D, pieces: Piece[], gap: number, width: number) {
  let [x, row] = [0, 0];
  const placed = pieces.map((piece) => {
    const size = context.measureText(piece.text).width;
    if (x > 0 && x + size > width) [x, row] = [0, row + 1];
    const at = { ...piece, x: MARGIN + x, y: row * LINE_HEIGHT + 10 };
    x += size + gap;
    return at;
  });
  return { placed, height: pieces.length > 0 ? (row + 1) * LINE_HEIGHT : 0 };
}

/**
 * 차트 그림 위에 제목과 범례를, 아래에 계산 근거를 적는다. 화면에서는 캔버스 밖에 있어 그림에 없다.
 * scale 은 캔버스 픽셀 ÷ CSS 픽셀
 */
export function annotate(
  chart: HTMLCanvasElement,
  {
    title,
    legend,
    notes,
  }: {
    title: string;
    legend: readonly { label?: string; color: string }[];
    notes: readonly string[];
  },
  colors: Pick<ChartColors, "background" | "text">,
  scale: number,
): HTMLCanvasElement {
  const image = document.createElement("canvas");
  const context = image.getContext("2d");
  if (!context) return chart;
  const width = chart.width / scale - MARGIN * 2;
  const font = `12px ${CHART_FONT}`;
  context.font = font;
  const labels = legend.flatMap(({ label, color }) => (label ? [{ text: label, color }] : []));
  const top = flow(context, labels, MARGIN, width);
  const space = context.measureText(" ").width;
  const bottom = notes.map((note) =>
    flow(
      context,
      note.split(" ").map((text) => ({ text, color: colors.text })),
      space,
      width,
    ),
  );
  // 소수 픽셀 자리에 그리면 차트가 번진다
  const header = Math.round((TITLE_HEIGHT + top.height) * scale);
  const footer = bottom.reduce((sum, { height }) => sum + height, 0);

  image.width = chart.width; // 크기를 바꾸면 글꼴·배율이 처음으로 돌아간다
  image.height = header + chart.height + Math.round((footer && footer + MARGIN) * scale);
  context.fillStyle = colors.background;
  context.fillRect(0, 0, image.width, image.height);
  context.drawImage(chart, 0, header);
  context.scale(scale, scale);
  context.fillStyle = colors.text;
  context.font = `600 14px ${CHART_FONT}`;
  context.fillText(title, MARGIN, 20, width);
  context.font = font;
  let y = TITLE_HEIGHT;
  const write = ({ placed, height }: ReturnType<typeof flow>) => {
    for (const piece of placed) {
      context.fillStyle = piece.color;
      context.fillText(piece.text, piece.x, y + piece.y);
    }
    y += height;
  };
  write(top);
  y = (header + chart.height) / scale + MARGIN / 2;
  bottom.forEach(write);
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
