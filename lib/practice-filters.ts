import { tracks } from "./catalog";

export const levels = ["All", "Easy", "Medium", "Hard"] as const;
export type Level = (typeof levels)[number];
export type Filters = { track: string; search: string; review: boolean; level: Level };

/** Get the first value for each filter on both the server and the client. */
export function readFilters(params: Pick<URLSearchParams, "get">): Filters {
  const requested = params.get("track");
  return {
    track: tracks.find(track => track === requested) ?? "All",
    level: levels.find(level => level === params.get("level")) ?? "All",
    search: (params.get("q") ?? "").slice(0, 120),
    review: params.get("missed") === "1",
  };
}

/** Update only the parameters owned by the practice-library filters. */
export function writeFilters(query: string, { track, search, review, level }: Filters): string {
  const params = new URLSearchParams(query);
  if (track === "All") params.delete("track");
  else params.set("track", track);
  if (level === "All") params.delete("level");
  else params.set("level", level);
  const term = search.trim();
  if (term) params.set("q", term);
  else params.delete("q");
  if (review) params.set("missed", "1");
  else params.delete("missed");
  return params.toString();
}
