"use client";

import { useEffect } from "react";

/** Next.js scrolls to hash targets but does not restore focus on navigation. */
export function TopicHashFocus() {
  useEffect(() => {
    const hash = window.location.hash;
    if (!hash.startsWith("#topic-")) return;
    const target = document.getElementById(hash.slice(1));
    if (!target?.matches("article[tabindex='-1']")) return;

    // Do not interrupt a learner who has already focused another control.
    if (document.activeElement !== document.body && document.activeElement !== document.documentElement) return;
    target.focus({ preventScroll: true });
  }, []);

  return null;
}
