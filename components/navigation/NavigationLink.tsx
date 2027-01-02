import Link from "next/link";
import type { ReactNode } from "react";
import styles from "./NavigationLink.module.css";

export function DirectionIcon({ direction = "forward" }: { direction?: "back" | "forward" | "chevron" }) {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d={direction === "back" ? "M19 12H5m7 7-7-7 7-7" : direction === "chevron" ? "m9 6 6 6-6 6" : "M5 12h14m-7-7 7 7-7 7"} />
    </svg>
  );
}

export function NavigationLink({ href, children, direction = "back" }: {
  href: string;
  children: ReactNode;
  direction?: "back" | "forward";
}) {
  return (
    <Link href={href} className={`${styles.link} ${direction === "forward" ? styles.forward : ""}`}>
      <span className={styles.icon}><DirectionIcon direction={direction} /></span>
      <span>{children}</span>
    </Link>
  );
}
