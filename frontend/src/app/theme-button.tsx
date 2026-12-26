"use client";

import { useEffect } from "react";

import { useTheme } from "@/lib/hooks/use-theme";
import { themeChoice } from "@/lib/theme";

/** 밝은 화면과 어두운 화면을 바꾸고 기억한다. 다른 탭에서 바꾼 것도 따라간다 */
export function ThemeButton() {
  const theme = useTheme();
  // 고른 것이 바뀌어도 theme 은 그대로일 수 있어(운영체제와 같은 화면을 고름) 그릴 때마다 맞춘다
  useEffect(() => {
    const { dataset } = document.documentElement;
    const choice = themeChoice.current().value;
    if (choice) dataset.theme = choice;
    else delete dataset.theme;
  });

  const next = theme === "dark" ? "light" : "dark";
  return (
    <button type="button" onClick={() => themeChoice.update(() => next)}>
      {next === "dark" ? "☾ 어둡게" : "☀ 밝게"}
    </button>
  );
}
