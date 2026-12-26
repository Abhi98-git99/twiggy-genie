import { expect, test } from "@playwright/test";

test("cart buttons change the cart and say why when refused", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Email").fill(`e2e-${Date.now()}-${Math.random()}@example.com`);
  await page.getByLabel("Password").fill("a long password");
  await page.getByRole("button", { name: "Sign up" }).click();
  await page.getByLabel("City").selectOption("Bengaluru");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByRole("heading", { name: "What are you hungry for?" })).toBeVisible();

  // D0001 costs ₹343, so a second one breaks a stated limit of ₹400.
  const added = await page.request.post("/api/cart/items", {
    data: { dish_id: "D0001", max_total: 400 },
  });
  expect((await added.json()).ok).toBe(true);
  await page.reload();
  if (test.info().project.name === "mobile")
    await page.getByRole("button", { name: /^Cart/ }).click();

  const cart = page.getByTestId("cart").filter({ visible: true });
  await cart.getByRole("button", { name: /^One more/ }).click();
  await expect(cart.getByRole("alert")).toContainText("above the ₹400 limit");
  await cart.getByRole("button", { name: /^One less/ }).click();
  await expect(cart).toContainText("Empty.");
});
