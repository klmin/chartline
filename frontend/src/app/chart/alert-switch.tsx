import { useState } from "react";

import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { useWatchlist } from "@/lib/hooks/use-watchlist";
import { myPrices } from "@/lib/my-prices";
import { ALERT_CODES_MAX, alertsOn, waitingCodes } from "@/lib/price-alerts";

import { PushSwitch } from "./push-switch";

const permissionNow = () =>
  typeof Notification === "undefined" ? "unsupported" : Notification.permission;

/** 내 가격 알림을 켜고 끈다. 브라우저는 누른 순간에만 알림을 허락받을 수 있다 */
export function AlertSwitch() {
  const { value: on } = useStoredValue(alertsOn);
  const { value: prices } = useStoredValue(myPrices);
  const { items: watched } = useWatchlist();
  const [permission, setPermission] = useState(permissionNow);
  const toggle = async () => {
    alertsOn.update((now) => !now);
    if (on || permissionNow() !== "default") return;
    setPermission(await Notification.requestPermission());
  };
  const left = on ? waitingCodes(prices ?? {}, watched ?? []).length - ALERT_CODES_MAX : 0;
  return (
    <>
      <button type="button" className="toggle" aria-pressed={on === true} onClick={toggle}>
        닿으면 알리기
      </button>
      {on && (
        <p className="muted">
          모든 종목의 내 가격을 1분마다 보고, 가격마다 한 번 화면에 알립니다. 앱이나 탭을 끄면
          알리지 않습니다. 잠깐 닿았다 돌아온 것은 놓칠 수 있고, 예전에 적어 방향을 모르는 가격은
          다시 적어야 합니다.
          {permission === "granted"
            ? " 윈도우 알림도 띄웁니다."
            : " 이 브라우저에서 알림을 허락하지 않아 윈도우 알림은 뜨지 않습니다."}
        </p>
      )}
      <PushSwitch topic="prices" />
      {left > 0 && (
        <p>
          {ALERT_CODES_MAX}종목까지 지켜봅니다. 관심종목을 먼저 보고 {left}종목은 보지 못합니다.
        </p>
      )}
    </>
  );
}
