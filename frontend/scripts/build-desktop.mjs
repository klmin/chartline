// PC 앱용 정적 빌드(ADR 0020). 화면과 API 가 같은 주소라 그 주소를 넣어 빌드한다.
// 주소는 backend/app/desktop/site.py 의 ORIGIN 과 같아야 한다. 다르면 앱이 켜지지 않는다.
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";

const next = createRequire(import.meta.url).resolve("next/dist/bin/next");
const { status } = spawnSync(process.execPath, [next, "build"], {
  stdio: "inherit",
  env: {
    ...process.env,
    NEXT_PUBLIC_API_BASE_URL: "http://127.0.0.1:18765",
    CHARTLINE_DIST_DIR: "out-desktop",
  },
});
process.exit(status ?? 1);
