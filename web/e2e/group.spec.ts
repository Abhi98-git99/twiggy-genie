import { expect, test } from "@playwright/test";

test("a friend joins by link and the host orders for both", async ({ page, browser }) => {
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));

  await page.goto("/signup");
  await page.getByLabel("Email").fill(`e2e-${Date.now()}-${Math.random()}@example.com`);
  await page.getByLabel("Password").fill("a long password");
  await page.getByRole("button", { name: "Sign up" }).click();
  await page.getByLabel("City").selectOption("Bengaluru");
  await page.getByRole("button", { name: "Save profile" }).click();

  // Suggestions are chosen by code, so they appear without a language model.
  await expect(page.getByRole("region", { name: "Suggestions" })).toBeVisible();

  await page.getByRole("link", { name: "Group order" }).click();
  await page.getByRole("button", { name: "Start" }).first().click();
  await expect(page.getByRole("heading", { name: /Group order from/ })).toBeVisible();

  const context = await browser.newContext({ viewport: page.viewportSize() });
  const friend = await context.newPage();
  friend.on("pageerror", (error) => problems.push(error.message));
  await friend.goto(page.url());
  await friend.getByLabel("Your name").fill("Asha");
  await friend.getByRole("button", { name: "Join the order" }).click();
  await friend.getByRole("button", { name: /^Add / }).first().click();
  await expect(friend.getByTestId("group-total")).not.toHaveText("₹0");

  await page.getByRole("button", { name: /^Add / }).nth(1).click();
  await expect(page.getByRole("region", { name: "Everyone's dishes" })).toContainText("Asha");
  await page.screenshot({ path: `test-results/shots/${test.info().project.name}-group.png` });

  await page.getByRole("button", { name: "Review order" }).click();
  await page.getByTestId("group-preview").getByRole("button", { name: "Confirm order" }).click();
  await expect(page.getByTestId("tracker")).toBeVisible();
  await expect(friend.getByRole("status")).toContainText("The host placed the order");

  const overflow = await friend.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
  await friend.screenshot({ path: `test-results/shots/${test.info().project.name}-friend.png` });
  await context.close();
  expect(problems).toEqual([]);
});
