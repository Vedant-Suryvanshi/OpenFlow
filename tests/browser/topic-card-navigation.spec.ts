import { expect, test } from "@playwright/test";
import { getTrackTopics, learningTracks, topicAnchor } from "../../lib/learning-tracks";

for (const width of [360, 1280]) {
  for (const track of learningTracks) {
    test(`${track.slug}: topic cards and exercise return navigation at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 800 });
      await page.goto(`/tracks/${track.slug}`);
      const topics = getTrackTopics(track);
      const section = page.getByRole("region", { name: "Explore topics" });
      await expect(section.getByRole("article")).toHaveCount(topics.length);
      for (const topic of topics) {
        const card = section.getByRole("article", { name: topic.title, exact: true });
        await expect(card).toHaveAttribute("id", topicAnchor(topic));
        await expect(card.getByRole("link")).toHaveCount(topic.questions.length);
        for (const q of topic.questions) {
          const link = card.locator(`a[href="/practice/${q.id}"]`);
          await expect(link).toContainText(q.title);
          await expect(link).toContainText(q.level);
          await expect(link.locator("svg")).toHaveAttribute("aria-hidden", "true");
        }
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);

      // Navigate from a later topic, rather than relying on browser history.
      const topic = topics[topics.length - 1];
      const exercise = topic.questions[topic.questions.length - 1];
      const link = section.locator(`a[href="/practice/${exercise.id}"]`);
      await link.scrollIntoViewIfNeeded();
      await link.focus();
      await expect(link).toBeFocused();
      await expect(link).toHaveCSS("outline-width", "3px");
      expect((await link.boundingBox())!.height).toBeGreaterThanOrEqual(44);
      await page.keyboard.press("Enter");
      await expect(page).toHaveURL(new RegExp(`/practice/${exercise.id}$`));
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(exercise.title);
      const nav = page.getByRole("navigation", { name: "Exercise navigation" });
      const back = nav.getByRole("link", { name: "Back to topics" });
      await expect(back).toHaveAttribute("href", `/tracks/${track.slug}#${topicAnchor(topic)}`);
      await expect(nav.getByRole("link", { name: `${track.track} library` })).toHaveAttribute("href", `/dashboard?track=${encodeURIComponent(track.track)}`);
      expect((await back.boundingBox())!.height).toBeGreaterThanOrEqual(44);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await back.focus();
      await expect(back).toBeFocused();
      await page.keyboard.press("Enter");
      await expect(page).toHaveURL(new RegExp(`/tracks/${track.slug}#${topicAnchor(topic)}$`));
      const returnedTopic = page.locator(`#${topicAnchor(topic)}`);
      await expect(returnedTopic).toBeInViewport();
      await expect(returnedTopic).toBeFocused();
      await expect(returnedTopic).toHaveCSS("outline-width", "3px");
      await page.keyboard.press("Tab");
      await expect(returnedTopic.getByRole("link").first()).toBeFocused();
    });
  }
}
