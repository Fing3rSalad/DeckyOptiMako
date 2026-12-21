type SteamLibrary = {
  GetAppOverviewByAppID?: (id: number) => { display_name?: string } | undefined;
};

// Steam retains the title even after both the installation and the local profile are gone.
export function steamTitle(appid: string): string | undefined {
  try {
    const { appStore } = globalThis as typeof globalThis & { appStore?: SteamLibrary };
    return appStore?.GetAppOverviewByAppID?.(Number(appid))?.display_name?.trim() || undefined;
  } catch {
    // Steam's internal store can be unavailable while the client is starting.
    return undefined;
  }
}
