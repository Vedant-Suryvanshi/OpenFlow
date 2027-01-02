import { expect, test, type Page } from "@playwright/test";

const track = (page: Page) => page.getByRole("combobox", { name: "Track" });
const search = (page: Page) => page.getByRole("searchbox", { name: "Find an exercise" });
const difficulty = (page: Page) => page.getByRole("combobox", { name: "Difficulty" });
const missed = (page: Page) => page.getByRole("checkbox", { name: "Missed questions" });
const budget = (page: Page) => page.getByRole("link", { name: /Find a pair within the exact budget/ });

async function openGuestLibrary(page: Page, url: string) {
  await page.goto(url);
  await expect(page.getByText(/Progress saved in this browser/)).toHaveText(/^\d+ of/);
}

test("applies shared URL filters on the first render", async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, javaScriptEnabled: false });
  try {
    const page = await context.newPage();
    await page.goto("/dashboard?track=DSA&q=budget&missed=0&level=Easy");
    await expect(difficulty(page)).toHaveValue("Easy");
    await expect(track(page)).toHaveValue("DSA");
    await expect(search(page)).toHaveValue("budget");
    await expect(missed(page)).not.toBeChecked();
    await expect(budget(page)).toBeVisible();
    await expect(page.locator(".list li")).toHaveCount(1);
  } finally {
    await context.close();
  }
});

test("hydrates a shared missed-question link using this browser's answers", async ({ page }) => {
  await page.addInitScript(() =>
    localStorage.setItem("openflow.practice.v1", JSON.stringify({ "restored-price": 0, "joint-work": 0 })),
  );
  await page.goto("/dashboard?track=Aptitude&q=original+price&missed=1&level=Medium");
  await expect(difficulty(page)).toHaveValue("Medium");
  await expect(track(page)).toHaveValue("Aptitude");
  await expect(search(page)).toHaveValue("original price");
  await expect(missed(page)).toBeChecked();
  await expect(page.getByRole("link", { name: /Recover the original price.*Review/ })).toBeVisible();
  await expect(page.getByRole("link", { name: /Combine two work rates/ })).toHaveCount(0);
});

test("takes first repeated values and falls back for invalid filters", async ({ page }) => {
  await page.goto("/dashboard?track=DSA&track=Aptitude&q=budget&q=price&missed=0&missed=1&level=Easy&level=Hard");
  await expect(difficulty(page)).toHaveValue("Easy");
  await expect(track(page)).toHaveValue("DSA");
  await expect(search(page)).toHaveValue("budget");
  await expect(missed(page)).not.toBeChecked();
  await expect(budget(page)).toBeVisible();

  await page.goto("/dashboard?track=unknown&track=DSA&missed=y&level=wrong&level=Easy&q=" + "x".repeat(130));
  await expect(track(page)).toHaveValue("All");
  await expect(difficulty(page)).toHaveValue("All");
  await expect(search(page)).toHaveValue("x".repeat(120));
  await expect(missed(page)).not.toBeChecked();
  await expect(page.locator(".list li")).toHaveCount(0);
});

test("normalizes search and preserves unrelated parameters and fragments", async ({ page }) => {
  await openGuestLibrary(page, "/dashboard?ref=workshop&ref=home&campaign=invite#results");
  await track(page).selectOption("DSA");
  await search(page).fill("  BUDGET   hAsH    Easy  ");
  await expect(budget(page)).toBeVisible();
  await expect(page.locator(".list li")).toHaveCount(1);
  let url = new URL(page.url());
  expect(url.searchParams.get("q")).toBe("BUDGET   hAsH    Easy");
  expect(url.searchParams.get("track")).toBe("DSA");
  expect(url.searchParams.getAll("ref")).toEqual(["workshop", "home"]);
  expect(url.searchParams.get("campaign")).toBe("invite");
  expect(url.hash).toBe("#results");

  await missed(page).check();
  await search(page).fill("  ");
  await expect.poll(() => new URL(page.url()).searchParams.has("q")).toBe(false);
  url = new URL(page.url());
  expect(url.searchParams.has("q")).toBe(false);
  expect(url.searchParams.get("missed")).toBe("1");
  expect(url.searchParams.getAll("ref")).toEqual(["workshop", "home"]);
  expect(url.hash).toBe("#results");
});

