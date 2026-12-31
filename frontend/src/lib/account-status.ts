/** owner 가 있으면 그 사람이 적은 것이 들어 있다. 다른 사람에게 보이지 않는다 */
export type Notice = { text: string; owner?: string };

export type AccountStatus = {
  /** 브라우저에 적어 둔 것을 계정에 합칠지 묻는 중 */
  asking: boolean;
  /** 계정과 맞추고 있는지. 아직 모르면 null */
  syncing: boolean | null;
  /** 계정에 저장하지 못하고 있는 까닭. 저장하면 사라진다 */
  stuck: string | null;
  /** 닫을 때까지 남는 알림 */
  notices: readonly Notice[];
};

export const NO_STATUS: AccountStatus = { asking: false, syncing: null, stuck: null, notices: [] };

/** 화면에 알릴 로그인과 동기화의 상태. 이 탭에만 있다(useSyncExternalStore 의 저장소) */
export function createAccountStatus() {
  let status = NO_STATUS;
  const listeners = new Set<() => void>();
  const set = (next: Partial<AccountStatus>) => {
    status = { ...status, ...next };
    listeners.forEach((notify) => notify());
  };
  return {
    current: () => status,
    set,
    tell: (text: string, owner?: string) => {
      if (!status.notices.some((notice) => notice.text === text && notice.owner === owner))
        set({ notices: [...status.notices, { text, owner }] });
    },
    dismiss: (notice: Notice) =>
      set({ notices: status.notices.filter((other) => other !== notice) }),
    subscribe: (notify: () => void) => {
      listeners.add(notify);
      return () => {
        listeners.delete(notify);
      };
    },
  };
}

export const accountStatus = createAccountStatus();
