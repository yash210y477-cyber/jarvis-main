type Ask = (reason: string) => Promise<boolean>;

let host: Ask | null = null;

export function setPcPermissionHost(ask: Ask | null) {
  host = ask;
}

/** Ask the user before JARVIS uses their PC. True when they allow it. */
export async function requestPcPermission(reason: string): Promise<boolean> {
  if (!host) return false;
  return host(reason);
}
