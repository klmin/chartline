import { useSyncExternalStore } from "react";

import { accountStatus, NO_STATUS } from "@/lib/account-status";

export const useAccountStatus = () =>
  useSyncExternalStore(accountStatus.subscribe, accountStatus.current, () => NO_STATUS);