test("Back and Forward restore filter state with no per-keystroke history entries", async ({ page }) => {
  await openGuestLibrary(page, "/dashboard?ref=history");
  await track(page).selectOption("DSA");
  await search(page).fill("bud");
  await search(page).fill("budget");
  await missed(page).check();

  await page.goBack();
  await expect(track(page)).toHaveValue("DSA");
  await expect(search(page)).toHaveValue("budget");
  await expect(missed(page)).not.toBeChecked();
  await expect(budget(page)).toBeVisible();

  await page.goBack();
  await expect(track(page)).toHaveValue("All");
  await expect(search(page)).toHaveValue("");
  await expect(page).toHaveURL(/\/dashboard\?ref=history$/);

  await page.goForward();
  await expect(search(page)).toHaveValue("budget");
  await expect(missed(page)).not.toBeChecked();

  await page.goForward();
  await expect(search(page)).toHaveValue("budget");
  await expect(missed(page)).toBeChecked();
});


test("difficulty applies to drills and quizzes", async ({ page }) => {
  await openGuestLibrary(page, "/dashboard?level=Medium");
  await expect(difficulty(page)).toHaveValue("Medium");
  await expect(page.getByRole("link", { name: /Sum multiple ranges with prefix sums/ })).toBeVisible();
  await expect(page.getByRole("link", { name: /Recover the original price/ })).toBeVisible();
  await expect(budget(page)).toHaveCount(0);
  await difficulty(page).selectOption("Easy");
  await expect(budget(page)).toBeVisible();
  await expect(page.getByRole("link", { name: /Recover the original price/ })).toHaveCount(0);
});

test("difficulty navigation and clear preserve unrelated URL values", async ({ page }) => {
  await openGuestLibrary(page, "/dashboard?ref=workshop&ref=home#results");
  await track(page).selectOption("DSA");
  await difficulty(page).selectOption("Easy");
  await search(page).fill("bud");
  await search(page).fill("budget");
  await expect(budget(page)).toBeVisible();
  await difficulty(page).selectOption("Hard");
  await expect(page.locator(".list li")).toHaveCount(0);
  await page.goBack();
  await expect(difficulty(page)).toHaveValue("Easy");
  await expect(search(page)).toHaveValue("budget");
  await expect(budget(page)).toBeVisible();
  await page.goForward();
  await expect(difficulty(page)).toHaveValue("Hard");
  await expect(page.locator(".list li")).toHaveCount(0);
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(difficulty(page)).toHaveValue("All");
  await expect(track(page)).toHaveValue("All");
  await expect(search(page)).toHaveValue("");
  await expect(missed(page)).not.toBeChecked();
  const url = new URL(page.url());
  expect(url.searchParams.toString()).toBe("ref=workshop&ref=home");
  expect(url.hash).toBe("#results");
  await page.reload();
  await expect(difficulty(page)).toHaveValue("All");
  await expect(budget(page)).toBeVisible();
});

test("difficulty selector is keyboard accessible at 360px", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await openGuestLibrary(page, "/dashboard");
  await search(page).focus();
  await page.keyboard.press("Tab");
  await expect(difficulty(page)).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await expect(difficulty(page)).toHaveValue("Easy");
  await expect(page).toHaveURL(/level=Easy/);
  const box = await difficulty(page).boundingBox();
  expect(box).not.toBeNull();
  expect(box!.x).toBeGreaterThanOrEqual(0);
  expect(box!.x + box!.width).toBeLessThanOrEqual(360);
});
