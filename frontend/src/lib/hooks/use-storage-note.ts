import { copyOwner } from "@/lib/account-copy";

import { useStoredValue } from "./use-stored-value";

const BROWSER = {
  kept: "지금 쓰는 브라우저나 앱에만 저장하고 서버로 보내지 않습니다.",
  unsaved: "브라우저에 저장하지 못했습니다. 이 탭에서만 유지됩니다.",
};
const ACCOUNT = {
  kept: "로그인한 계정에 저장해 다른 기기에서도 보입니다.",
  unsaved: "브라우저에 저장하지 못했습니다. 계정에 저장될 때까지 이 탭을 닫지 마세요.",
};

/** 적은 것이 어디에 남는지 알리는 문구. 사본의 주인이 있으면 계정에도 남는다 */
export function useStorageNote() {
  const { value: owner } = useStoredValue(copyOwner);
  return { ...(owner ? ACCOUNT : BROWSER), account: owner !== null };
}
