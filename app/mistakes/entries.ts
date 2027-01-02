import { catalog, type Question } from "@/lib/catalog";
import { localDateString, loadReviewQueue, saveReviewQueue } from "@/lib/review-queue";

export const categories = [
  "Concept gap", "Calculation", "Wrong approach", "Time management",
  "Careless mistake", "Forgotten formula", "Other",
] as const;

export type Entry = {
  category: typeof categories[number];
  note: string;
  resolved: boolean;
};

export function notebookPrefix(userId?: string) {
  return "openflow.mistakes.v1:" + (userId ?? "guest") + ":";
}

export function parseEntry(raw: string | null): Entry | null {
  if (raw === null) return null;
  try {
    const item = JSON.parse(raw);
    if (item && categories.includes(item.category) && typeof item.note === "string" &&
        item.note.length <= 1000 && typeof item.resolved === "boolean") {
      return { category: item.category, note: item.note, resolved: item.resolved };
    }
  } catch { /* Ignore a damaged entry without hiding the others. */ }
  return null;
}

const known = new Set(catalog.map(q => q.id));

// Re-read before adding. Never replace a damaged or newer queue format with an empty one.
export function queueExercise(q: Question) {
  const { entries, warning } = loadReviewQueue(known);
  if (warning) return warning;
  const existing = entries.find(e => e.id === q.id);
  if (existing) return "Already scheduled for " + existing.dueDate + ".";
  const error = saveReviewQueue([...entries, { id: q.id, dueDate: localDateString(), streak: 0 }]);
  return error || "Added for review today.";
}
