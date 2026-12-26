import { expect, test, type Page } from "@playwright/test";

async function shot(page: Page, name: string) {
  const project = test.info().project.name;
  await page.screenshot({ path: `test-results/shots/${project}-${name}.png` });
}

async function noSidewaysScroll(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

test("sign up, chat, confirm and follow the order", async ({ page }) => {
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));

  await page.goto("/signup");
  await page.getByLabel("Email").fill(`e2e-${Date.now()}-${Math.random()}@example.com`);
  await page.getByLabel("Password").fill("a long password");
  await shot(page, "1-signup");
  await page.getByRole("button", { name: "Sign up" }).click();

  await expect(page.getByRole("heading", { name: "Your profile" })).toBeVisible();
  await page.getByLabel("City").selectOption("Bengaluru");
  await page.getByText("Vegetarian", { exact: true }).click();
  await page.getByRole("button", { name: "peanut" }).click();
  await noSidewaysScroll(page);
  await shot(page, "2-profile");
  await page.getByRole("button", { name: "Save profile" }).click();

  await expect(page.getByRole("heading", { name: "What are you hungry for?" })).toBeVisible();
  await shot(page, "3-empty-chat");
  await page.getByLabel("Message Genie").fill("order one masala dosa");
  await page.getByRole("button", { name: "Send" }).click();

  const preview = page.getByTestId("preview");
  await expect(preview).toBeVisible();
  await expect(page.getByTestId("tool-call").first()).toBeVisible();
  await noSidewaysScroll(page);
  await shot(page, "4-preview");
  if (test.info().project.name === "mobile") {
    await page.getByRole("button", { name: /^Cart/ }).click();
    await expect(page.getByRole("dialog", { name: "Cart" })).toContainText("Total");
    await shot(page, "4b-cart-sheet");
    await page.getByRole("button", { name: "Back to chat" }).click();
  }

  await preview.getByRole("button", { name: "Confirm" }).click();
  const tracker = page.getByTestId("tracker");
  await expect(tracker).toBeVisible();
  await expect(tracker.getByTestId("order-status")).toHaveText(/PLACED|ACCEPTED/);
  // Pushed by the server, without a reload.
  await expect(tracker.getByTestId("order-status")).toHaveText(/PREPARING|OUT_FOR_DELIVERY/, {
    timeout: 90_000,
  });
  await noSidewaysScroll(page);
  await shot(page, "5-tracking");

  await page.getByRole("link", { name: "Connect your assistant" }).click();
  await page.getByRole("button", { name: "Create token" }).click();
  await expect(page.getByTestId("new-token")).toContainText("/mcp");
  await noSidewaysScroll(page);
  await page.getByRole("button", { name: "Revoke" }).click();
  await expect(page.getByText("None yet.")).toBeVisible();

  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page.getByRole("button", { name: "Log in" })).toBeVisible();
  expect(problems).toEqual([]);
});
